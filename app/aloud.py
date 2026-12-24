"""Says replies out loud. With a natural voice from the user's own AI service, or the one built into Windows.

A reply is spoken sentence by sentence while the rest of it is still being written. It always knows
which letter it has got to, so the bar can light up the words as they are said, and so it can stop in the
middle of a word when the user cuts in, wait, and either go on from there or know what was never heard.
"""
import ctypes as c
import json
import math
import lips
import notes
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
now = None                          # the newest reply
playing = None                      # the one coming out of the speaker
holding = threading.Event()         # paused in the middle, because the user spoke
stock = {}                          # (voice, words) -> sound, for the few things that must be said without waiting
alive = []                          # and the ones before it that may not be finished
jobs = queue.SimpleQueue()
started = []
wire = None
PASSING = re.compile(r"\W*(?:(?:ok|okay|now|first|firstly|then|next|and)\W+)*(?:let me|i'?ll|i'?m (?:going|\w+ing)|going to|\w{3,}ing)\b",re.I)     # said along the way. Old news as soon as there is more
SENTENCE = re.compile(r".+?(?:[.!?…]+[\"”’)]*(?=\s)|[。！？]+|\n+|$)\s*",re.S)


PAUSE = re.compile(r".{40,}?(?: [—–] |[;:] )",re.S)


class Reply:
    def __init__(self):
        self.text = ""
        self.taken = 0              # letters handed on to be spoken
        self.parts = []             # (first letter, words)
        self.over = self.off = self.ended = self.closed = False      # closed: nothing more will be taken from it
        self.where = lambda:0.      # letters said so far
        self.loud = lambda:0.
        self.near = lambda:None     # how loud it was a moment ago, in decibels, to know its echo by
        self.begins = 0             # the first letter that is this reply's own
        self.key = None             # which statement this is, so a longer copy of it is known from a new one
        self.brief = False          # something newer is waiting: end at the end of this sentence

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
                pause = None if self.parts else PAUSE.match(text,self.taken)
                if not pause:
                    break
                end = pause.end()           # The very first words may stop at a dash or a colon, to be heard sooner.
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

    def near(self):
        """The loudest of the last third of a second, in decibels. Its echo is never far behind."""
        want = self.played()//(RATE//20)
        top = 0.
        for i,v in reversed(self.levels):
            if i<want-7:
                break
            if i<=want+1:
                top = max(top,v)
        return 20*math.log10(max(1e-4,top*6500/32768))

    def pause(self,on):
        (self.mm.waveOutPause if on else self.mm.waveOutRestart)(self.h)

    def close(self):
        self.mm.waveOutReset(self.h)
        for head,_ in self.held:
            self.mm.waveOutUnprepareHeader(self.h,c.byref(head),c.sizeof(head))
        self.mm.waveOutClose(self.h)


def tag(service,voice):
    """Which voice a kept sound belongs to. Two companies may each have a Daniel."""
    return voice if getattr(service,"id","openrouter")=="openrouter" else f"{service.id} {service.says} {voice}"


def connect(service,authorize):
    if hasattr(service,"line"):
        return service.line(authorize)
    from wire import Wire
    return Wire(authorize,service=service)


