"""Says replies out loud. With a natural voice from the user's own AI service, or the one built into Windows.

A reply is spoken sentence by sentence while the rest of it is still being written. It always knows
which letter it has got to, so the bar can light up the words as they are said.
"""
import ctypes as c
from ctypes import wintypes as w
from array import array
import queue
import re
import threading
import time
from faults import note
from uia import GUID,Com,ole

RATE = 24000
speaking = threading.Event()        # The microphone knows by this that it may be hearing us.
mouth = lambda:None                 # the app puts in: who can speak, as (service, key holder, voice), or None for Windows
now = None                          # the reply being said, or said last
alive = []                          # and the ones before it that may not be finished
jobs = queue.SimpleQueue()
started = []
wire = None
SENTENCE = re.compile(r".+?(?:[.!?…]+[\"”’)]*(?=\s)|[。！？]+|\n+|$)\s*",re.S)


class Reply:
    def __init__(self):
        self.text = ""
        self.taken = 0              # letters handed on to be spoken
        self.parts = []             # (first letter, words)
        self.over = self.off = self.ended = self.closed = False      # closed: nothing more will be taken from it
        self.where = lambda:0.      # letters said so far
        self.loud = lambda:0.

    def grow(self,text,over):
        """The whole reply so far. Only finished sentences are said until it is over."""
        self.text = text
        while self.taken<len(text):
            found = SENTENCE.match(text,self.taken)
            end = found.end() if found else len(text)
            # A sentence is finished once something follows it. Very short ones go together with the next.
            while end<len(text) and end-self.taken<28:
                more = SENTENCE.match(text,end)
                end = more.end() if more and more.end()>end else len(text)
            if end>=len(text) and not over:
                break
            words = clean(text[self.taken:end])
            if words:
                self.parts.append((self.taken,end-self.taken,words))
            self.taken = end
        self.over = over

    def each(self):
        """The parts, waiting for the ones that are still being written."""
        i,quiet = 0,time.monotonic()
        while not self.off:
            if i<len(self.parts):
                yield self.parts[i]
                i,quiet = i+1,time.monotonic()
            elif self.over or time.monotonic()-quiet>20:
                self.closed = True
                if i==len(self.parts):
                    return
                self.closed = False     # one more came in this very moment
            else:
                time.sleep(.02)


def clean(text):
    """What a person would say. Nobody reads an address letter by letter."""
    text = re.sub(r"https?://(?:www\.)?([^/\s]+)\S*",r"\1",text)
    text = re.sub(r"[*_#`~|<>\[\]{}]+"," ",text)
    return " ".join(text.split()) if any(ch.isalnum() for ch in text) else ""


# ---- the loudspeaker -------------------------------------------------------------------

class Format(c.Structure):
    _pack_ = 1
    _fields_ = [("tag",w.WORD),("channels",w.WORD),("rate",w.DWORD),("bytes",w.DWORD),("block",w.WORD),("bits",w.WORD),("extra",w.WORD)]
class Header(c.Structure):
    _fields_ = [("data",c.c_void_p),("size",w.DWORD),("recorded",w.DWORD),("user",c.c_size_t),("flags",w.DWORD),("loops",w.DWORD),("next",c.c_void_p),("rest",c.c_size_t)]
class Moment(c.Structure):
    _fields_ = [("kind",w.UINT),("value",w.DWORD),("pad",w.DWORD)]


