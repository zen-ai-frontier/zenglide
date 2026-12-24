"""Waits to be called: by name, or by two claps. Only while the user has switched that on.

Everything happens on this PC. No sound is sent anywhere or written down. Once it is called, the microphone opens the ordinary way
and what it has heard since the call goes with it, so "Hey Zen, open Gmail" needs no pause."""
from array import array
from collections import deque
import cmath
import io
import math
import re
import threading
import time
import wave
import aloud
from ears import TICK,Phrases
from faults import note
import local
from microphone import Stream
from voice import locked
import who

RATE = 16000
HEAD = 1.7                      # seconds of a phrase that are looked at for the name
CALL = r"(?:hey+|hay|hi|hello|yo|ok(?:ay)?|a+y|wake up)"
ZEN = r"(?:zen+e?|xen|zan|zin|zem)"         # The model knows Zen from then, so "Hey then, let's go" stays quiet.
GLIDE = r"(?:[zsx][ea](?:nd?|m)|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|light|lied)"
NAME = re.compile(rf"^\W*(?:(?:um|uh|so|and|oh|well)\W+)*(?:{CALL}\W+(?:{GLIDE}|{ZEN})|ha?y?e?y?-?zen|{GLIDE})\b[\s,.!?:;-]*|^\W*hey (?:then|sen)\W*$",re.I)       # "Hey then!" and nothing more was a call
# Said on its own, the name is written in many ways: "Hey's in", "Hazen", "Hey Jen", "Zhang lied". Then the sound counts, not the letters.
ALONE = re.compile(r"(?:(?:h[ae](?:y+|i|igh)|ok(?:ay)?|hi|yo|hello|a+y)[szxj]+(?:[aei]|ai|ay|ei)[nm]n?e?[gd]?|ha+z+[aei]n|heygen|z(?:h?[aei]|ha)[nm]g?d?(?:[gc]?l[iy]+e?(?:d|t|de|te|ght)|l[ai]{1,3}))")
NOT = {"heysam","hisam","heyjim","hijim","hellosam","okaysam","oksam","yosam","hellojim"}
WAYS = "","name","clap","both"


def called(text):
    """What came after the name, or None when this was not a call."""
    found = NAME.match(text)
    if not found:
        sound = re.sub(r"[^a-z]","",text.lower())
        return "" if len(text.split())<=3 and sound not in NOT and ALONE.fullmatch(sound) else None
    return text[found.end():].strip() if found else None