def natural(reply,service,authorize,voice,parts=None):
    """Returns the parts that still have to be said some other way."""
    global wire
    kept = tag(service,voice)
    if wire is None or wire.service is not service or wire.stop.is_set():
        wire = connect(service,authorize)
    line,failed = wire,[]
    sounds = queue.SimpleQueue()
    def fetch():
        try:
            for part in reply.each() if parts is None else parts:
                if failed:
                    failed.append(part)
                    continue
                sounds.put(part)
                if (kept,part[2]) in stock:
                    sounds.put(stock[kept,part[2]])
                    continue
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
    held,cut = False,None
    def still():
        """Follow the pause. True when a newer reply is waiting and this sentence is over."""
        nonlocal held,cut
        if holding.is_set()!=held:
            held = not held
            speaker.pause(held)
        if not reply.brief:
            return False
        at = speaker.played()
        if cut is None:
            cut = sum(m[0]<=at for m in marks) if at else 0
        return not cut or len(marks)>cut and at>=marks[cut][0]
    marks = []                      # [first sample, how many, first letter, how many]
    def where():
        at = speaker.played()
        spot = 0.
        for first,n,letter,letters in marks:
            if at<first:
                break
            spot = letter+letters*min(1.,(at-first)/max(1,n or letters*RATE/15))
        return spot
    reply.where,reply.loud,reply.near = where,speaker.loud,speaker.near
    odd,early = b"",[]
    try:
        while not reply.off and not still():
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
        while not reply.off and speaker.played()<speaker.written and not still():
            time.sleep(.02)
        if reply.brief:
            failed.clear()              # What was left out was left out on purpose.
            reply.over = True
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
        if reply.brief:
            return
        say(words,1|2|16)               # at once, as plain text
        began,held = time.monotonic(),False
        while True:
            if holding.is_set()!=held and not reply.off:
                held = not held
                voice.call(16 if held else 17,())
            if reply.off:
                if held:
                    voice.call(17,())
                say(None,2)
                return
            at = Status()
            voice.call(22,(c.c_void_p,c.c_void_p),c.addressof(at),None)
            spot = first+letters*min(1.,(at.word+at.length)/max(1,len(words)))
            reply.where = lambda spot=spot:spot
            reply.loud = lambda:.3+.2*((time.monotonic()*7)%1)
            if held:
                began = time.monotonic()
            if at.state==1 or time.monotonic()-began>120:
                break
            time.sleep(.04)
        reply.loud = lambda:0.


def run():
    global playing
    kept = []
    while True:
        reply = jobs.get()
        if reply.off or reply.brief:
            reply.ended = reply.closed = True
            if all(x.ended or x.off for x in alive):
                speaking.clear()
            continue
        playing = reply
        try:
            who = mouth()
            left = natural(reply,*who) if who else reply.each()
            if who and left and not reply.off and who[0] is not lips.HERE and lips.ready():
                left = natural(reply,*lips.me(),left)       # No internet or no credit. The one on this PC says the rest.
            windows(reply,left,kept)
            if not reply.off and not any(not (x.ended or x.off or x is reply) for x in alive):
                until = time.monotonic()+.25        # the echo in the room
                while time.monotonic()<until and jobs.empty():
                    time.sleep(.02)
        except OSError:
            kept.clear()                # No speaker or no voice. The bar still shows the words.
        except Exception as exc:
            note(exc)
        finally:
            reply.ended = reply.closed = True
            if all(x.ended or x.off for x in alive):
                speaking.clear()


# ---- what the app uses -------------------------------------------------------------------

def grow(text,over=True,begins=0,key=None):
    """Say this reply, or go on with it when it only got longer.

    text is everything on show and begins is where the new statement starts in it. Whatever came before that has been said
    already and is never said again. key names the statement: the same key is a longer copy of the same words."""
    global now
    old = now
    if key is not None and old is not None and old.key==key and alike(old,text) or key is None and old is not None and old.key is None and not old.off and (
            not old.ended or len(text)>len(old.text)) and text.startswith(old.text[:old.taken]):
        if old.off:
            old.text,old.over = text,over       # The user cut this one off, so the rest of it stays unsaid.
            return
        if not old.closed or len(text)<=old.taken:
            old.grow(text,over)
            return
        begins,new = old.taken,Reply()          # It had finished, and there is more after all. Only that is said.
        new.where = old.where
    else:
        new = Reply()
        if key is None:
            hush()
        for one in alive if key is not None else ():
            if one.key!=LEAD and (one.key is None or one.key[0]!=key[0]):
                one.off = True                  # Another answer altogether.
            elif PASSING.match(one.text[one.begins:]) and one.key!=LEAD:
                one.brief = True                # Nobody wants old news read to the end. It stops after its sentence.
    new.taken = new.begins = begins
    if not new.where():
        new.where = lambda:float(begins)
    new.key = key
    now = new
    alive[:] = [*alive[-3:],new]
    speaking.set()
    begin()
    jobs.put(new)
    new.grow(text,over)


