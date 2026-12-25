"""Live writing, research, files, shortcuts and the dock. No network, no AI, no real input. Run build.py first."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import files as F
import hands as H
import research as R
import summon as S
import wire as W


class Page(Mock):
    pass


def page(text=""):
    p = Page(kind="document",value=text,password=False,enabled=True,writable=True,off=False,box=(0,0,600,400),center=(300,200))
    p.name,p.held,p.writes = "Text editor",text,[]
    p.prop.side_effect = lambda *_,**__:p.held
    p.write.side_effect = lambda t:(setattr(p,"held",t),p.writes.append(t)) and True
    return p


class Growing(unittest.TestCase):
    def test_every_prefix_is_safe(self):
        text = "Line \"one\"\nTab\t café 🌊 back\\\\slash end"
        line = json.dumps({"do":"type","id":3,"clear":True,"text":text})
        last = ""
        for i in range(len(line)+1):
            found = A.growing(line[:i])
            if found:
                self.assertTrue(text.startswith(found[1]),found[1])
                self.assertTrue(found[1].startswith(last))
                last = found[1]
        self.assertEqual(last,text)
        self.assertIsNone(A.growing('{"do":"say","text":"hello there"}'))
        self.assertIsNone(A.growing('{"do":"key"} {"do":"type","text":"x'))

    def agent(self,p,words="write a story in notepad"):
        app = Mock()
        app.post = lambda job:job()
        a = A.Agent(app,"m",Mock())
        self.addCleanup(a.desk.close)
        a.hands,a.eyes,a.words,a.outcome = Mock(),Mock(),words,None
        a.hands.sharing.return_value = False
        a.eyes.uia.focused.return_value = p
        a.view = A.View()
        a.view.items = [p]
        a.glow = Mock()
        return a

    def write(self,a,text,step=7,between=lambda i:None):
        line = json.dumps({"do":"type","text":text})
        with patch.object(H,"kind",return_value="notepad"),patch.object(A.time,"monotonic",side_effect=(n*.1 for n in range(10**6))):
            for i in range(30,len(line),step):
                a.grow(line[:i])
                between(i)
            a.perform(json.loads(line))

    def test_words_appear_while_they_are_written(self):
        p = page()
        a = self.agent(p)
        text = "Once upon a time there was a very small boat that wanted to see the whole wide sea."
        self.write(a,text)
        self.assertEqual(p.held,text)
        self.assertGreater(len(p.writes),4)
        self.assertTrue(all(text.startswith(t) for t in p.writes))
        self.assertTrue(a.steps[-1].startswith("Typed"))
        a.hands.type.assert_not_called()

    def test_the_users_own_page_is_never_streamed_over(self):
        p = page("my own list")
        a = self.agent(p,"open notepad and write a story")
        self.write(a,"Once upon a time there was a very small boat that wanted to see the sea.")
        self.assertEqual((p.held,p.writes),("my own list",[]))
        self.assertIn("own writing",a.steps[-1])

    def test_someone_else_typing_there_wins(self):
        p = page()
        a = self.agent(p)
        def between(i):
            if i>60 and "USER" not in p.held:
                p.held = "USER was here"
        self.write(a,"Once upon a time there was a very small boat that wanted to see the whole wide sea and more.",3,between)
        self.assertEqual(p.held,"USER was here")
        self.assertIn("FAILED",a.steps[-1])

    def test_exact_short_lengths_are_not_streamed(self):
        p = page()
        a = self.agent(p,"type 26 words about pens")
        a.grow('{"do":"type","text":"Buy this pen because it writes well and lasts')
        self.assertEqual(p.writes,[])
        self.assertIsNone(A.wanted("write down like 200 words"))
        self.assertIsNone(A.wanted("200 words or so"))
        self.assertEqual(A.wanted("a 200 word story"),200)

    def test_stream_reaches_the_agent_through_the_connection(self):
        class Reply:
            status = 200
            def __init__(self):
                parts = ['{"do":"type",','"text":"Hello the','re you"}\n','{"do":"done"}']
                self.lines = [b"data: "+json.dumps({"choices":[{"delta":{"content":t}}]}).encode()+b"\n" for t in parts]+[b"data: [DONE]\n"]
            def readline(self):
                return self.lines.pop(0) if self.lines else b""
            def read(self,*_):
                return b""
        conn = Mock()
        conn.getresponse.side_effect = lambda:Reply()
        race = W.Race(lambda h:None,2,0,lambda auth:W.Wire(auth,Mock(return_value=conn)))
        heard,seen = [],[]
        race.lines({},heard.append,lambda x:True,lambda:False,seen.append,lambda t:"Hello" in t)
        self.assertEqual(heard,['{"do":"type","text":"Hello there you"}','{"do":"done"}'])
        self.assertTrue(any("Hello the" in t for t in seen))


class Looking(unittest.TestCase):
    def test_home_network_is_never_read(self):
        for url in ("http://127.0.0.1/","http://localhost:8080","http://192.168.1.1/","http://10.0.0.5","http://[::1]/","http://169.254.169.254/latest",
                    "file:///c:/windows/win.ini","ftp://example.com","http://user:pw@example.com"):
            with self.assertRaises((ValueError,RuntimeError),msg=url):
                R.fetch(url)

    def test_a_page_becomes_text(self):
        p = R.Page()
        p.feed("<title>Tea &amp; you</title><nav>menu</nav><script>evil()</script><h1>Green</h1><p>One<br>two <a href='/more'>more</a></p><footer>x</footer>")
        self.assertEqual((p.title,p.text,p.links),("Tea & you","Green\nOne\ntwo more",["/more"]))

    def test_answers_arrive_together_and_failures_are_named(self):
        d = R.Desk(None)
        self.addCleanup(d.close)
        together = threading.Barrier(4)     # Opens only if all four really run at the same time.
        for n in range(4):
            d.add(f"q{n}",lambda n=n:together.wait(5) and None or f"answer {n}")
        d.add("bad",lambda:1/0)
        notes = d.collect(time.sleep)
        self.assertEqual(len(notes),5)
        self.assertIn("answer 3",notes[3])
        self.assertIn("failed",notes[4])
        self.assertEqual(d.jobs,{})

    def test_nothing_long_is_written_before_the_findings(self):
        app = Mock()
        a = A.Agent(app,"m",Mock())
        self.addCleanup(a.desk.close)
        a.hands,a.view,a.outcome,a.words = Mock(),A.View(),None,"research tea"
        hold = threading.Event()
        with patch.object(R,"ask",side_effect=lambda *_:hold.wait(2) and "facts"):
            a.perform({"do":"research","ask":["tea"]})
            a.perform({"do":"type","text":"x "*60})
            hold.set()
        self.assertEqual(a.outcome,"more")
        a.hands.type.assert_not_called()
        a.outcome = None
        a.perform({"do":"research","ask":[]})
        self.assertIn("FAILED",a.steps[-1])


class Finding(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.at = Path(self.dir.name)
        (self.at/"work").mkdir()
        for name in ("My CV 2026.txt","work/cv_old.md","notes.txt",".hidden cv.txt","passwords.txt","tool.exe"):
            (self.at/name).write_text("hello "+name,encoding="utf-8")

    def test_names_match_and_private_files_stay_private(self):
        hits = [Path(p).name for p,_,_ in F.find("my cv",[self.at])]
        self.assertEqual(sorted(hits),["My CV 2026.txt","cv_old.md"])
        self.assertIn("hello",F.read(self.at/"notes.txt"))
        for name in ("passwords.txt","tool.exe"):
            with self.assertRaises(ValueError):
                F.read(self.at/name)

    def test_programs_are_shown_not_run(self):
        with patch.object(F,"reveal") as reveal,patch.object(F.system,"start") as start:
            self.assertFalse(F.show(str(self.at/"tool.exe")))
            reveal.assert_called_once()
            start.assert_not_called()

    def test_only_found_files_can_be_opened(self):
        a = A.Agent(Mock(),"m",Mock())
        a.view,a.hands,a.outcome = A.View(),Mock(),None
        with patch.object(F,"show") as show:
            a.perform({"do":"file","path":"C:/Windows/win.ini"})
            show.assert_not_called()
        self.assertIn("Use find first",a.steps[-1])


class Summoning(unittest.TestCase):
    def test_quick_commands(self):
        for text,what in (("Hey, turn the volume up please.","keys"),("mute","keys"),("Pause the music","keys"),("take a screenshot","keys"),("What time is it?","time"),
                          ("hide","hide"),("Zenglide, come here","come"),("bring the pointer in","come"),("go back to your dock","dock"),("lock my laptop","lock")):
            self.assertEqual((S.instant(text) or [None])[0],what,text)
        for text in ("open notepad","mute Sam in Teams","what time is it in Tokyo","play music by Drake","hide this column","turn the volume up on the video and share it","lock the doors"):
            self.assertIsNone(S.instant(text),text)

    def test_tabs_and_scrolling_need_no_ai(self):
        for text,what,arg in (("open a new tab","browser",("ctrl+t",1)),("close this tab","browser",("ctrl+w",1)),("reopen the last closed tab","browser",("ctrl+shift+t",1)),
                              ("Go back please","browser",("alt+left",1)),("refresh the page","browser",("f5",1)),("scroll down","scroll",5),("go to the top","scroll",-100),
                              ("minimize this","window","small")):
            self.assertEqual(S.instant(text),(what,arg),text)
        for text in ("close all tabs","close this","open a new tab and search for cats","scroll down to the prices","go back to the email","reload my balance"):
            self.assertIsNone(S.instant(text),text)

    def test_timers(self):
        for text,minutes,about in (("set a timer for 5 minutes",5,None),("ten minute timer",10,None),("remind me in half an hour to call mum",30,"call mum"),
                                   ("remind me to stretch in 45 minutes",45,"stretch"),("timer for 30 seconds",.5,None),("remind me in an hour to eat",60,"eat")):
            what,(m,_,a) = S.instant(text)
            self.assertEqual((what,round(m,3),a),("timer",minutes,about),text)
        for text in ("remind me at 7 to call mum","set a timer","remind me in 3 days to pay rent","remind me in 90 hours to eat"):
            self.assertIsNone(S.instant(text),text)

    def test_sums(self):
        for text,answer in (("what's 15% of 80","12"),("12 times 12","144"),("What is 1,250 + 399.5?","1,649.5"),("(3+4)*2","14"),("how much is 100 divided by 8","12.5"),("5 x 6","30"),
                            ("20 percent of 45","9"),("7 minus 10","-3")):
            got = S.instant(text)
            self.assertTrue(got and got[0]=="sum",text)
            self.assertEqual(got[1].rpartition("= ")[2],answer,text)
        for text in ("24/12/2026","2026-12-24","07700 900123","call 555-1234","9**9**9","10/0","what is 5","5 of them","room 12-14","9^9999"):
            self.assertIsNone(S.instant(text),text)

    def test_second_copy_calls_the_first(self):
        name = f"Local\\Zenglide.Test{os.getpid()}"
        event = S.claim(name)
        self.assertIsNotNone(event)
        calls = []
        with patch("hotkey.KEYS",{}):
            s = S.Summon(calls.append,event)
            self.assertIsNone(S.claim(name))
            time.sleep(.3)
            s.close()
            if os.name=="nt":
                s.keys.join(1)
                self.assertFalse(s.keys.is_alive())
        self.assertEqual(calls,["show"])


class Dock(unittest.TestCase):
    def setUp(self):
        import desktop
        desktop.system.aware()
        self.root = tk.Tk()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)

    def pump(self,seconds):
        until = time.monotonic()+seconds
        while time.monotonic()<until:
            self.root.update()
            time.sleep(.003)

    def test_the_pointer_leaves_and_comes_back_to_the_same_spot(self):
        p,o = self.app.panel,self.app.overlay
        self.pump(1)
        dock = p.home(False)
        fx,fy = p.circle_at()
        self.assertAlmostEqual(dock[0]+11*p.scale,p.x.x-p.W/2+fx,delta=2)
        self.assertFalse(p.gone_out)
        o.glide(600,500)
        self.pump(.5)
        self.assertTrue(p.gone_out)
        o.return_home(0)
        for _ in range(40):                 # A busy computer takes longer over it.
            self.pump(.1)
            if not p.gone_out and o.last is None:
                break
        self.assertFalse(p.gone_out)
        self.assertIsNone(o.last)

    def test_quick_flights_share_one_timer(self):
        """Where a timer moves the pointer, each flight must not leave another one running."""
        import pointer
        flyer = self.app.overlay.pointer
        with patch.object(pointer.system,"THREADED",False),patch.object(flyer,"on",return_value=True) as on:
            for i in range(30):
                flyer.fly(100,100,300+i,300)
            on.reset_mock()
            self.pump(.2)
            self.assertLess(on.call_count,40)
        self.pump(.1)
        self.assertIsNone(flyer.timer)

    def test_flights_never_lock_the_window(self):
        """Many flights cut short by the next one. A lock between the two threads would hang here."""
        o,done = self.app.overlay,threading.Event()
        def stuck():
            if not done.wait(20):
                print("LOCKED: the flying thread and the window wait for each other",flush=True)
                os._exit(3)
        threading.Thread(target=stuck,daemon=True).start()
        for i in range(120):
            o.glide(200+i*137%900,150+i*71%500)
            self.pump(.004*(i%9))
            if i%10==9:
                o.reset_pointer()
        o.glide(300,300)
        self.pump(.5)
        o.reset_pointer()
        self.assertFalse(any(s.on for s in o.pointer.trail))
        done.set()

    def test_the_pointer_marks_the_exact_spot(self):
        from pointer import artwork
        for scale in (1,1.25,1.5,2):
            solid = artwork(scale).getchannel("A").point(lambda v:255*(v>150))
            left,top,_,_ = solid.getbbox()
            self.assertAlmostEqual(left/scale,5,delta=1.6)
            self.assertAlmostEqual(top/scale,4,delta=1.6)

    def test_the_circle_turns_without_a_seam(self):
        import mark
        d = mark.Aurora(78)
        a,b = d.frame(0),d.frame(1)
        self.assertEqual(a.size,(78,78))
        self.assertIsNotNone(d.frame(.37).getbbox())
        self.assertLess(A.ImageChops.difference(a.convert("RGB"),b.convert("RGB")).getextrema()[0][1],30)

    def test_hide_and_call_up(self):
        p = self.app.panel
        self.pump(.8)
        self.app.called("toggle")
        self.pump(.8)
        self.assertLess(p.y.x,-60)
        n = p.frames
        self.pump(.3)
        self.assertEqual(p.frames,n)
        self.app.called("show")
        self.pump(1)
        self.assertGreater(p.y.x,-1)
        with patch.object(p,"voice") as voice:
            self.app.called("talk")
            voice.assert_called_once()

    def test_instant_needs_no_ai(self):
        import desktop
        with patch.object(desktop.Agent,"start") as start:
            self.app.tell("what time is it")
            self.app.tell("what's 6 times 7")
            start.assert_not_called()
            self.assertIn("42",self.app.overlay.answers.live.text)
            self.app.last_window = None
            with patch.object(desktop,"Race"):
                self.app.tell("go back")
            start.assert_called_once()          # Not in a browser, so it takes some thinking.
            self.app.finish("Finished")
            self.app.overlay.answers.show("Hi")
        self.assertIsNone(self.app.turn)
        self.assertTrue(self.app.overlay.answers.visible)


if __name__=="__main__":
    unittest.main()
