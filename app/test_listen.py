"""The microphone that stays on, commands through noise, long waits and the pointer's lean.

All sound here is made up on the spot. No microphone, no network, nothing is clicked."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from array import array
from concurrent.futures import Future
import math,os,random,sys,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import ears as E
import files
import panel as P
import voice as V

R,S = 16000,E.Stream.size


def talk(seconds,base=120,level=2600,seed=1):
    """Something voice-like: buzzing at a changing pitch, in syllables, with hissing between them."""
    q,out,phase = random.Random(seed),[],0.
    for i in range(round(seconds*R)):
        t = i/R
        phase += base*(1+.12*math.sin(t*5.1)+.05*math.sin(t*13))/R
        beat = (t*4.2)%1
        loud = math.sin(min(1,beat/.75)*math.pi)**.6 if beat<.75 else 0
        buzz = sum(math.sin(math.tau*phase*k)/k**.7*(1.6 if 4<=k<=6 else 1) for k in range(1,12))
        out.append(level*(loud*buzz/2.2+(q.gauss(0,.12) if beat>=.75 else 0)))
    return out


def room(seconds,level=12,seed=2):
    q = random.Random(seed)
    return [q.gauss(0,level) for _ in range(round(seconds*R))]


def add(*sounds):
    n = max(map(len,sounds))
    return [sum(s[i] for s in sounds if i<len(s)) for i in range(n)]


def pieces(sound):
    pcm = array("h",(max(-32768,min(32767,round(v))) for v in sound)).tobytes()
    return [pcm[i:i+S] for i in range(0,len(pcm)-S+1,S)]


VOICES = {base:talk(1.4,base,seed=base) for base in (90,120,180,240,300)}


def cuts(sound):
    """[(time handed over, seconds long)]"""
    p,found = E.Phrases(),[]
    for i,x in enumerate(pieces(sound)):
        got = p.feed(x)
        if got:
            found.append(((i+1)*E.TICK,len(got)/32000))
    return found


class Noise(unittest.TestCase):
    def test_every_voice_and_every_level_of_static(self):
        for base,voice in VOICES.items():
            for level in (10,120,400,800):
                with self.subTest(base=base,level=level):
                    got = cuts(add(room(1)+voice,room(7,level,base+level)))
                    self.assertTrue(got)
                    self.assertLess(got[-1][0],1+1.4+1.1,"it waited for the noise to stop")
                    self.assertGreater(sum(d for _,d in got),1.1,"part of the command was lost")

    def test_static_that_starts_while_talking(self):
        for base,voice in VOICES.items():
            with self.subTest(base=base):
                got = cuts(add(room(1)+voice+room(5),[0.]*round(1.9*R)+room(5,900,base)))
                self.assertTrue(got)
                self.assertLess(got[-1][0],1+1.4+1.1)

    def test_noise_alone_is_never_a_command(self):
        q = random.Random(5)
        hum = [900*math.sin(math.tau*120*i/R)+300*math.sin(math.tau*240*i/R) for i in range(5*R)]
        keys = room(5)
        for at in range(3000,len(keys)-900,2600):
            for k in range(700):
                keys[at+k] += q.gauss(0,3000)*math.exp(-k/120)
        gusts = [v*(1+.9*math.sin(i/3000)) for i,v in enumerate(room(5,700))]
        for name,sound in dict(static=room(5,1200),hum=room(1)+hum,typing=keys,gusts=gusts,silence=[0.]*(3*R)).items():
            with self.subTest(name):
                self.assertEqual(cuts(sound),[])

    def test_the_second_command_is_heard_over_noise_too(self):
        one,two = VOICES[120],VOICES[180]
        got = cuts(add(room(1)+one+[0.]*round(1.2*R)+two+[0.]*(2*R),room(1+1.4+1.2+1.4+2,500)))
        self.assertGreaterEqual(len(got),2)
        self.assertLess(got[0][0],1+1.4+1.1,"the first must be on its way before the second is spoken")

    def test_long_talk_is_cut_without_losing_any(self):
        sound = talk(17,130)
        p = E.Phrases()
        whole = b"".join(x for x in [p.feed(x) for x in pieces(sound)]+[p.last()] if x)
        self.assertGreater(len(whole)/32000,16.5)

    def test_random_scenes(self):
        for seed in range(24):
            q = random.Random(seed)
            voice,pre = VOICES[q.choice(list(VOICES))],q.uniform(.5,2)
            loud = q.uniform(5,700)
            got = cuts(add(room(pre)+voice,room(pre+1.4+4,loud,seed)))
            with self.subTest(seed=seed):
                self.assertTrue(got)
                self.assertLess(got[-1][0],pre+1.4+1.1)

    def test_quick_enough(self):
        p,sound = E.Phrases(),pieces(add(VOICES[120],room(4,400)))
        start = time.perf_counter()
        for x in sound:
            p.feed(x)
        self.assertLess((time.perf_counter()-start)/len(sound),.01,"a piece is 50 ms long")

    def test_made_up_words_are_dropped(self):
        for text in ("","Thank you.","Thanks for watching!","You","Bye.","Uh, um.","Mm-hmm","Subtitles by the community","..."):
            self.assertEqual(E.meant(text),"",text)
        for text in ("Open Chrome","Yes","No","Thank you page, open it","Stop.","Play music","Open YouTube","Two"):
            self.assertTrue(E.meant(text),text)
        self.assertEqual(E.meant("word "*40,.5),"")
        self.assertEqual(E.meant("open the notepad",.5,.1,"please open the notepad now"),"")
        self.assertTrue(E.meant("open the notepad",1.2,.9,"please open the notepad now"),"saying it twice is allowed")

    def test_words_that_turn_it_off(self):
        for text in ("Stop listening.","Turn off the mic","okay zenglide turn the microphone off","Mic off","Mute the microphone please"):
            self.assertTrue(E.off(text),text)
        for text in ("Stop","Turn off the lights","open the microphone settings","turn off the mic in Zoom","stop the music"):
            self.assertFalse(E.off(text),text)


class Mic:
    """A pretend microphone that plays a list of pieces in quick time."""
    size = S
    def __init__(self,sound=(),fail=None):
        self.sound,self.fail,self.closed = list(sound),fail,0
    def start(self):
        pass
    def fresh(self):
        if self.sound:
            head,self.sound = self.sound[:10],self.sound[10:]
            return head
        if self.fail:
            raise self.fail
        return QUIET
    def close(self):
        self.closed += 1


QUIET = pieces([0.]*S)[:1]


class StaysOn(unittest.TestCase):
    def setUp(self):
        self.jobs,self.app = [],Mock()
        self.lock = threading.Lock()
        self.app.post = lambda job:self.jobs.append(job)
        self.app.turn = None
        self.app.active = False
        self.v = V.Voice(self.app)
        self.addCleanup(self.v.close)

    def pump(self,seconds,until=lambda:False):
        end = time.monotonic()+seconds
        while time.monotonic()<end and not until():
            while self.jobs:
                self.jobs.pop(0)()
            time.sleep(.003)

    def begin(self,mics,words):
        said = iter(words)
        def wire(*_,**__):
            w = Mock()
            w.busy.locked.return_value = False
            w.transcribe.side_effect = lambda *a,**k:self.words(said)
            return w
        self.given = {}
        for name,value in (("Stream",Mock(side_effect=mics)),("Wire",wire)):
            p = patch.object(V,name,value)
            p.start()
            self.addCleanup(p.stop)
        self.v.start()

    def words(self,said):
        with self.lock:
            return next(said,"")

    def test_silence_never_turns_it_off(self):
        mic = Mic()
        self.begin([mic],[])
        # Each look gives another piece, so this is minutes of silence for it.
        self.pump(2.5)
        self.assertIsNotNone(self.v.recorder)
        self.assertEqual(mic.closed,0)
        self.app.finish.assert_not_called()

    def test_it_stays_on_after_a_command_and_ends_the_request(self):
        turn = Mock(waiting=False)
        def tell(words,listening,spoken):
            self.app.turn = turn
        self.app.tell.side_effect = tell
        self.begin([Mic(pieces(room(.5)+VOICES[120]+room(3)))],["open notepad"]*2)
        self.pump(3,lambda:turn.heard_all.called)
        self.app.tell.assert_called_once()
        self.assertEqual(self.app.tell.call_args.args[0],"open notepad")
        turn.heard_all.assert_called()
        self.assertIsNotNone(self.v.recorder)

    def test_a_noisy_room_does_not_hold_the_request_open(self):
        turn = Mock(waiting=False)
        self.app.tell.side_effect = lambda *a,**k:setattr(self.app,"turn",turn)
        self.begin([Mic(pieces(add(room(1)+VOICES[180],room(7,600))))],["open notepad"]*20)
        self.pump(3,lambda:turn.heard_all.called)
        turn.heard_all.assert_called()

    def test_only_the_user_turns_it_off(self):
        mic = Mic()
        self.begin([mic],[])
        self.pump(.2)
        self.v.stop()
        self.pump(1,lambda:self.v.recorder is None)
        self.assertIsNone(self.v.recorder)
        self.assertEqual(mic.closed,1)

    def test_a_lost_microphone_comes_back(self):
        bad,good = Mic(fail=OSError("unplugged")),Mic(pieces(room(.5)+VOICES[120]+room(2)))
        self.begin([bad,good],["scroll down"]*2)
        self.pump(4,lambda:self.app.tell.called)
        self.assertEqual(self.app.tell.call_args.args[0],"scroll down")
        self.assertEqual(bad.closed,1)
        self.assertIsNotNone(self.v.recorder)

    def test_a_failed_phrase_does_not_turn_it_off(self):
        self.begin([Mic()],[])
        self.v.sent = 3
        self.v.arrived(self.v.serial,0,"","No internet")
        self.v.arrived(self.v.serial,1,"open notepad",None)
        self.assertEqual(self.app.tell.call_args.args[0],"open notepad")
        self.assertFalse(self.v.ending.is_set())
        self.app.finish.assert_not_called()

    def test_stop_jumps_the_queue_and_leaves_the_mic_on(self):
        self.begin([Mic()],[])
        self.app.active = True
        self.v.sent = 4
        self.v.arrived(self.v.serial,2,"Stop.",None)
        self.app.finish.assert_called_once()
        self.assertFalse(self.v.ending.is_set())
        self.v.arrived(self.v.serial,0,"old words",None)
        self.app.tell.assert_not_called()
        self.v.arrived(self.v.serial,3,"open notepad",None)
        self.app.tell.assert_called_once()

    def test_a_slow_answer_is_asked_again(self):
        asked = []
        def wire(*_,**__):
            w = Mock()
            w.busy.locked.return_value = False
            def transcribe(*a,**k):
                asked.append(1)
                if len(asked)<3:
                    time.sleep(1.5)
                    return "slow"
                return "quick"
            w.transcribe.side_effect = transcribe
            return w
        self.v.wires = [wire() for _ in range(4)]
        with patch.object(V,"SLOW",.1):
            start = time.monotonic()
            self.assertEqual(self.v.transcribe(b"\0"*32000).result(3),"quick")
        self.assertLess(time.monotonic()-start,1)

    def test_the_wrong_alphabet_is_asked_again(self):
        w = Mock()
        w.busy.locked.return_value = False
        w.transcribe.side_effect = lambda pcm,model,language="en",prompt="":"scroll down" if prompt==V.HINT else "\u30b9\u30af\u30ed\u30fc\u30eb"
        self.v.wires = [w]*2
        self.assertEqual(self.v.transcribe(b"\0"*32000).result(3),"scroll down")
        self.assertFalse(E.foreign("caf\u00e9 d\u00e9j\u00e0 vu"))

    def test_an_answer_that_never_comes_is_given_up(self):
        w = Mock()
        w.busy.locked.return_value = False
        w.transcribe.side_effect = lambda *a,**k:time.sleep(1) or ""
        self.v.wires = [w]*4
        with patch.object(V,"LOST",.2),self.assertRaises(TimeoutError):
            self.v.transcribe(b"\0"*32000).result(3)


class Waiting(unittest.TestCase):
    """A video that takes minutes, in quick time."""
    def agent(self,screens):
        app = Mock()
        a = A.Agent(app,"m",Mock())
        a.window = 77
        self.clock = [1000.]
        a.hands = Mock()
        def pause(seconds):
            a.check()
            self.clock[0] += seconds
        a.hands.pause.side_effect = pause
        a.eyes = Mock()
        a.eyes.uia.tree.side_effect = lambda *_,**k:[Mock(**{"name":0}) and self.named(n) for n in screens(self.clock[0]-1000)]
        for name,value in (("u.IsWindow",lambda h:True),("H.title",lambda h:"Studio")):
            p = patch("agent."+name,value)
            p.start()
            self.addCleanup(p.stop)
        p = patch("agent.time.monotonic",lambda:self.clock[0])
        p.start()
        self.addCleanup(p.stop)
        return a

    @staticmethod
    def named(n):
        m = Mock()
        m.name = n
        return m

    def test_ends_when_the_words_show(self):
        a = self.agent(lambda t:["Generating","Prompt"]+(["Download video"] if t>30 else []))
        text = a.do_wait({"do":"wait","for":"Download"})
        self.assertIn("looks ready",text)
        self.assertLess(self.clock[0]-1000,40)

    def test_words_that_were_there_before_do_not_count(self):
        a = self.agent(lambda t:["Download old video"]+(["Download new video"] if t>25 else []))
        self.assertIn("looks ready",a.do_wait({"do":"wait","for":"Download"}))
        self.assertGreater(self.clock[0]-1000,25)

    def test_ends_when_the_busy_words_go(self):
        a = self.agent(lambda t:["Prompt"]+(["Generating 40%"] if t<33 else []))
        self.assertIn("looks ready",a.do_wait({"do":"wait","gone":"generating"}))
        self.assertGreater(self.clock[0]-1000,33)

    def test_a_blink_is_not_the_end(self):
        a = self.agent(lambda t:["Prompt"]+(["Generating"] if t<10 or t>10.8 else []))
        self.assertIn("Not ready",a.do_wait({"do":"wait","gone":"generating"}))

    def test_an_hour_long_job_is_one_line_and_never_gives_up(self):
        a = self.agent(lambda t:["Generating"]+(["Download"] if t>3600 else []))
        rounds = 0
        while True:
            a.acted = False
            a.perform({"do":"wait","for":"Download","minutes":120})
            rounds += 1
            self.assertTrue(a.idled)
            if "looks ready" in a.steps[-1]:
                break
            self.assertLess(rounds,60)
        self.assertEqual(len(a.steps),1)
        self.assertIn("Waited 60",a.steps[0])
        self.assertLess(rounds,30)

    def test_new_words_end_the_wait(self):
        a = self.agent(lambda t:["Generating"])
        a.hands.pause.side_effect = lambda s:(self.clock.__setitem__(0,self.clock[0]+s),a.hear("open notepad too"))
        self.assertIn("the user said more",a.do_wait({"do":"wait","for":"Download"}))
        self.assertIsNone(a.home)

    def test_stop_ends_the_wait(self):
        a = self.agent(lambda t:["Generating"])
        def pause(s):
            a.halt.set()
            a.check()
        a.hands.pause.side_effect = pause
        with self.assertRaises(A.Halt):
            a.do_wait({"do":"wait","for":"Download"})

    def test_the_users_own_window_is_not_followed(self):
        a = self.agent(lambda t:["Generating"])
        a.do_wait({"do":"wait","for":"Download"})
        with patch("agent.H.front_window",return_value=99),patch("agent.H.windows",return_value=[77,99]):
            a.follow()
            self.assertEqual(a.window,77)

    def test_a_finished_download_ends_it(self):
        with tempfile.TemporaryDirectory() as place:
            down = Path(place)/"Downloads"
            down.mkdir()
            (down/"old.mp4").write_bytes(b"1")
            with patch.object(files,"known",return_value=down),patch.object(files.Path,"home",return_value=Path(place)):
                a = self.agent(lambda t:[])
                a.had = files.arrivals()
                (down/"clip.mp4.crdownload").write_bytes(b"12")
                step = a.hands.pause.side_effect
                def pause(s):
                    step(s)
                    if self.clock[0]>1012 and not (down/"clip.mp4").exists():
                        (down/"clip.mp4.crdownload").rename(down/"clip.mp4")
                a.hands.pause.side_effect = pause
                text = a.do_wait({"do":"wait","download":True})
            self.assertIn(str(down/"clip.mp4"),text)
            self.assertIn(str(down/"clip.mp4").lower(),a.files)

    def test_odd_values_do_not_break_it(self):
        a = self.agent(lambda t:["x"])
        for step in ({"ms":None},{"for":None},{"for":7},{"for":["a",3]},{"gone":""},{"minutes":0,"for":"x"},{"ms":999999}):
            a.steps.clear()
            a.perform({"do":"wait",**step})
            self.assertTrue(a.steps[-1].startswith("Waited"),(step,a.steps))

    def test_whole_request_make_wait_post(self):
        """The one that failed: many looks while it is being made, then the rest is still done."""
        replies = [['{"do":"key","keys":"enter"}','{"do":"look"}']]+[['{"do":"wait","ms":3000}','{"do":"look"}']]*3 \
            +[['{"do":"wait","for":"Download"}']]*45+[['{"do":"key","keys":"ctrl+l"}'],['{"do":"say","text":"Posted"}','{"do":"done"}']]
        app,over,asked = Mock(),[],[]
        app.post = lambda job:job()
        app.apps.find.return_value = None
        app.conclude.side_effect = lambda agent,error:over.append(error)
        a = self.agent(lambda t:["Generating"])
        a.app = app
        class Wire:
            def lines(_,body,heard,*more):
                asked.append(body["model"])
                for line in replies.pop(0):
                    heard(line)
                return ""
            cancel = lambda _:None
        a.wire = Wire()
        a.follow = lambda:None
        a.do_key = lambda step:"Pressed "+step["keys"]
        view = A.View()
        view.text = "x"
        a.eyes.look.return_value = view
        a.titles = lambda:[]
        a.hear("make a video, wait until it is ready, then post it")
        with patch("agent.Eyes",return_value=a.eyes):
            a.run()
        self.assertEqual(over,[None])
        self.assertEqual(a.said,["Posted"])
        self.assertGreater(a.waited,45*60)
        self.assertEqual(replies,[])


class Lean(unittest.TestCase):
    def panel(self):
        p = Mock()
        p.scale,p.W,p.top = 1.25,600,0
        p.x.x = 960
        p.circle_at.return_value = (300,60)
        p.lean = P.Spring(0,130,19),P.Spring(0,130,19)
        p.leaned = 0.,0.
        return p

    def test_it_glides_in_small_even_steps(self):
        p,at = self.panel(),[]
        def cursor(ref):
            ref._obj.x,ref._obj.y = self.spot
        with patch.object(P.c.windll.user32,"GetCursorPos",cursor):
            self.spot = 1500,400
            for _ in range(60):
                P.Panel.watch(p,1/60)
            self.spot = 400,400                 # thrown to the other side
            for _ in range(60):
                P.Panel.watch(p,1/60)
                at.append(p.lean[0].x)
            for _ in range(60):
                last = P.Panel.watch(p,1/60)
        steps = [abs(a-b) for a,b in zip(at,at[1:])]
        self.assertLess(max(steps),1,"no jump bigger than a pixel")
        self.assertGreater(len({round(v*8) for v in at}),20,"it moves between pixels")
        self.assertLess(at[-1],-1.5)
        self.assertFalse(last,"it must come to rest, or it burns power")

    def test_drawn_between_pixels(self):
        from PIL import Image
        p = Mock(between={})
        p.stamp = P.Panel.stamp
        dot = Image.new("RGBA",(9,9))
        dot.paste((255,255,255,255),(3,3,6,6))
        def middle(x):
            canvas = Image.new("RGBA",(40,40))
            P.Panel.float_at(p,canvas,dot,x,10)
            a = canvas.getchannel("A").resize((40,1),Image.Resampling.BOX)
            v = list(a.tobytes())
            return sum(i*q for i,q in enumerate(v))/sum(v)
        seen = [middle(10+i/8) for i in range(17)]
        for i,x in enumerate(seen):
            self.assertAlmostEqual(x-seen[0],i/8,delta=.08)


if __name__=="__main__":
    unittest.main()
