"""Waiting to be called: the name, two claps, and everything that must not count."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from array import array
import math
from pathlib import Path
import random
import sys
import time
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import notes as N
import wake as W

RATE = 16000


def quiet(seconds,level=60):
    return [random.gauss(0,level) for _ in range(round(RATE*seconds))]


def hiss(n,low=800,high=3000):
    """Noise with its strength where a real clap has it. Measured on recordings: the middle, hardly anything below 500 or above 4000."""
    a,b,fast,slow,out = 1-math.exp(-2*math.pi*high/RATE),1-math.exp(-2*math.pi*low/RATE),[0.,0.,0.],[0.,0.],[]
    for _ in range(n+200):
        v = random.gauss(0,1)
        for i in range(3):
            fast[i] += a*(v-fast[i])
            v = fast[i]
        for i in range(2):
            slow[i] += b*(v-slow[i])
            v -= slow[i]
        out.append(v)
    out = out[200:]
    top = max(map(abs,out))
    return [v/top for v in out]


def clap(loud=14000,seconds=.05):
    return [loud*v*math.exp(-i/RATE*75) for i,v in enumerate(hiss(round(RATE*seconds)))]


def note(pitch,loud=15000):
    return [loud*math.sin(2*math.pi*pitch*i/RATE)*math.exp(-i/RATE*45) for i in range(round(RATE*.09))]


def tick(loud=15000):
    return [loud*(-1)**i*math.exp(-i/RATE*400) for i in range(round(RATE*.02))]


def knock(loud=20000):
    return [loud*math.sin(2*math.pi*150*i/RATE)*math.exp(-i/RATE*60) for i in range(round(RATE*.06))]


def talk(seconds,loud=9000):
    return [loud*math.sin(2*math.pi*140*i/RATE)*(.6+.4*math.sin(2*math.pi*4*i/RATE))+random.gauss(0,300) for i in range(round(RATE*seconds))]


def pieces(samples):
    raw = array("h",(int(max(-32768,min(32767,v))) for v in samples)).tobytes()
    return [raw[i:i+1600] for i in range(0,len(raw)-1599,1600)]


class Claps(unittest.TestCase):
    def setUp(self):
        random.seed(4)

    def heard(self,*parts):
        c = W.Claps()
        return sum(c.feed(p) for p in pieces([v for part in parts for v in part]))

    def test_two_claps(self):
        for gap in (.17,.3,.5):
            for start in (1.,1.013,1.037):
                self.assertEqual(self.heard(quiet(start),clap(),quiet(gap),clap(11000),quiet(1)),1,(gap,start))
        self.assertEqual(self.heard(quiet(1,300),clap(20000),quiet(.3,300),clap(),quiet(1,300)),1,"a fan is running")

    def test_what_is_not(self):
        for name,parts in {"one":(quiet(1),clap(),quiet(2)),"three":(quiet(1),clap(),quiet(.3),clap(),quiet(.3),clap(),quiet(1)),"applause":(quiet(1),*[x for _ in range(12) for x in (clap(),quiet(.12))],quiet(1)),
                           "far apart":(quiet(1),clap(),quiet(1.2),clap(),quiet(1)),"knocks":(quiet(1),knock(),quiet(.3),knock(),quiet(1)),"talk":(quiet(1),talk(3),quiet(1)),
                           "typing":(quiet(1),*[x for _ in range(10) for x in (clap(1500,.01),quiet(.15))],quiet(1)),"one loud one soft":(quiet(1),clap(30000),quiet(.3),clap(5000),quiet(1))}.items():
            self.assertEqual(self.heard(*parts),0,name)
        for name,make in {"high notes":lambda:note(1800),"higher notes":lambda:note(2900),"beeps":lambda:note(1000),"low notes":lambda:note(300),"knocks on wood":lambda:[a+b*.3 for a,b in zip(knock(),clap(9000,.06))],"clicks":tick}.items():
            for gap in (.17,.3,.5):
                self.assertEqual(self.heard(quiet(1),make(),quiet(gap),make(),quiet(1)),0,(name,gap))
        self.assertEqual(self.heard(quiet(1),clap(),quiet(.3),note(1800),quiet(1)),0,"a clap and then something else")


    def test_quiet_microphones_and_bare_rooms(self):
        for echo,tail in ((.4,.25),(1.,.45)):
            for loud in (20000,2500):
                def c():
                    x = [v*(math.exp(-i/RATE/.0035)+tail*math.exp(-6.9*i/RATE/echo)) for i,v in enumerate(hiss(round(RATE*.35)))]
                    top = max(map(abs,x))
                    return [v*loud/top for v in x]
                self.assertGreaterEqual(sum(self.heard(quiet(1),c(),c(),quiet(1)) for _ in range(6)),5,(echo,loud))


class Asking(unittest.TestCase):
    def test_in_plain_words(self):
        for text,way in (("wake up when I clap","clap"),("Turn on hey zen","name"),("turn on voice activation","both"),("Turn clapping on please","clap"),("I want to clap twice and you open","clap"),
                         ("turn off clapping","" ),("stop waking up when I clap",""),("turn hey zen off",""),("I want to say your name or clap and you wake up","both")):
            self.assertEqual(W.asked(text),way,text)
        for text in ("open Gmail","search for how to clap","how do I clap louder","play the clapping song","remind me to wake up at 7","what is voice activation","wake up my other laptop tomorrow at nine and then send the long report to everyone"):
            self.assertIsNone(W.asked(text),text)

    def test_the_try_out_says_what_is_wrong(self):
        import desktop as D
        for state,word in ((dict(trouble=True,top=0,heard=""),"microphone"),(dict(trouble=False,top=90,heard=""),"almost no sound"),(dict(trouble=False,top=9000,heard="Hey Jen"),"Hey Jen"),(dict(trouble=False,top=9000,heard=""),"closer")):
            app = Mock(waiting=Mock(**state))
            D.Desktop.tried(app)
            self.assertIn(word,app.overlay.answers.show.call_args.args[0])


class Name(unittest.TestCase):
    def test_called(self):
        for text,rest in (("Hey Zen.",""),("Hey then!",""),("Hey's in.",""),("Hazen.",""),("Hey Jen.",""),("Zhang lied.",""),("Zeng Lai.",""),("Zen Lai",""),("Hey Zain",""),("Hey Zen, open Gmail.","open Gmail."),("Okay, Zen what's the time","what's the time"),("Zenglide, stop.","stop."),("Zem Glide. Close this tab.","Close this tab."),("Hey Zen Glide open Paint","open Paint"),
                          ("Hey Zen's light on","light on")):
            got = W.called(text)
            self.assertIsNotNone(got,text)
            if "'s light" not in text:
                self.assertEqual(got,rest)
        for text in ("I bought a zen garden","And then he said hey","Hey Ben, open the door","Hey Sam","","Then we go home","zen","okay so then I left","Hey then, let's go home","Okay, then we can leave.","Hey zebra","He's in.","Hey Sam.","Hey Jen, how are you today","Has he been","Hey man","Hey Ben","Hey John","Hi son","Okay","Hey"):
            self.assertIsNone(W.called(text),text)


class Waiting(unittest.TestCase):
    def go(self,way,parts,text=""):
        class Mic:
            closed = 0
            left = pieces([v for p in parts for v in p])
            def start(self): pass
            def fresh(self): return [self.left.pop(0) for _ in range(min(9,len(self.left)))] or [bytes(1600)]
            def close(self): self.closed += 1
        mic,app = Mic(),Mock()
        app.post.side_effect = lambda f:f()
        with patch.object(W,"Stream",lambda:mic),patch.object(W,"locked",lambda:False),patch.object(W.local,"ears",Mock(hear=Mock(return_value=text))):
            w = W.Wake(app,way)
            w.thread.join(3)
            w.stop()
            w.thread.join(2)
        return app.woken,mic

    def test_claps_hand_the_microphone_over(self):
        random.seed(4)
        woken,mic = self.go("clap",(quiet(1),clap(),quiet(.3),clap(),quiet(1)))
        woken.assert_called_once()
        self.assertEqual((woken.call_args.args[0],woken.call_args.args[1],mic.closed),("",mic,0))

    def test_nothing_happens_for_nothing(self):
        random.seed(4)
        woken,mic = self.go("both",(quiet(3),))
        woken.assert_not_called()
        self.assertEqual(mic.closed,1,"the microphone is let go")

    def test_off_unless_asked_for(self):
        self.assertEqual(N.load()["wake"],"")
        N.save(wake="nonsense")
        self.assertEqual(N.load()["wake"],"")
        self.assertEqual(set(__import__("panel").WAKE),set(W.WAYS))


if __name__=="__main__":
    unittest.main()