LEAD = "lead",0


def alike(old,text):
    """The same statement, now longer. When a few letters of it were changed on the way, go on after the last sentence that was said."""
    said = old.text[:old.taken]
    if text.startswith(said[:len(text)]):
        return True
    if old.parts:
        first,n,_ = old.parts[-1]
        last = old.text[first:first+n].strip()
        at = text.find(last,old.begins)
        if at>=0:
            old.taken = at+len(last)
            return True
    return False


def shelf():
    return notes.FILE.with_name("voice.bin")


def prepare(words):
    """Have the sound of a few short sayings ready, made once for each voice and kept on this PC. Runs on a thread of its own."""
    who = mouth()
    if not who or busy.locked():
        return
    service,authorize,voice = who
    voice,name_ = tag(service,voice),voice
    with busy:
        try:
            head,_,sound = shelf().read_bytes().partition(b"\n")
            at = 0
            for name,n in json.loads(head)["words"] if json.loads(head)["voice"]==voice else ():
                stock[voice,name] = sound[at:at+n]
                at += n
        except (OSError,ValueError,KeyError,TypeError):
            pass
        missing = [x for x in words if not stock.get((voice,x))]
        if not missing:
            return
        line = connect(service,authorize)
        try:
            for name in missing:
                got = []
                line.sound(name,name_,got.append)
                whole = b"".join(got)
                stock[voice,name] = whole[:len(whole)&~1]
            mine = [(n,s) for (v,n),s in stock.items() if v==voice and s]
            shelf().parent.mkdir(exist_ok=True)
            shelf().write_bytes(json.dumps({"voice":voice,"words":[(n,len(s)) for n,s in mine]}).encode()+b"\n"+b"".join(s for _,s in mine))
        except Exception as exc:
            note(exc)                   # Then they are made when they are needed.


busy = threading.Lock()


def begin():
    if not started:
        started.append(threading.Thread(target=run,daemon=True))
        started[0].start()


def lead(words):
    """A word or two at once, while the answer is still being worked out. The answer follows it."""
    if not words or speaking.is_set() or holding.is_set():
        return False
    reply = Reply()
    reply.key = LEAD
    alive[:] = [*alive[-3:],reply]
    speaking.set()
    begin()
    jobs.put(reply)
    reply.grow(words,True)
    return True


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
    holding.clear()
    speaking.clear()


# ---- being cut off ---------------------------------------------------------------------

def pause():
    """Stop in the middle of the word, at once. Nothing is lost."""
    if speaking.is_set():
        holding.set()


def resume():
    holding.clear()


def interrupt():
    """Give up the rest. Returns (which statement, what the user did hear of it, what they did not), or None."""
    reply = current()
    if reply is None:
        return None
    at = min(len(reply.text),max(reply.begins,round(reply.where())))
    while at<len(reply.text) and reply.text[at-1:at].isalnum() and reply.text[at].isalnum():
        at += 1                         # The word that was being said counts as heard.
    out = reply.key,reply.text[reply.begins:at].strip(),reply.text[at:].strip()
    hush()
    return out


def current():
    """The reply that can be heard, or is about to be."""
    if playing is not None and not (playing.ended or playing.off):
        return playing
    return next((x for x in alive if not (x.ended or x.off)),None)


def recent():
    """What has just been said or is being said, to know its own voice by when it comes back through the microphone."""
    return " ".join(x.text[x.begins:] for x in alive)


def near():
    """How loud it has been in the last moment, in decibels. None when that isn't known."""
    reply = current()
    try:
        return reply.near() if reply is not None else None
    except Exception:
        return None


def spot():
    """How many letters of what is on show have been said."""
    reply = current() if speaking.is_set() else None
    if reply is None:
        return None
    if reply.key==LEAD:
        return float(now.begins) if now is not None and not (now.ended or now.off) else 0.
    return reply.where()


def level():
    reply = current() if speaking.is_set() and not holding.is_set() else None
    try:
        return reply.loud() if reply is not None else 0.
    except Exception:
        return 0.