class Speaker:
    """Plays sound while it is still arriving."""
    def __init__(self):
        self.mm = c.WinDLL("winmm")
        self.h = c.c_void_p()
        kind = Format(1,1,RATE,RATE*2,2,16,0)
        if self.mm.waveOutOpen(c.byref(self.h),w.UINT(0xffffffff),c.byref(kind),None,None,0):
            raise OSError("no speaker")
        self.held = []
        self.written = 0
        self.levels = []            # how loud each twentieth of a second is

    def put(self,sound):
        if not sound:
            return
        keep = c.create_string_buffer(sound,len(sound))
        head = Header(c.cast(keep,c.c_void_p),len(sound))
        if self.mm.waveOutPrepareHeader(self.h,c.byref(head),c.sizeof(head)) or self.mm.waveOutWrite(self.h,c.byref(head),c.sizeof(head)):
            raise OSError("the speaker went away")
        self.held.append((head,keep))
        self.written += len(sound)//2
        step = RATE//20
        heard = array("h",sound)
        for i in range(0,len(heard),step):
            piece = heard[i:i+step:6]
            self.levels.append((max(1,(i+self.written-len(heard))//step),min(1.,(sum(x*x for x in piece)/max(1,len(piece)))**.5/6500)))

    def played(self):
        at = Moment(2)
        if self.mm.waveOutGetPosition(self.h,c.byref(at),c.sizeof(at)):
            return 0
        return at.value//2 if at.kind==4 else at.value if at.kind==2 else 0

    def loud(self):
        want = self.played()//(RATE//20)
        return next((v for i,v in reversed(self.levels) if i<=want),0.)

    def close(self):
        self.mm.waveOutReset(self.h)
        for head,_ in self.held:
            self.mm.waveOutUnprepareHeader(self.h,c.byref(head),c.sizeof(head))
        self.mm.waveOutClose(self.h)


def natural(reply,service,authorize,voice):
    """Returns the parts that still have to be said some other way."""
    global wire
    from wire import Wire
    if wire is None or wire.service is not service or wire.stop.is_set():
        wire = Wire(authorize,service=service)
    line,failed = wire,[]
    sounds = queue.SimpleQueue()
    def fetch():
        try:
            for part in reply.each():
                if failed:
                    failed.append(part)
                    continue
                sounds.put(part)
                got = [0]
                def heard(piece):
                    got[0] += len(piece)
                    sounds.put(piece)
                    return not reply.off
                try:
                    line.sound(part[2],voice,heard)
                    if not got[0] and not reply.off:
                        failed.append(part)
                except Exception as exc:
                    if not reply.off:
                        note(exc)
                        if not got[0]:
                            failed.append(part)
        finally:
            sounds.put(None)
    threading.Thread(target=fetch,daemon=True).start()
    speaker = Speaker()
    marks = []                      # [first sample, how many, first letter, how many]
    def where():
        at = speaker.played()
        spot = 0.
        for first,n,letter,letters in marks:
            if at<first:
                break
            spot = letter+letters*min(1.,(at-first)/max(1,n or letters*RATE/15))
        return spot
    reply.where,reply.loud = where,speaker.loud
    odd,early = b"",[]
    try:
        while not reply.off:
            try:
                item = sounds.get(timeout=.03)
            except queue.Empty:
                continue
            if isinstance(item,bytes):
                item = odd+item
                odd = item[len(item)&~1:]
                item = item[:len(item)&~1]
                if early is not None:
                    early.append(item)      # A little in hand first, so a slow moment is not heard as a gap.
                    if sum(map(len,early))<RATE*2*.18:
                        continue
                    item,early = b"".join(early),None
                speaker.put(item)
                continue
            if early:
                speaker.put(b"".join(early))
            early = [] if early is not None or speaker.played()>=speaker.written else None
            if marks:
                marks[-1][1] = speaker.written-marks[-1][0]
            if item is None:
                break
            marks.append([speaker.written,0,item[0],item[1]])
        while not reply.off and speaker.played()<speaker.written:
            time.sleep(.03)
        said = where()
        reply.where,reply.loud = (lambda:said),(lambda:0.)
        return failed
    finally:
        reply.loud = lambda:0.
        speaker.close()


# ---- the voice built into Windows. Nothing leaves the PC for it -------------------------

class Status(c.Structure):
    _fields_ = [("stream",w.ULONG),("last",w.ULONG),("result",c.c_long),("state",w.DWORD),("word",w.ULONG),("length",w.ULONG)]+[(f"x{i}",c.c_ulonglong) for i in range(8)]


def windows(reply,parts,kept):
    if not kept:
        c.windll.ole32.CoInitializeEx(None,2)
        found,kind,face = c.c_void_p(),GUID("96749377-3391-11D2-9EE3-00C04F797396"),GUID("6C44DF74-72B9-4992-A1EC-EF996E0422D4")
        ole.CoCreateInstance(c.byref(kind),None,23,c.byref(face),c.byref(found))
        kept.append(Com(found.value))
    voice = kept[0]
    say = lambda words,how:voice.call(20,(w.LPCWSTR,w.DWORD,c.c_void_p),words,how,None)
    for first,letters,words in parts:
        say(words,1|2|16)               # at once, as plain text
        began = time.monotonic()
        while True:
            if reply.off:
                say(None,2)
                return
            at = Status()
            voice.call(22,(c.c_void_p,c.c_void_p),c.addressof(at),None)
            spot = first+letters*min(1.,(at.word+at.length)/max(1,len(words)))
            reply.where = lambda spot=spot:spot
            reply.loud = lambda:.3+.2*((time.monotonic()*7)%1)
            if at.state==1 or time.monotonic()-began>120:
                break
            time.sleep(.04)
        reply.loud = lambda:0.


def run():
    kept = []
    while True:
        reply = jobs.get()
        if reply.off:
            continue
        try:
            who = mouth()
            left = natural(reply,*who) if who else reply.each()
            windows(reply,left,kept)
            if not reply.off:
                time.sleep(.25)         # the echo in the room
        except OSError:
            kept.clear()                # No speaker or no voice. The bar still shows the words.
        except Exception as exc:
            note(exc)
        finally:
            reply.ended = reply.closed = True
            if all(x.ended or x.off for x in alive):
                speaking.clear()


# ---- what the app uses -------------------------------------------------------------------

def grow(text,over=True):
    """Say this reply, or go on with it when it only got longer."""
    global now
    same = now is not None and not now.off and not now.ended and text.startswith(now.text[:now.taken])
    if not same or now.closed and len(text)>now.taken:
        old,new = now,Reply()
        if same:
            new.taken,new.where = old.taken,old.where       # The rest follows on, without cutting off what is being said.
        else:
            hush()
        now = new
        alive[:] = [x for x in alive if not (x.ended or x.off)]+[new]
        if not started:
            started.append(threading.Thread(target=run,daemon=True))
            started[0].start()
        speaking.set()
        jobs.put(now)
    now.grow(text,over)


def gist(text):
    """What is worth saying of a long answer: the start, up to the end of a sentence. The rest is there to read."""
    if len(text)<=480:
        return text
    at = 0
    while at<260:
        found = SENTENCE.match(text,at)
        if not found or found.end()<=at:
            return text
        at = found.end()
    return text[:at]


def say(text):
    hush()
    grow(text)


def hush():
    for reply in alive:
        reply.off = True
    speaking.clear()


def spot():
    """How many letters of the reply have been said."""
    return now.where() if now is not None and speaking.is_set() else None


def level():
    try:
        return now.loud() if now is not None and speaking.is_set() else 0.
    except Exception:
        return 0.
