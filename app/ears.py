"""Tells talking from noise, and cuts talking into phrases. Runs on this PC, nothing is sent from here.

Loudness alone cannot do it: static is as loud as a voice. A voice also has a pitch, a pattern that
repeats 75 to 400 times a second. Static, fans, typing and wind have none, and a hum never changes.
"""
from array import array
from collections import deque
from operator import mul
import re
from spoken import clean_transcript,rms_dbfs
from microphone import Stream

TICK = Stream.size/32000       # seconds in one piece of audio
CUT = .34                      # quiet this long ends a phrase
FLAT = .55                     # so does this long without a voice, however loud the room is
LONG = 5.                      # a phrase never waits longer than this
EARLY = .15                    # quiet that starts transcribing, in case the phrase is over
TAIL = .3                      # kept after the last voiced sound, for a final s or t
LAGS = range(10,54)            # 400 down to 75 repeats a second, at 4000 samples a second


def pitch(piece):
    """How strongly the sound repeats like a voice, 0 to 1."""
    raw = array("h",piece[:len(piece)//2*2])
    n = len(raw)//4
    if n<120:
        return 0.
    # Averaging fours also takes away most hiss.
    x = [a+b+c+d for a,b,c,d in zip(raw[0:4*n:4],raw[1:4*n:4],raw[2:4*n:4],raw[3:4*n:4])]
    mean = sum(x)/n
    x = [v-mean for v in x]
    power = [0.]
    for v in x:
        power.append(power[-1]+v*v)
    if power[-1]<n*16*64:
        return 0.
    best = 0.
    for lag in LAGS:
        both = (power[n-lag]*(power[n]-power[lag]))**.5
        if both:
            best = max(best,sum(map(mul,x,x[lag:]))/both)
    return best


class Phrases:
    """feed() takes audio pieces and returns finished phrases."""
    def __init__(self):
        self.history = deque(maxlen=round(6/TICK))
        self.recent = deque(maxlen=round(.6/TICK))
        self.before = deque(maxlen=round(.4/TICK))
        self.parts,self.levels = [],[]
        self.tune = []                  # loudness of the voiced pieces
        self.quiet = self.flat = 9.
        self.spoken = self.said = 0.    # seconds of voice in this phrase, and in the last one returned
        self.ever = False
        self.guess = None               # the phrase so far, once it looks finished
        self.level = self.floor = -90.
        self.voiced = self.ended = False # ended: the last phrase finished at a pause, not at its longest

    def feed(self,piece):
        level = self.level = rms_dbfs(piece)
        self.history.append(level)
        self.recent.append(level)
        floor = self.floor = sorted(self.history)[len(self.history)//5]
        loud = level>max(min(floor+9,-30),-52)
        # A hum has a pitch too, but it holds one level. A voice never does.
        steady = len(self.recent)==self.recent.maxlen and max(self.recent)-min(self.recent)<2.5
        # Nonstop talk fills most of the last seconds, so compare with the quietest moments only.
        low = sorted(self.history)[len(self.history)//12]
        self.voiced = level>max(low+4,-52) and not steady and pitch(piece)>=(.5 if self.parts else .58)
        self.quiet = 0. if loud else self.quiet+TICK
        if self.voiced:
            self.flat = 0.
            self.guess = None           # Still talking, so the early copy is no use.
            self.spoken += TICK
            self.tune.append(level)
            if not self.parts:
                self.parts,self.levels = list(self.before),[-90.]*len(self.before)
        else:
            self.flat += TICK
        if not self.parts:
            self.before.append(piece)
            return None
        self.parts.append(piece)
        self.levels.append(level if self.voiced else level-20)
        self.ended = self.quiet>=CUT or self.flat>=FLAT
        if self.quiet>=CUT:
            return self.take(len(self.parts))
        if self.flat>=FLAT:
            # The room is still loud, but nobody is talking. Do not wait for it.
            return self.take(len(self.parts)-round((self.flat-TAIL)/TICK),True)
        if (self.quiet>=EARLY or self.flat>=TAIL) and not self.guess and self.spoken>=.1:
            self.guess = b"".join(self.parts)
        if len(self.parts)*TICK>=LONG:
            # No pause to use, so cut at the quietest moment of the last second and a half.
            tail = round(1.5/TICK)
            start = len(self.parts)-tail
            return self.take(start+min(range(tail),key=lambda i:self.levels[start+i])+1)
        return None

    def take(self,n,drop=False):
        phrase,rest = self.parts[:n],[] if drop else self.parts[n:]
        self.guess = None
        real,self.said = self.spoken>=.1 and not self.drone(),self.spoken
        self.tune = []
        self.levels = self.levels[n:] if rest else []
        self.parts = rest
        self.before.clear()
        self.before.extend(phrase[-3:] if not rest else [])
        self.spoken = 0. if not rest else .2
        if not real:
            return None
        self.ever = True
        return b"".join(phrase)

    def drone(self):
        """A motor or hum that has just been switched on. It holds one level, which no voice does."""
        held = sorted(self.tune[1:])
        k = len(held)//8
        return len(held)>=9 and held[-1-k]-held[k]<.7

    def last(self):
        return self.take(len(self.parts)) if self.parts else None


# What speech-to-text writes when it is given noise. Only dropped when it is the whole phrase.
GHOSTS = re.compile(r"(?:(?:thank you|thanks)(?: (?:so|very) much)?(?: for (?:watching|listening|your (?:time|attention)))?|you|bye(?: bye)?|"
                    r"(?:please )?(?:like and )?subscribe.*|subtitles? by.*|transcri(?:bed|ption) by.*|the end|music|applause|silence|"
                    r"(?:u[hm]+|h+m+|mm+|a+h+|oh|er+m?|huh|mhm)(?: (?:u[hm]+|h+m+|mm+|a+h+|oh|er+m?|huh|mhm))*)",re.I)
OFF = re.compile(r"(?:(?:hey|ok|okay|(?:[zsx][ea](?:nd?|m)|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|slide|guide|lied)\b|please|now) )*(?:stop (?:listening|recording|transcribing|the (?:mic|microphone|transcription))|"
                 r"(?:turn|switch) (?:off (?:the |your )?(?:mic|microphone|transcription|listening)|(?:the |your )?(?:mic|microphone|transcription|listening) off)|"
                 r"(?:mic|microphone) off|mute (?:the |your |my )?(?:mic|microphone))(?: (?:now|please))*",re.I)


def plain(text):
    return " ".join(re.sub(r"[^\w' ]+"," ",text.lower()).split())


def meant(text,seconds=9.,voiced=9.,before=""):
    """The words worth acting on, or nothing when they were only made up from noise."""
    text = clean_transcript(text) or ""
    words = plain(text)
    n = len(words.split())
    if not n or GHOSTS.fullmatch(words):
        return ""
    if n>3+6*seconds:
        return ""               # Nobody talks that fast. It was invented.
    if n>=3 and voiced<.12*n and words in plain(before):
        return ""               # The earlier words, handed back for a cough.
    return text


def foreign(text):
    """English heard through noise sometimes comes back written in another alphabet."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and sum(ch<"\u0250" for ch in letters)<len(letters)/2


def off(text):
    return bool(OFF.fullmatch(plain(text)))
