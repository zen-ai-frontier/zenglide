"""Speaking: what is said when, which word it has got to, and how the user cuts in. Nothing is played and nothing is sent."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import aloud
import brain as B
import desktop
import notes as N
from voice import across


class Box:
    """A loudspeaker that plays a hundred times too fast."""
    made = []
    def __init__(self):
        Box.made.append(self)
        self.sound,self.written,self.began = b"",0,None
    def put(self,sound):
        self.began = self.began or time.monotonic()
        self.sound += sound
        self.written += len(sound)//2
    def played(self):
        return min(self.written,int((time.monotonic()-self.began)*aloud.RATE*100)) if self.began else 0
    def loud(self): return .5
    def near(self): return -15.
    def pause(self,on): pass
    def close(self): pass


class Line:
    """The way to a service that turns every letter into a hundredth of a second."""
    def __init__(self,fail=()):
        self.asked,self.fail,self.service,self.stop = [],fail,None,Mock(is_set=lambda:False)
    def sound(self,text,voice,heard):
        self.asked.append(text)
        if len(self.asked) in self.fail:
            raise RuntimeError("no credit")
        for _ in text:
            heard(b"\1\0"*(aloud.RATE//100)+b"\1"*(0))


class Speaking(unittest.TestCase):
    def setUp(self):
        Box.made = []
        self.line,self.plain = Line(),[]
        def windows(reply,parts,kept):
            self.plain += [x[2] for x in parts]
        for p in (patch.object(aloud,"Speaker",Box),patch.object(aloud,"windows",windows),patch.object(aloud,"mouth",lambda:(None,None,"river")),patch.object(aloud,"note",lambda *_:None)):
            p.start()
            self.addCleanup(p.stop)
        aloud.wire = self.line
        self.addCleanup(aloud.hush)

    def done(self,seconds=6):
        end = time.monotonic()+seconds
        while aloud.speaking.is_set() and time.monotonic()<end:
            time.sleep(.01)
        self.assertFalse(aloud.speaking.is_set(),"it ends by itself")

    def test_sentence_by_sentence_while_it_is_written(self):
        whole = "The first sentence is finished here. The second one comes a little later. Bye."
        aloud.grow(whole[:50],False)
        time.sleep(.15)
        self.assertEqual(self.line.asked,["The first sentence is finished here."])
        aloud.grow(whole,True)
        self.done()
        self.assertEqual(" ".join(self.line.asked),whole)
        self.assertEqual(self.plain,[])
        self.assertAlmostEqual(aloud.now.where(),len(whole),delta=1)

    def test_more_after_it_was_over(self):
        aloud.grow("I am opening the page for you now.")
        time.sleep(.05)
        aloud.grow("I am opening the page for you now. It is a recipe with eleven steps.")
        self.done()
        self.assertEqual(" ".join(self.line.asked),"I am opening the page for you now. It is a recipe with eleven steps.")

    def test_a_different_answer_takes_over(self):
        aloud.grow("Something long that nobody wants to hear any more today. "*4)
        time.sleep(.05)
        old = aloud.now
        aloud.grow("A new answer, which is the one that counts.")
        self.assertTrue(old.off)
        self.done()
        self.assertEqual(self.line.asked[-1],"A new answer, which is the one that counts.")

    def test_the_windows_voice_says_what_the_service_could_not(self):
        self.line.fail = (2,3)
        aloud.grow("The first sentence is finished here. The second one is the unlucky one. The third one follows after it.")
        self.done()
        self.assertEqual(self.plain,["The second one is the unlucky one.","The third one follows after it."])

    def test_no_loudspeaker(self):
        with patch.object(aloud,"Speaker",side_effect=OSError("none")):
            aloud.grow("Nobody will hear this sentence at all.")
            self.done()

    def test_hush(self):
        aloud.grow("A long answer that goes on and on for a while. "*20)
        aloud.hush()
        self.assertFalse(aloud.speaking.is_set())
        self.assertIsNone(aloud.spot())

    def test_the_whole_paragraph_is_never_read_again(self):
        """What a user heard: every new sentence came with all the earlier ones, and those were read out again."""
        parts = ["I'm opening your subscriptions.","Now I'm on the billing page.","Your plan is cancelled and stays on until the third."]
        for n in range(1,4):
            whole = " ".join(parts[:n])
            aloud.grow(whole,True,len(whole)-len(parts[n-1]),(7,n))
            self.done()
        self.assertEqual(self.line.asked,parts)
        self.line.asked.clear()
        text = "x"*1500+" The last sentence of a long day, which is new."        # the start of it has been cut away to fit
        aloud.grow(text,True,1501,(7,4))
        self.done()
        self.assertEqual(self.line.asked,["The last sentence of a long day, which is new."])

    def test_a_finished_answer_that_gets_longer(self):
        aloud.grow("One sentence that is long enough to be said.",True)
        self.done()
        aloud.grow("One sentence that is long enough to be said. And another one that was added.",True)
        self.done()
        self.assertEqual(self.line.asked,["One sentence that is long enough to be said.","And another one that was added."])

    def test_a_statement_with_a_letter_changed_goes_on_where_it_was(self):
        aloud.grow("The first sentence is finished here. The sec",False,0,(1,1))
        time.sleep(.1)
        aloud.grow("“The first sentence is finished here. The second one ends it.",True,0,(1,1))
        self.done()
        self.assertEqual(self.line.asked,["The first sentence is finished here.","The second one ends it."])

    def test_results_are_heard_and_old_news_is_dropped(self):
        slow = Line()
        def sound(text,voice,heard):
            slow.asked.append(text)
            time.sleep(.15)
            heard(b"\1\0"*aloud.RATE)
        slow.sound = sound
        aloud.wire = slow
        texts = ["The cheapest flight is two hundred dollars.","I'm opening the airline's page now.","It is open for you."]
        for n in range(3):
            whole = " ".join(texts[:n+1])
            aloud.grow(whole,True,len(whole)-len(texts[n]),(1,n+1))
        self.done()
        self.assertEqual(slow.asked,[texts[0],texts[2]])

    def test_paused_and_carried_on(self):
        class Slow(Box):
            stops = []
            lost,since = 0.,None
            def pause(self,on):
                self.stops.append(on)
                if on: self.since = time.monotonic()
                else: self.lost,self.since = self.lost+time.monotonic()-self.since,None
            def played(self): return min(self.written,int(((self.since or time.monotonic())-self.began-self.lost)*aloud.RATE)) if self.began else 0
        with patch.object(aloud,"Speaker",Slow):
            aloud.grow("One two three four five six seven eight nine ten eleven twelve thirteen fourteen.",True,0,(1,1))
            time.sleep(.1)
            aloud.pause()
            time.sleep(.1)
            self.assertEqual(aloud.level(),0)
            aloud.resume()
            time.sleep(.1)
            self.assertEqual(Slow.stops,[True,False])
            aloud.pause()
            key,heard,rest = aloud.interrupt()
        self.assertEqual(key,(1,1))
        self.assertTrue(heard.startswith("One two") and rest.endswith("fourteen."),(heard,rest))
        self.assertEqual((heard+" "+rest).split(),"One two three four five six seven eight nine ten eleven twelve thirteen fourteen.".split())
        self.assertFalse(aloud.speaking.is_set() or aloud.holding.is_set())
        aloud.grow("One two three four five six seven eight nine ten eleven twelve thirteen fourteen. And more of it now.",True,0,(1,1))
        self.assertFalse(aloud.speaking.is_set(),"what was cut off stays cut off")

    def test_a_first_word_and_then_the_answer(self):
        self.assertTrue(aloud.lead("Sure."))
        self.assertFalse(aloud.lead("On it."),"one is enough")
        aloud.grow("It is open for you now, on the left.",True,0,(3,1))
        self.done()
        self.assertEqual(self.line.asked,["Sure.","It is open for you now, on the left."])
        self.assertFalse(aloud.lead(""))

    def test_what_is_said(self):
        self.assertEqual(aloud.clean("See **this**: https://www.example.com/a/b?c=1 now"),"See this : example.com now")
        self.assertEqual(aloud.clean("—"),"")
        for text in ("你好。今天天气很好。我们去公园吧。","No full stop","Dr. Smith paid $3.50 today. Then he left the shop.","a\n\nb"):
            r = aloud.Reply()
            r.grow(text,True)
            self.assertEqual("".join(text[a:a+n] for a,n,_ in r.parts).strip(),text.strip())

    def test_cutting_in(self):
        over = "I closed the six tabs about cooking, and the rest of them are still open for you."
        for heard,kept in (("the six tabs about cooking",""),("closed a six tab about cooking and",""),("Stop.","Stop."),("wait, not those","wait, not those"),("",""),("mm the rest",""),
                           ("Zenglide open Spotify","Zenglide open Spotify"),("please bring back my recipe pages now","please bring back my recipe pages now"),("still open for you",""),("play music","")):
            self.assertEqual(across(heard,over),kept,heard)
        self.assertEqual(across("stop",  "Say stop when you want me to end."),"")


class Boxes(unittest.TestCase):
    """Answers in boxes of their own, that can be moved and put away."""
    def setUp(self):
        for p in (patch.object(N,"FILE",Path(tempfile.mkdtemp())/"n.json"),patch("vault.load",lambda *_:None),patch("vault.save",lambda *_:None),patch.object(aloud,"grow"),patch.object(aloud,"say")):
            p.start()
            self.addCleanup(p.stop)
        desktop.aware()
        self.root = tk.Tk()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)
        self.errors = []
        self.root.report_callback_exception = lambda *a:self.errors.append(a)
        self.addCleanup(lambda:self.assertEqual(self.errors,[]))

    def pump(self,seconds):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.root.update()
            time.sleep(.004)

    def turn(self,spoken):
        self.app.turn = Mock(spec=["words","spoken"],words="how high is Everest",spoken=spoken)
        return self.app.turn

    def test_spoken_questions_get_spoken_answers(self):
        for how,spoken,loud in (("talk",True,1),("talk",False,0),("always",False,1),("never",True,0)):
            N.save(aloud=how)
            aloud.grow.reset_mock()
            self.app.reply(self.turn(spoken),"8,849 metres.")
            self.assertEqual(aloud.grow.call_count,loud,(how,spoken))
            box = self.app.overlay.answers.live
            self.assertEqual((box.text,box.heading,box.loud),("8,849 metres.","How high is Everest",bool(loud)))
        self.app.turn = None

    def test_old_settings_still_count(self):
        for old,new in ((True,"always"),(False,"talk"),("never","never"),("x","talk"),([],"talk"),(None,"talk")):
            self.assertEqual(N.choices({"aloud":old})["aloud"],new)

    def drag(self,box,dx,dy):
        at = lambda x,y:Mock(x=60,y=60,x_root=x,y_root=y)
        x,y = box.x.x+60,box.y.x+60
        box.down(at(x,y))
        for i in range(1,6):
            box.move(at(x+dx*i/5,y+dy*i/5))
        box.release(at(x+dx,y+dy))

    def test_it_goes_away_by_itself_and_never_blocks_a_click(self):
        a = self.app.overlay.answers
        a.show("Done, all six are closed.")
        box = a.live
        self.pump(.4)
        x,y = box.x.x+20,box.y.x+20
        a.avoid(x,y)
        self.assertFalse(box.covers(x,y),"never in the way of its own click")
        box.stay = 0
        self.pump(.8)
        self.assertFalse(box.up)

    def test_moved_kept_and_remembered(self):
        a = self.app.overlay.answers
        a.show("One")
        box = a.live
        self.pump(.3)
        self.drag(box,-500,-300)
        self.pump(.4)
        self.assertEqual(box.stay,float("inf"))
        there = N.load()["box"]
        self.assertTrue(0<there[0]<1 and 0<there[1]<1,there)
        box.close()
        self.pump(.6)
        a.show("Two")
        self.assertEqual(list(a.live.spot),there)

    def test_put_away_in_the_side_and_taken_out(self):
        a = self.app.overlay.answers
        a.show("Keep this")
        box = a.live
        self.pump(.3)
        self.drag(box,400,0)
        self.pump(.5)
        self.assertEqual((box.side,a.live),(1,None))
        a.show("Another")
        self.pump(.3)
        self.assertIsNot(a.live,box)
        a.clear()
        self.pump(.4)
        self.assertTrue(box.up,"what the user put away stays")
        here = Mock(x=0,y=0,x_root=10,y_root=10)
        box.down(here)
        box.release(here)
        self.pump(.5)
        self.assertEqual((box.side,box.text),(0,"Keep this"))

    def test_only_so_many(self):
        a = self.app.overlay.answers
        for i in range(9):
            a.show(f"Answer {i}")
            a.live.dock(1 if i%2 else -1)
            self.pump(.05)
        self.pump(.4)
        self.assertLessEqual(len(a.boxes),5)
        for side in (-1,1):
            tops = sorted(b.y.goal for b in a.boxes if b.up and b.side==side)
            self.assertTrue(all(y-x>=a.px(38) for x,y in zip(tops,tops[1:])),tops)

    def test_its_place_is_there_before_the_answer(self):
        a = self.app.overlay.answers
        a.work("How high is Everest",["Looking"])
        box = a.live
        self.pump(.2)
        a.work("How high is Everest",["Looking","Thinking"])
        self.assertIs(a.live,box)
        a.reply("8,849 metres.","How high is Everest")
        self.assertIs(a.live,box,"the answer comes in the same place")
        self.assertIsNone(box.trail)
        a.work("How high is Everest",["Looking"])
        self.assertIsNone(box.trail,"an answer is never taken back")
        a.clear()
        a.unwanted = ""
        a.work("Next",["Looking"])
        a.rest()
        self.pump(.6)
        self.assertIsNone(a.live,"nothing to say, so nothing stays")
        a.work("Next",["Looking"])
        a.dismiss(a.live)
        a.work("Next",["Looking","Thinking"])
        self.assertIsNone(a.live,"closed means closed")
        self.assertFalse(a.waved("The answer"),"but the answer itself still comes")

    def test_a_long_answer_is_only_begun_out_loud(self):
        text = "The first sentence says it all and is of a good length. "*12
        self.assertLess(len(aloud.gist(text)),340)
        self.assertTrue(aloud.gist(text).rstrip().endswith("."))
        for same in ("Short.","x"*900):
            self.assertEqual(aloud.gist(same),same)

    def test_who_can_speak(self):
        self.assertIsNone(self.app.mouth())
        self.app.session.use("mock-placeholder-key",B.OpenRouter())
        service,_,voice = self.app.mouth()
        self.assertEqual((service.speak("hi",voice)["voice"],service.speak("hi","windows")["voice"]),("daniel","daniel"))
        N.save(voice="windows")
        self.assertIsNone(self.app.mouth())
        N.save(voice="river")
        self.app.session.use("mock-placeholder-key",B.Claude())
        self.assertIsNone(self.app.mouth(),"it falls back to Windows")


    def test_closed_means_closed(self):
        turn = self.turn(True)
        self.app.reply(turn,"Everest is the highest mountain",False)
        self.app.overlay.answers.dismiss(self.app.overlay.answers.live)
        aloud.grow.reset_mock()
        self.app.reply(turn,"Everest is the highest mountain, at 8,849 metres.")
        self.assertIsNone(self.app.overlay.answers.live)
        aloud.grow.assert_not_called()
        self.app.turn = None


class Sense(unittest.TestCase):
    def test_plain_conversation(self):
        for words in ("how are you","Hey, tell me a joke!","what do you think about pineapple on pizza?","I'm bored","thanks","do you believe in ghosts"):
            self.assertTrue(A.CHAT.fullmatch(words),words)
        for words in ("what do you think of this","what do you think about my email","tell me a joke and open Spotify","thanks, now close it","how are you open notepad","what do you think is on the page","good morning, check my mail"):
            self.assertFalse(A.CHAT.fullmatch(words),words)

    def agent(self):
        app = Mock()
        app.post = lambda job:job()
        with patch.object(A,"Desk"):
            a = A.Agent(app,A.MODEL,Mock(),None)
        a.hands,a.eyes,a.window = Mock(),Mock(),7
        a.hands.pause = lambda s=0:time.sleep(min(s,.01))
        return a

    def test_undo_brings_every_tab_back(self):
        a,tabs = self.agent(),[1,2]
        a.eyes.uia.tabs = lambda h:tabs
        a.hands.keys.side_effect = lambda k:tabs.append(k)
        A.SHUT[:] = [(7,6,0)]
        with patch.object(A.files,"past",[]),patch.object(A.u,"IsWindow",return_value=True):
            self.assertEqual(a.do_undo({}),"Reopened 6 of 6 closed tabs")
        self.assertEqual(A.SHUT,[])
        A.SHUT[:] = [(7,6,0)]
        with patch.object(A.files,"past",[["x"]]),patch.object(A.files,"back",return_value=1):
            self.assertEqual(a.do_undo({}),"Put back 1 of 1 files","the files were later")
        A.SHUT.clear()

    def test_settings_page_is_not_the_change(self):
        for words,more in (("make it dark","more"),("open bluetooth settings",None),("open settings and turn on dark mode","more")):
            a = self.agent()
            a.words,a.outcome,a.settle = words,None,lambda *_:None
            with patch.object(A.H,"windows",return_value=[]),patch.object(A.c.windll.shell32,"ShellExecuteW",return_value=42):
                a.do_setting({"page":"dark mode"})
            self.assertEqual(a.outcome,more,words)

    def test_waiting_ends_when_nothing_moves(self):
        a = self.agent()
        still = A.Image.new("RGB",(200,200))
        with patch.object(A.H,"bounds",return_value=(0,0,200,200)),patch.object(A,"clip",lambda b:b),patch.object(A.u,"IsWindow",return_value=True),patch.object(A.ImageGrab,"grab",return_value=still):
            began = time.monotonic()
            a.steady(5,.2)
            self.assertLess(time.monotonic()-began,1)


if __name__=="__main__":
    unittest.main()