class Claps:
    """Two claps and then nothing. A clap is sudden and short, and its sound sits in the middle with no note in it. A knock is a low
    thud, a click is high and thin, and a glass, a beep or a voice rings on a note. Two claps by one person also sound alike.

    It is judged against how quiet the room is, never by plain loudness: a laptop hears a clap across the room as softly as
    another microphone hears a cough, and in a bare room every clap has a long echo."""
    LEAST = 400
    def __init__(self):
        self.blocks = deque([(0,0.)]*90,maxlen=90)      # (peak, how bright) of each hundredth of a second
        self.raw = deque(maxlen=24)                     # and the sound of the last quarter second
        self.at = 0
        self.hits = []                                  # [when, how loud, what it sounds like]
        self.top = 0                                    # the loudest sound so far, to say what is wrong when nothing works

    def feed(self,piece):
        """True once, a moment after the second of two claps."""
        raw = array("h",piece[:len(piece)//2*2])
        done = False
        for i in range(0,len(raw)-159,160):
            x = raw[i:i+160]
            peak = max(max(x),-min(x))
            bright = 0.
            if peak>=self.LEAST:
                power = sum(v*v for v in x) or 1
                bright = sum((b-a)**2 for a,b in zip(x,x[1:]))/power
            self.top = max(self.top,peak)
            self.blocks.append((peak,bright))
            self.raw.append(x)
            self.at += 1
            done = self.look() or done
        return done

    def look(self):
        peak = self.blocks[-16][0]                      # judged once it is known how it died away
        if peak>=self.LEAST and peak>=max(self.blocks[i][0] for i in range(-22,-8)):
            b = list(self.blocks)
            loud = [p for p,_ in b]
            room = sorted(loud[:-19])[len(loud[:-19])//3]
            if peak>=3.5*room and max(loud[-20:-17])<peak*.45:
                tail = sum(loud[-10:])/10
                short = sum(p>peak*.5 for p in loud[-14:])<=5 and tail<peak*.36
                sound = short and max(v for _,v in b[-17:-13])>.1 and hands(sum(list(self.raw)[-18:-9],array("h")))
                self.hits.append((self.at,peak if sound else 0,sound))      # 0: loud, but no clap, so it spoils it
        self.hits = [h for h in self.hits if self.at-h[0]<150]
        if len(self.hits)>=2 and self.at-self.hits[-1][0]>=40:
            (a,x,one),(d,y,two) = self.hits[-2:]
            alone = len(self.hits)==2
            self.hits = []
            return alone and bool(x and y) and 12<=d-a<=80 and max(x,y)<=4*min(x,y) and sum(abs(v-w) for v,w in zip(one,two))<ALIKE
        return False


SIZE = 512                      # samples that are looked at, a thirtieth of a second
ALIKE = 1.2                    # how much the two may differ: 0 is the same, 2 has nothing in common
SOFT = [.5-.5*math.cos(2*math.pi*i/SIZE) for i in range(SIZE)]
TURN = [cmath.exp(-2j*math.pi*i/SIZE) for i in range(SIZE//2)]


def tones(x):
    """How much of each pitch is in it. An ordinary Fourier transform."""
    n = len(x)
    if n==1:
        return x
    even,odd = tones(x[::2]),tones(x[1::2])
    odd = [TURN[k*(SIZE//n)]*v for k,v in enumerate(odd)]
    return [a+b for a,b in zip(even,odd)]+[a-b for a,b in zip(even,odd)]


def hands(x):
    """How the sound of one clap is spread from low to high, or None when it was something else. Tuned on 105 recorded claps and 320 other noises."""
    peak = max(range(160,min(len(x)-600,640)),key=lambda i:abs(x[i]))
    power = [abs(v)**2+.001 for v in tones([v*w for v,w in zip(x[max(0,peak-128):],SOFT)])[:SIZE//2]]
    whole,step = sum(power[2:]),RATE/SIZE
    low,under,middle,over,high = (sum(power[max(2,int(a/step)):int(b/step)])/whole for a,b in ((60,500),(500,1000),(1000,2000),(2000,4000),(4000,8000)))
    if low>.25 or high>.35 or under+middle+over<.6 or max(power[2:])/whole>.17:
        return None
    after = x[peak+80:peak+560]
    first = after[:320]
    own = sum(v*v for v in first)+1
    note = max(sum(a*b for a,b in zip(first,after[k:]))/math.sqrt(own*(sum(v*v for v in after[k:k+320])+1)) for k in range(6,160))
    return (low,under,middle,over,high) if note<.52 else None       # A note repeats itself.


class Wake:
    """One stretch of waiting, on its own thread, until it is called or stopped."""
    def __init__(self,app,way):
        self.app,self.way = app,way
        self.ending = threading.Event()
        self.top,self.heard,self.trouble = 0,"",False       # the loudest sound, the last words that were no call, and no microphone
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def stop(self):
        self.ending.set()

    def run(self):
        mic = None
        try:
            while not self.ending.is_set():
                try:
                    mic = Stream()
                    mic.start()
                    if self.wait(mic):
                        mic = None              # It belongs to the app now.
                        return
                except (OSError,RuntimeError):
                    self.trouble = True         # No microphone right now. Look again in a while.
                finally:
                    if mic:
                        mic.close()
                self.ending.wait(5)
        except Exception as exc:
            note(exc)

    def wait(self,mic):
        phrases,claps = Phrases(),Claps()
        named,clapped = self.way in ("name","both"),self.way in ("clap","both")
        warm = asked = 0.
        shut,fresh,alive = False,True,time.monotonic()+4      # fresh: the phrase is not the middle of a longer one
        while not self.ending.is_set():
            now = time.monotonic()
            pieces = mic.fresh()
            if pieces:
                alive,self.trouble = now,False
                self.top = max(self.top,max(map(abs,array("h",b"".join(pieces)))))
            elif now-alive>2.5:
                raise OSError("no sound is arriving")
            if now-asked>1:
                asked,shut = now,locked()
            if named and now-warm>60:
                warm = now
                local.ears.warm() if not local.ears.proc else local.ears.later()
            if shut or aloud.speaking.is_set():
                phrases,claps = Phrases(),Claps()
                pieces = []
            for i,piece in enumerate(pieces):
                if clapped and claps.feed(piece):
                    return self.call("",mic,pieces[i+1:])
                phrase = phrases.feed(piece) if named else None
                if phrase:
                    first,fresh = fresh,phrases.ended
                    if first and phrases.said<=6:
                        rest = self.listen(phrase,self)
                        if rest is not None and who.on():
                            like = who.score(phrase)
                            if like is not None and like<.15:
                                rest,self.heard = None,""       # Somebody else called.
                        if rest is not None:
                            return self.call(rest,mic,pieces[i+1:])
            time.sleep(.03)
        return False

    @staticmethod
    def listen(phrase,me=None):
        """What was said after the name, or None. Only the start is looked at until the name is in it."""
        head = phrase[:round((HEAD+.4)*32000)]
        said = local.ears.hear(head)
        text = called(said)
        if me and text is None:
            me.heard = said
        if text is None or len(head)==len(phrase):
            return text
        whole = called(local.ears.hear(phrase))
        return text if whole is None else whole

    def call(self,rest,mic,pieces):
        self.app.post(lambda:self.app.woken(rest,mic,pieces))
        return True


def asked(text):
    """The way of waking that a request is about, "" to switch it off, or None when it is about something else."""
    text = " ".join(re.sub(r"[^\w' ]+"," ",text.lower()).split())
    if len(text.split())>14 or not re.search(r"\b(?:clap\w*|hey zen\w*|wake word|wake up (?:by|with|to|when i (?:say|call))|voice activation|your name|activate you|voice wake)\b",text):
        return None
    if re.search(r"\b(?:turn|switch|shut) (?:it |them |that )?off\b|\b(?:turn|switch) (?:the |my )?(?:clap\w*|hey zen\w*|wake \w+|voice \w+) off\b|\b(?:disable|stop|don't|do not|no more)\b",text):
        return ""
    if not re.search(r"\b(?:turn|switch) (?:the |my )?(?:.{0,30} )?on\b|\b(?:enable|activate|use|start|want|let me|make|can (?:you|i)|wake up|open|listen)\b",text) or re.match(r"(?:how|why|what|where|when|does|did|is|play|search|find|google)\b",text):
        return None
    clap,name = re.search(r"\bclap",text),re.search(r"\b(?:hey zen\w*|your name|say|name)\b",text)
    return "clap" if clap and not name else "name" if name and not clap else "both"


def chime():
    """Two soft notes: I'm listening."""
    global tune
    if not tune:
        rate,sound = 24000,array("h")
        for i in range(round(rate*.26)):
            t = i/rate
            v = 0.
            for start,f in ((0.,660.),(.09,990.)):
                if t>=start:
                    s = t-start
                    v += math.sin(2*math.pi*f*s)*min(1,s/.006)*math.exp(-s*17)
            sound.append(round(3600*v*min(1,(.26-t)/.03)))
        out = io.BytesIO()
        with wave.open(out,"wb") as w:
            w.setparams((1,2,rate,0,"NONE","NONE"))
            w.writeframes(sound.tobytes())
        tune = out.getvalue()
    import winsound
    try:
        winsound.PlaySound(tune,winsound.SND_MEMORY|winsound.SND_NODEFAULT)
    except RuntimeError:
        pass


tune = b""
