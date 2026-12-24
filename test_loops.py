"""An AI that will not stop repeating itself, orders to be quiet, and sounds that are no words. Run build.py first."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import json,random,sys,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import manners
import voice as V
from spoken import is_stop
from test_agent import control


class Mad(unittest.TestCase):
    """Replies that go on and on. Nothing real is pressed."""
    def ask(self,reply,rounds=400):
        """reply(n) gives the lines of the nth reply. Returns (what was really done, how many replies it took, the last words)."""
        app,done,asked,over,end = Mock(),[],[0],threading.Event(),[None]
        app.apps.find.return_value = None
        app.conclude.side_effect = lambda agent,error:(end.__setitem__(0,error),over.set())
        app.post = lambda job:job()
        class Wire:
            def lines(_,body,heard,*more):
                asked[0] += 1
                if asked[0]>rounds:
                    raise AssertionError("it never ends")
                for line in reply(asked[0]):
                    heard(line)
                return ""
            def cancel(_):
                pass
        a = A.Agent(app,"m",Wire())
        eyes,view = Mock(),A.View()
        view.items,view.text = [control(name=n) for n in ("Details","More","Five")],"0 Details"
        eyes.look.return_value = view
        a.follow,a.hands,a.window = lambda:None,Mock(),0
        for kind in ("scroll","click","type","key","search","open","research","copy","url","drag","tabs"):
            def act(step,kind=kind):
                done.append(json.dumps(step,sort_keys=True))
                return {"scroll":"Scrolled up 10"}.get(kind,f"Did {kind} {step.get('keys') or step.get('text') or step.get('id') or ''}")
            setattr(a,"do_"+kind,act)
        with patch.object(A,"Eyes",return_value=eyes):
            a.hear("read me the table and tell me about it")
            a.heard_all()
            a.start()
            self.assertTrue(over.wait(20),"the request never ended")
        return done,asked[0],end[0] or " ".join(a.said)

    def test_the_same_step_for_ever(self):
        for step,most in (('{"do":"scroll","dir":"up","amount":10}',9),('{"do":"type","text":"npx tool","enter":true}',3),('{"do":"search","text":"cats"}',3),
                          ('{"do":"key","keys":"enter"}',9),('{"do":"key","keys":"ctrl+w"}',9),('{"do":"key","keys":"alt+f4"}',9),('{"do":"open","app":"Chrome"}',3),
                          ('{"do":"click","id":0}',24),('{"do":"research","ask":["x"]}',3)):
            done,replies,words = self.ask(lambda n:[step]*500)
            self.assertLessEqual(len(done),most,step)
            self.assertLessEqual(replies,3,step)
            self.assertIn("so I stopped",words)
            self.assertNotIn("same result",words)

    def test_steps_in_turn_for_ever(self):
        names = [{"do":"scroll","dir":"up"},{"do":"click","id":1},{"do":"key","keys":"down"},{"do":"type","text":"x"},{"do":"search","text":"y"},{"do":"scroll","dir":"down"}]
        for size in range(2,7):
            row = [json.dumps(x) for x in names[:size]]
            done,replies,_ = self.ask(lambda n:row*100)
            self.assertLessEqual(len(done),60,size)
            self.assertLessEqual(replies,3)

    def test_one_step_a_reply_for_ever(self):
        for step in ('{"do":"scroll","dir":"up"}','{"do":"key","keys":"tab"}','{"do":"click","id":0}','{"do":"type","text":"x"}','{"do":"look"}','{"do":"fly"}'):
            done,replies,words = self.ask(lambda n:[step])
            self.assertLessEqual(replies,25,step)
            self.assertTrue(words)

    def test_long_rows_of_keys_reply_after_reply(self):
        _,replies,_ = self.ask(lambda n:['{"do":"key","keys":"down"}']*30)
        self.assertLessEqual(replies,30)

    def test_anything_at_all_ends(self):
        rng = random.Random(4)
        pool = ['{"do":"scroll","dir":"up"}','{"do":"scroll","dir":"down"}','{"do":"click","id":0}','{"do":"click","id":77}','{"do":"key","keys":"down"}','{"do":"key","keys":"enter"}',
                '{"do":"type","text":"hi"}','{"do":"look"}','{"do":"say","text":"Working on it."}','{"do":"nonsense"}','{"do":"search","text":"z"}','{"do":','text']
        for _ in range(60):
            some = rng.sample(pool,rng.randint(1,4))
            self.ask(lambda n:[rng.choice(some) for _ in range(rng.randint(1,30))])

    def test_the_same_words_are_said_once(self):
        _,_,words = self.ask(lambda n:['{"do":"say","text":"Still looking for it."}']*30)
        self.assertLessEqual(words.count("Still looking"),1)

    def test_what_makes_sense_twice_still_works(self):
        for row in (['{"do":"click","id":2}']*4,['{"do":"key","keys":"down"}']*30,['{"do":"key","keys":"down"}','{"do":"key","keys":"space"}']*6,
                    ['{"do":"scroll","dir":"down"}']*3,['{"do":"key","keys":"ctrl+w"}']*3):
            done,_,words = self.ask(lambda n:[*row,'{"do":"say","text":"Ready."}','{"do":"done"}'])
            self.assertEqual((len(done),words),(len(row),"Ready."),row[0])

    def test_it_can_find_its_way_back(self):
        done,replies,words = self.ask(lambda n:['{"do":"scroll","dir":"up"}']*50 if n==1 else ['{"do":"say","text":"It was the 23rd."}','{"do":"done"}'])
        self.assertEqual((len(done),replies,words),(3,2,"It was the 23rd."))


class Scrolling(unittest.TestCase):
    def test_it_notices_that_nothing_moves(self):
        from PIL import Image
        a = A.Agent(Mock(),"m",Mock())
        a.window,a.hands,a.reach = 5,Mock(),Mock()
        still,moved = Image.new("L",(192,128),10),Image.new("L",(192,128),200)
        with patch.object(A.H,"bounds",return_value=(0,0,800,600)):
            a.glimpse = lambda:still
            self.assertIn("nothing moved",a.do_scroll({"dir":"up"}))
            self.assertIn("nothing moved",a.do_scroll({"dir":"up"}))
            with self.assertRaises(ValueError):
                a.do_scroll({"dir":"up"})
            views = iter([still,moved])
            a.glimpse = lambda:next(views)
            self.assertEqual(a.do_scroll({"dir":"down","amount":4}),"Scrolled down 4")
            views = iter([still,moved])
            self.assertEqual(a.do_scroll({"dir":"up","amount":4}),"Scrolled up 4")      # There is something above again.


class Commands(unittest.TestCase):
    def agent(self,said):
        a = A.Agent(Mock(),"m",Mock())
        a.window,a.eyes,a.words = 5,Mock(),"how about daily"
        a.eyes.uia.console.return_value = said
        return a

    def test_all_of_a_command_window_is_read(self):
        text = "\n".join(f"day {i}" for i in range(9000))
        a = self.agent(text)
        with patch.object(A.H,"kind",return_value="cascadia_hosting_window_class"),patch.object(A.H,"title",return_value="PowerShell"):
            self.assertIn("9000 lines",a.do_page({}))
            a.do_page({})
        self.assertEqual(len(a.notes),1)
        self.assertTrue(a.notes[0].endswith("day 8999"))

    def test_the_end_of_a_command_is_noticed(self):
        for line in ("PS C:\\Windows\\System32>","C:\\Users\\me>","me@pc:~/work$","$ ","❯"):
            self.assertTrue(A.PROMPT.search(line.rstrip() if line!="$ " else line),line)
        for line in ("Downloading 40%  of it","Total: 12 $ 5","<b>","Fetching C:\\x > out","│ 2026-12-24 │ 111 │"):
            self.assertFalse(A.PROMPT.search(line),line)

    def test_a_follow_up_may_run_the_next_command(self):
        with patch.object(A.H,"kind",return_value="cascadia_hosting_window_class"):
            a = self.agent("")
            with self.assertRaises(ValueError):
                a.shell("tool daily")
            a.chat = [("run the usage command in powershell","Done")]
            a.shell("tool daily")


class Quiet(unittest.TestCase):
    def test_every_way_to_say_stop(self):
        for text in ("You can stop speaking.","Please stop speaking.","Stop talking","okay you can stop talking now","just stop","Stop scrolling!","bro stop","can you stop repeating yourself",
                     "Stop saying the same thing","shut up","Stop it now please","stop doing that","What same result? Are you not reading it? You can stop speaking, okay?","I said stop","no no stop talking"):
            self.assertTrue(is_stop(text),text)
        for text in ("Stop the music","open the bus stop page","stop the download","don't stop","how do I stop a program","tell him to stop talking","close this and stop the video","Find me a stop sign","Open Notepad and scroll down."):
            self.assertFalse(is_stop(text),text)


class Made_up(unittest.TestCase):
    def hear(self,*answers,before="",voiced=9.,seconds=2):
        v = V.Voice(Mock())
        v.text,got,shown = before,list(answers),[]
        w = Mock()
        w.busy.locked.return_value = False
        def write(pcm,model,language="en",prompt=""):
            shown.append(prompt)
            return got[min(len(shown),len(got))-1]
        w.transcribe.side_effect = write
        v.wires = [w]
        return v.transcribe(b"\1\0"*16000*seconds,voiced).result(3)

    def test_the_hint_is_never_an_order(self):
        self.assertFalse(any(x in V.HINT.lower() for x in ("open","close","scroll","stop","type","click","delete")))
        self.assertEqual(self.hear("是的。",V.HINT),"")
        self.assertEqual(self.hear("是的。","Geç. "+V.HINT),"")

    def test_a_sound_is_not_a_foreign_word(self):
        self.assertEqual(self.hear("是的。","是的。"),"")
        self.assertEqual(self.hear("ご視聴","ご視聴",voiced=.3),"")
        self.assertEqual(self.hear("افتح لي بريدي الإلكتروني من فضلك","افتح لي بريدي الإلكتروني من فضلك"),"افتح لي بريدي الإلكتروني من فضلك")

    def test_the_words_from_before_do_not_come_back(self):
        old = "How much is that? You can run a command."
        self.assertEqual(self.hear("You can run a command.","mhm",before=old),"")
        self.assertEqual(self.hear("You can run a command.","You can run a command.",before=old),"You can run a command.")    # They did say it again.

    def test_a_yes_needs_a_question(self):
        for text in ("Yes.","是的。","ok","Yeah, sure","نعم","sí"):
            self.assertTrue(manners.YES.fullmatch(text),text)
        for text in ("yes open it","ok close this","right click"):
            self.assertFalse(manners.YES.fullmatch(text),text)


if __name__=="__main__":
    unittest.main()
