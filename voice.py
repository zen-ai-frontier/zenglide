"""Listens while the agent works. Speech is cut at short pauses and each piece is
transcribed at once, so the first instruction is running while the next is still being said.
Nothing records until the user turns the microphone on. Then it stays on until they turn it off.
"""
import aloud
import ctypes as c
from concurrent.futures import Future,ThreadPoolExecutor
import re
import threading
import time
from spoken import is_stop
from ears import TICK,Phrases,foreign,meant,plain
import notes
from microphone import Stream
from faults import note
from wire import Stopped,Wire

MODEL = "openai/gpt-4o-mini-transcribe"
HINT = "Open Notepad, scroll down, stop."     # shows the service which alphabet to use
NO_EARS = "This AI can't turn speech into words. Add a key for that in the menu, under Settings, Voice, or type instead."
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
NAMED = re.compile(r"\b(?:[zsx][ea]nd?|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de)\b",re.I)


def across(text,over):
    """What the user said while Zenglide was talking, or nothing when it only heard itself."""
    mine,theirs = plain(text).split(),set(plain(over).split())
    if not mine:
        return ""
    fresh = [x for x in mine if x not in theirs]
    if CUT_IN.match(plain(text)) and fresh or is_stop(text) and fresh:
        return text
    if NAMED.search(text) and not NAMED.search(over):
        return text[NAMED.search(text).start():]
    # A few misheard words of its own must never become an order, so it takes a clear sentence that has little in common.
    return text if len(mine)>=4 and len(fresh)>=.75*len(mine) else ""


class Voice:
    def __init__(self,app):
        self.app = app
        self.recorder = None
        self.loud = 0.
        self.text = ""
        self.serial = 0
        self.talking = False        # somebody is speaking, or did a moment ago
        self.failed = 0
        self.wires,self.used = [],{}
        self.model,self.language = MODEL,"en"
        self.pool = ThreadPoolExecutor(max_workers=8,thread_name_prefix="speech")

    def level(self):
        """0 to 1 loudness right now, for the waveform."""
        return self.loud

    def start(self):
        app = self.app
        if self.recorder:
            return
        ears = app.session.ears()
        if not ears:
            app.overlay.answers.show(NO_EARS)
            return
        service,authorize = ears if isinstance(ears,tuple) else (None,lambda headers:app.session._authorize(headers))
        self.model,self.language = service.hears if service else MODEL,notes.load()["language"]
        self.serial += 1
        self.text = ""
        self.pieces = {}
        self.sent = self.next = self.failed = 0
        self.talking = False
        self.ending = threading.Event()
        try:
            self.recorder = Stream()
            self.recorder.start()
        except (OSError,RuntimeError) as exc:
            note(exc)
            self.recorder = None
            app.overlay.answers.show(NO_MIC)
            return
        app.panel.listening = True
        # Finish the slow handshakes before they are needed.
        while len(self.wires)<6:
            self.wires.append(Wire(authorize,service=service))
        self.ready()
        app.warm()
        threading.Thread(target=self.listen,args=(self.serial,self.recorder,self.ending),daemon=True).start()

    def ready(self):
        for wire in self.wires:
            if not wire.busy.locked():
                self.pool.submit(wire.warm)

    # ---- the listening thread ----------------------------------------------------

    def listen(self,serial,mic,ending):
        """Own thread, so a busy screen never drops audio."""
        going = lambda:serial==self.serial and not ending.is_set()
        phrases,early = Phrases(),None
        alive = time.monotonic()+4  # Bluetooth microphones can take seconds to wake.
        gone = None                 # when the microphone went away
        rested,told = True,False
        shut,asked = False,0.       # whether the PC is locked, looked at once a second
        over = mixed = False        # Zenglide is speaking itself, and this phrase began while it was
        silent = 0.                 # seconds of nothing at all, which no working microphone gives
        try:
            while going():
                try:
                    pieces = mic.fresh()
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
                    shut = locked()
                    if shut!=was:
                        phrases,early,rested = Phrases(),None,True
                        self.talking,self.loud = False,0.
                if shut:
                    pieces = []
                ours = aloud.speaking.is_set()
                if ours!=over:
                    if ours or not phrases.parts:
                        phrases,early = Phrases(),None
                    over = ours
                    if ours:
                        self.talking,self.loud,rested = False,0.,True
                if ours:
                    mixed = True
                elif not phrases.parts:
                    mixed = False
                for piece in pieces:
                    before = phrases.guess
                    phrase = phrases.feed(piece)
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
                        self.submit(serial,early if before and phrases.ended else self.transcribe(phrase,phrases.said),aloud.now.text if mixed and aloud.now else "")
                    if mixed:
                        self.loud = 0.
                    elif rested and phrases.spoken>=.2:
                        rested = False
                        self.talking = True
                        self.app.post(lambda:self.began(serial))
                    elif not rested and not phrases.parts and phrases.flat>=DONE:
                        rested = True
                        self.talking = False
                        self.app.post(lambda:self.rest(serial))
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
        answer = Future()
        # Very short clips are refused, so pad them with silence.
        whole = pcm+b"\0"*max(0,16000-len(pcm))
        before,lock,left = self.text[-200:],threading.Lock(),[2]
        def work(wire):
            text = error = None
            try:
                text = meant(wire.transcribe(whole,self.model,self.language,before),len(pcm)/32000,voiced,before)
                if self.language in LATIN and foreign(text) and not answer.done():
                    hint = HINT if self.language=="en" else ""
                    text = meant(wire.transcribe(whole,self.model,self.language,hint),len(pcm)/32000,voiced,hint) or text
            except Exception as exc:
                error = exc
            with lock:
                left[0] -= 1
                if answer.done():
                    return
                if error is None:
                    answer.set_result(text)
                elif not left[0]:
                    answer.set_exception(error)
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

    def submit(self,serial,job,over=""):
        """over: what Zenglide was saying itself meanwhile, so its own voice coming back is not taken for the user's."""
        number = self.sent
        self.sent += 1
        def done(job):
            exc = job.exception()
            if not isinstance(exc,Stopped):
                text,error = ("",str(exc)) if exc else (job.result(),None)
                if over:
                    text,error = across(text,over),None
                    if text:
                        aloud.hush()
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
        if is_stop(self.pieces[number]):
            # Never waits for the phrases before it. They are dropped too.
            for old in [n for n in self.pieces if n<=number]:
                del self.pieces[old]
            self.next = number+1
            if self.app.active:
                self.app.finish("Stopped",keep=True)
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
