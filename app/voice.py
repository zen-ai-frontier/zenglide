"""Listens while the agent works. Speech is cut at short pauses and each piece is
transcribed at once, so the first instruction is running while the next is still being said.
Nothing records until the user turns the microphone on. Then it stays on until they turn it off.
"""
import aloud
from collections import deque
import ctypes as c
from concurrent.futures import Future,ThreadPoolExecutor
import re
import threading
import time
from spoken import is_stop
from ears import TICK,Phrases,foreign,meant,plain
import hearing
import lips
import local
import manners
import notes
from microphone import Stream
import who
from faults import note
from wire import Stopped,Wire

MODEL = "openai/gpt-4o-mini-transcribe"
HINT = "This is somebody talking in plain English."     # shows the service which alphabet to use. Never an order: it can come back as if it had been said
LATIN = "en","es","fr","de","it","pt","nl","pl"        # written with these letters, so any other alphabet is a mistake
DONE = 1.4                     # this long without a voice means the request is complete. The mic stays on
SLOW,LOST = 2.5,12.            # ask again when an answer is slow, and give up on it
GONE = 20.                     # when to mention that the microphone went away. It is looked for until it is back
MIC_LOST = "Your microphone went away. I'll carry on when it is back."
NO_MIC = "I can't use a microphone. Plug one in, or allow it in Windows Settings, Privacy, Microphone."
DEAF = "I can't hear anything at all. Your microphone may be muted, or blocked in Windows Settings, Privacy, Microphone."
FINAL = re.compile(r"\((?:401|402|403)\)$")      # signed out or out of credit. Asking again changes nothing


def locked():
    """The lock screen is up. Whoever is talking then may not be the user."""
    u = c.WinDLL("user32")
    u.OpenInputDesktop.restype = c.c_void_p
    desk = u.OpenInputDesktop(0,False,0x100)
    if desk:
        u.CloseDesktop(c.c_void_p(desk))
    return not desk


CUT_IN = re.compile(r"(?:(?:no|okay|ok|hey|please|oh) )*(?:stop|wait|hold on|hang on|quiet|be quiet|shut up|enough|that's enough|never ?mind)\b",re.I)
NAMED = re.compile(r"\b(?:[zsx][ea](?:nd?|m)|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de)\b",re.I)


def across(text,over):
    """What the user said while Zenglide was talking, or nothing when it only heard itself."""
    text = manners.unechoed(text,over)
    mine,theirs = plain(text).split(),set(plain(over).split())
    if not mine:
        return ""
    fresh = [x for x in mine if x not in theirs]
    if len(mine)<=2 and all(len(x)>3 and any(y.startswith(x) or len(y)>3 and x.startswith(y) for y in theirs) for x in mine):
        return ""                       # "Stop", out of its own "Stopped".
    if CUT_IN.match(plain(text)) and fresh or is_stop(text) and fresh:
        return text
    if NAMED.search(text) and not NAMED.search(over):
        return text[NAMED.search(text).start():]
    # A few misheard words of its own must never become an order, so it takes a clear sentence that has little in common.
    # A short question counts too, when the asking word and most of the rest are new.
    asks = SHORT.match(plain(text))
    return text if len(mine)>=4 and len(fresh)>=.75*len(mine) or asks and asks[0].split()[-1] in fresh and (len(mine)<5 or 2*len(fresh)>len(mine)) else ""


SHORT = re.compile(r"(?:(?:and|but|so|no|okay|ok|hey|actually|sorry|yes|yeah) )*(?:why|what|who|whose|how|when|where|which|can|could|would|will|is|are|do|does|did)\b",re.I)


def yours(text,over,like,seconds=2.):
    """The same, when the user's voice is known. like: how much it sounded like them. Then the words matter less than who said them."""
    if like is None:
        return across(text,over)
    if like>=who.enough(seconds):
        return manners.meant(text,over,True)
    # "Why?" and "Stop!" are too short to tell a voice by, so there the words decide, unless it is clearly nobody they know.
    return across(text,over) if seconds<1. and like>=.08 else manners.meant(text,over,False) if CUT_IN.match(plain(text)) and like>=.05 else ""


def parroted(text,before):
    """Whether this may be the words shown to the service for context, handed back as if they had just been said."""
    words = plain(text)
    return len(words.split())>=4 and f" {words} " in f" {plain(before)} "


class Notice:
    """Tells the user's voice from Zenglide's own coming back through the microphone.

    It learns how loud its own voice arrives here, which is nothing with headphones and a lot with a loudspeaker on the desk.
    Whatever is clearly louder than that is somebody speaking up."""
    MORE = 7.                   # decibels over its own voice
    def __init__(self):
        self.gaps = deque(maxlen=60)
        self.extra = 0.         # learned from being wrong
        self.run = 0

    def hear(self,level,voiced,near):
        """One piece of sound. True once a voice has been over it for a fifth of a second."""
        base = max(-40.,-20. if near is None else near)
        gap = level-base
        known = sorted(self.gaps)[len(self.gaps)*9//10] if len(self.gaps)>=8 else None
        if known is None and level>-34 and voiced:
            known = 5.              # It has only just begun to talk, so go by what a loudspeaker on the desk is like.
        if known is not None and level>-48 and gap>known+self.extra+(self.MORE if voiced else self.MORE+3):       # Two voices at once hide each other's pitch.
            self.run += 1
            if self.run>=4:
                self.run = 0
                return True
            return False
        self.run = max(0,self.run-1)
        if near is None or near>-40:
            self.gaps.append(gap)
        return False

    def wrong(self):
        self.extra = min(12.,self.extra+3)

    def right(self):
        self.extra = max(0.,self.extra-1)


class Voice:
    def __init__(self,app):
        self.app = app
        self.recorder = None
        self.loud = 0.
        self.text = ""
        self.serial = 0
        self.talking = False        # somebody is speaking, or did a moment ago
        self.failed = 0
        self.notice = Notice()
        self.guest,self.opened = False,0.       # opened by a call, so it closes again by itself
        self.deciding = 0           # phrases being looked at while it holds its tongue
        self.last = 0.              # when a voice was last heard
        self.wires,self.used = [],{}
        self.here = False          # this PC does it, without any service
        self.model,self.language = MODEL,"en"
        self.pool = ThreadPoolExecutor(max_workers=8,thread_name_prefix="speech")

    def level(self):
        """0 to 1 loudness right now, for the waveform."""
        return self.loud

    def start(self,mic=None,pieces=()):
        """mic: one that is open already, because somebody called. pieces: what it has heard since."""
        app = self.app
        if self.recorder:
            return
        ears = app.session.ears()
        if not ears:
            hearing.show(app)           # Choosing how is the first step then.
            return
        service,authorize = ears if isinstance(ears,tuple) else (None,lambda headers:app.session._authorize(headers))
        self.model,self.language = service.hears if service else MODEL,notes.load()["language"]
        self.serial += 1
        self.text = ""
        self.pieces = {}
        self.sent = self.next = self.failed = 0
        self.talking = False
        self.ending = threading.Event()
        self.guest,self.opened = bool(mic),time.monotonic()
        try:
            self.recorder = mic or Stream()
            if not mic:
                self.recorder.start()
        except (OSError,RuntimeError) as exc:
            note(exc)
            self.recorder = None
            app.overlay.answers.show(NO_MIC)
            return
        self.here = service is local.HERE
        app.panel.listening = True
        if self.here:
            local.ears.warm()
        if who.on():
            who.helper.warm()
        if (mouth := aloud.mouth()) and mouth[0] is lips.HERE:
            lips.helper.warm()
        # Finish the slow handshakes before they are needed.
        while len(self.wires)<6 and not self.here:
            self.wires.append(Wire(authorize,service=service))
        self.ready()
        app.warm()
        threading.Thread(target=self.listen,args=(self.serial,self.recorder,self.ending,list(pieces)),daemon=True).start()

    def ready(self):
        for wire in self.wires:
            if not wire.busy.locked():
                self.pool.submit(wire.warm)

    # ---- the listening thread ----------------------------------------------------

    def listen(self,serial,mic,ending,first=()):
        """Own thread, so a busy screen never drops audio."""
        going = lambda:serial==self.serial and not ending.is_set()
        phrases,early = Phrases(),None
        alive = time.monotonic()+4  # Bluetooth microphones can take seconds to wake.
        gone = None                 # when the microphone went away
        rested,told = True,False
        shut,asked = False,0.       # whether the PC is locked, looked at once a second
        over = mixed = False        # Zenglide is speaking itself, and this phrase began while it was
        held,after,tried,mine = None,0.,False,""      # since when it holds its tongue, seconds of voice since then, and what it was saying
        only = who.on()             # only the user's own voice counts
        recent = deque(maxlen=6)    # the last pieces of sound, to look at who began to speak
        maybe,asking,tries = [],None,0          # somebody is speaking over it, and it is being worked out who
        silent = 0.                 # seconds of nothing at all, which no working microphone gives
        try:
            while going():
                try:
                    pieces,first = [*first,*mic.fresh()],()
                    if pieces:
                        alive,gone,told = time.monotonic(),None,False
                    elif time.monotonic()-alive>2.5:
                        raise OSError("no sound is arriving")
                except (OSError,RuntimeError):
                    # Unplugged, asleep, or taken by another app. The user did not turn it off, so get it back.
                    gone = gone or time.monotonic()
                    away = time.monotonic()-gone
                    if away>GONE and not told:
                        told = True
                        self.app.post(lambda:serial==self.serial and self.app.overlay.answers.show(MIC_LOST))
                    self.loud = 0.
                    mic.close()
                    ending.wait(.7 if away<GONE else 4)
                    if not going():
                        break
                    mic = Stream()
                    try:
                        mic.start()
                    except (OSError,RuntimeError):
                        alive = 0.
                        continue
                    alive = time.monotonic()
                    continue
                if time.monotonic()-asked>1:
                    asked,was = time.monotonic(),shut
                    only = who.on()
                    shut = locked()
                    if shut!=was:
                        phrases,early,rested = Phrases(),None,True
                        self.talking,self.loud = False,0.
                if shut:
                    pieces = []
                holding = aloud.holding.is_set()
                if held and not holding:
                    held = None
                ours = aloud.speaking.is_set() and not holding
                if ours and not over and phrases.parts and phrases.spoken>=.15 and phrases.quiet<.2 and not held and not mixed:
                    # Both began at once. The user goes first.
                    aloud.pause()
                    held,after,tried,self.deciding = time.monotonic(),phrases.spoken,False,0
                    ours,mixed,mine = False,False,""
                if ours!=over:
                    maybe,asking = [],None
                    if ours or not phrases.parts:
                        phrases,early = Phrases(),None
                    over = ours
                    if ours:
                        if not rested:
                            self.app.post(lambda:self.rest(serial))     # What was said before it began to talk is complete.
                        self.talking,self.loud,rested = False,0.,True
                        self.notice.run = 0
                if ours:
                    mixed,mine = True,aloud.recent()
                elif not phrases.parts:
                    mixed = False
                for piece in pieces:
                    before = phrases.guess
                    phrase = phrases.feed(piece)
                    recent.append(piece)
                    if maybe:
                        maybe.append(piece)
                    if ours and not held and self.notice.hear(phrases.level,phrases.voiced,aloud.near()):
                        if not only:
                            held,after,tried,self.deciding = time.monotonic(),0.,False,0
                            aloud.pause()       # At once. What was said is looked at after.
                        elif not maybe:
                            maybe,asking,tries = list(recent),None,0
                    elif held and phrases.voiced and time.monotonic()-held>.3:
                        after += TICK           # Its own voice is out of the room by now.
                    if phrases.voiced and (held or not mixed):
                        self.last = time.monotonic()
                    if silent is not None:
                        silent = silent+TICK if phrases.level<-85 else None
                        if silent and silent>6:
                            silent = None
                            self.app.post(lambda:serial==self.serial and self.app.overlay.answers.show(DEAF))
                    if phrases.guess and phrases.guess is not before:
                        early = self.transcribe(phrases.guess,phrases.spoken)
                    self.loud = max(0,min(1,(phrases.level-max(-55,phrases.floor))/30)) if phrases.voiced else self.loud*.6
                    if phrase:
                        # The early copy has the same words. Only silence came after it.
                        # A phrase cut for length is shorter than the early copy, so it is sent again.
                        self.submit(serial,early if before and phrases.ended else self.transcribe(phrase,phrases.said),mine if mixed or held else "",
                                    held and after>=.25,phrase if only else b"")
                        tried = tried or bool(held)
                    if mixed and not held:
                        self.loud = 0.
                    elif rested and phrases.spoken>=.2:
                        rested = False
                        self.talking = True
                        self.app.post(lambda:self.began(serial))
                    elif not rested and not phrases.parts and phrases.flat>=DONE:
                        rested = True
                        self.talking = False
                        self.app.post(lambda:self.rest(serial))
                if maybe and not held:
                    # Somebody is speaking up. It only stops for the user, so listen for half a second to who it is, and again if that was not clear.
                    if asking and asking.done():
                        like = asking.result() if not asking.exception() else None
                        asking = None
                        if like is None or like>=who.enough(.55+.35*(tries-1)):
                            aloud.pause()
                            held,after,tried,self.deciding,maybe = time.monotonic(),.3,False,0,[]
                        elif tries>=4:
                            maybe = []
                    elif not asking and len(maybe)*TICK>=.55+.35*tries:
                        tries += 1
                        asking = self.pool.submit(who.score,b"".join(maybe))
                if held and not self.deciding and not phrases.parts and time.monotonic()-held>.6 or held and time.monotonic()-held>9 and not phrases.voiced:
                    if after<.1 and not tried:
                        self.notice.wrong()     # A cough, a door, or its own voice after all.
                    held = None
                    aloud.resume()
                time.sleep(.015)
            if serial==self.serial:
                phrase = phrases.last()
                if phrase:
                    self.submit(serial,self.transcribe(phrase,phrases.said))
        except Exception as exc:
            note(exc)
            text = MIC_LOST if isinstance(exc,OSError) else str(exc)
            self.app.post(lambda:serial==self.serial and self.app.overlay.answers.show(text))
        finally:
            mic.close()
            self.app.post(lambda:self.stopped(serial))

    def transcribe(self,pcm,voiced=9.):
        """Start turning audio into text, twice at once. The first answer wins."""
        if self.here:
            return self.pool.submit(self.at_home,pcm,voiced)
        answer = Future()
        # Very short clips are refused, so pad them with silence.
        whole = pcm+b"\0"*max(0,16000-len(pcm))
        before,lock,left = self.text[-200:],threading.Lock(),[2]
        def work(wire):
            text = error = None
            try:
                text = meant(wire.transcribe(whole,self.model,self.language,before),len(pcm)/32000,voiced,before)
                if parroted(text,before) and not answer.done():
                    # The words from before, once more. Without being shown them it writes only what is really there.
                    text = meant(wire.transcribe(whole,self.model,self.language,""),len(pcm)/32000,voiced)
                if self.language in LATIN and foreign(text) and not answer.done():
                    hint = HINT if self.language=="en" else ""
                    again = meant(wire.transcribe(whole,self.model,self.language,hint),len(pcm)/32000,voiced,hint)
                    if hint and plain(hint) in plain(again):
                        again = ""
                    # A sound that is taken for a word or two of another language is only a sound. A whole sentence may well be one.
                    text = again if again and not foreign(again) else text if sum(ch.isalpha() for ch in text)>=8 and voiced>=1.2 else ""
            except Exception as exc:
                error = exc
            with lock:
                left[0] -= 1
                if answer.done():
                    return
                if error is None:
                    answer.set_result(text)
                elif not left[0]:
                    if local.possible(self.language) and local.ready():
                        left[0] = 99            # No internet or no credit, but this PC can do it as well.
                        self.pool.submit(rescue)
                    else:
                        answer.set_exception(error)
        def rescue():
            try:
                got,wrong = self.at_home(pcm,voiced),None
            except Exception as exc:
                got,wrong = None,exc
            with lock:
                if not answer.done():
                    answer.set_exception(wrong) if wrong else answer.set_result(got)
        def ask(copies):
            for wire in sorted(self.wires,key=lambda x:(x.busy.locked(),self.used.get(x,0)))[:copies]:
                self.used[wire] = time.monotonic()
                self.pool.submit(work,wire)
        def again():
            with lock:
                if answer.done():
                    return
                left[0] += 1
            try:
                ask(1)
            except RuntimeError:
                pass                    # Closing down.
        def lost():
            with lock:
                if not answer.done():
                    answer.set_exception(TimeoutError("I missed that. Your internet is slow right now, so say it again."))
        ask(2)
        for wait,act in ((SLOW,again),(LOST,lost)):
            timer = threading.Timer(wait,act)
            timer.daemon = True
            timer.start()
            answer.add_done_callback(lambda _,t=timer:t.cancel())
        return answer

    def at_home(self,pcm,voiced):
        text = meant(local.ears.hear(pcm),len(pcm)/32000,voiced)
        return "" if self.language in LATIN and foreign(text) else text

    def submit(self,serial,job,over="",held=None,sound=b""):
        """over: what Zenglide was saying itself meanwhile, so its own voice coming back is not taken for the user's.
        held: None unless it stopped talking to listen to this. Then whether a voice went on after that.
        sound: the phrase itself, when only the user's voice counts."""
        number = self.sent
        self.sent += 1
        if held is not None:
            self.deciding += 1
        def done(job):
            exc = job.exception()
            if not isinstance(exc,Stopped):
                text,error = ("",str(exc)) if exc else (job.result(),None)
                like = who.score(sound) if sound and text else None
                long = max(0.,len(sound)/32000-.6)      # without the quiet before and after it
                if like is not None and like<who.STRANGER and long>=1.1 and not is_stop(text):
                    text = ""                       # A whole sentence, and not the user's voice.
                    if not over and held is None:
                        self.app.post(self.app.stranger)
                if held is not None:
                    text = manners.meant(text,over,held or (like or 0)>=who.enough(long))
                    self.deciding -= 1
                    if text or job.exception() is None and manners.flat(job.result() or ""):
                        self.notice.right()
                    if not text and not self.deciding:
                        aloud.resume()          # "Mm-hm" is no reason to stop.
                elif over:
                    text,error = yours(text,over,like,long),None
                if text and (over or held is not None):
                    cut = aloud.interrupt()
                    self.app.post(lambda:self.app.cut_off(cut))
                self.app.post(lambda:self.arrived(serial,number,text,error))
        job.add_done_callback(done)

    # ---- called on the UI thread -------------------------------------------------

    def arrived(self,serial,number,text,error):
        """Hand phrases over in the order they were said."""
        if serial!=self.serial or number<self.next:
            return
        self.pieces[number] = " ".join(text.split())
        if error:
            # One lost phrase, or a minute without internet, must not turn the microphone off.
            self.failed += 1
            if self.failed in (1,4) or self.failed%20==0:
                self.app.overlay.answers.show(error)
            if FINAL.search(error):
                self.stop()
        else:
            self.failed = 0
        if not self.app.active and manners.ONLY_WAIT.fullmatch(self.pieces[number]):
            self.pieces[number] = ""        # "Wait." It has stopped talking and listens, and that is all they wanted.
        if is_stop(self.pieces[number]):
            # Never waits for the phrases before it. They are dropped too.
            for old in [n for n in self.pieces if n<=number]:
                del self.pieces[old]
            self.next = number+1
            if self.app.active:
                self.app.finish("Stopped",keep=True)
            else:
                aloud.hush()            # The work is over, but it may still be talking about it.
        while self.next in self.pieces:
            words = self.pieces.pop(self.next)
            self.next += 1
            if words:
                if not self.app.turn:
                    self.text = ""      # A new request, so the bar starts afresh.
                self.text = (self.text+" "+words).strip()[-1500:]
                self.app.tell(words,listening=self.talking,spoken=True)
        self.rest(serial)

    def began(self,serial):
        """Somebody started to speak."""
        if serial!=self.serial:
            return
        self.ready()
        self.app.warm()
        if getattr(self.app.turn,"spoken",False):
            self.app.turn.hearing = True        # A typed request is complete, whoever is talking.

    def rest(self,serial):
        """The user paused and every phrase is in, so what they asked is complete. The microphone stays on."""
        if serial==self.serial and not self.talking and self.next>=self.sent and hasattr(self.app.turn,"hear"):
            self.app.turn.heard_all()

    def stopped(self,serial):
        if serial!=self.serial:
            return
        self.recorder = None
        self.loud = 0.
        self.talking = False
        self.app.panel.settle()
        self.rest(serial)

    def forget(self):
        """The request was stopped, so words said before that no longer count."""
        if self.recorder:
            self.next = self.sent
            self.pieces.clear()
        self.text = ""

    def check(self):
        """Another language may need another way of listening. The microphone goes off then, and the next press uses it."""
        ears = self.app.session.ears() if self.recorder else None
        if self.recorder and self.here!=bool(ears and ears[0] is local.HERE):
            self.close()
            self.app.panel.settle()

    def stop(self):
        """The user turned it off: stop listening and use what was said."""
        if self.recorder:
            self.ending.set()

    def close(self):
        """Drop everything now."""
        self.serial += 1
        self.recorder = None
        self.loud = 0.
        self.talking = False
        for wire in self.wires:
            wire.cancel()
        self.wires,self.used = [],{}
