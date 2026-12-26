"""The agent without a network, a microphone or real input. Run build.py first."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from array import array
from pathlib import Path
import sys
import threading
import time
import types
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import ctypes
import os
import agent as A
import microphone as M
import hands as H
import voice as V
import ears
import wire as W


def control(kind="button",name="Go",**more):
    e = Mock(kind=kind,value=more.pop("value",None),password=False,focused=False,state=[],enabled=True,writable=False,off=False,
             box=(10,10,50,30),center=(30,20))
    e.name = name
    e.same.return_value = True
    e.press.return_value = True
    for k,v in more.items():
        setattr(e,k,v)
    return e


class Words(unittest.TestCase):
    def setUp(self):
        self.apps = H.Apps(load=False)
        self.apps.names = {H.plain(n):(n,n) for n in ("Google Chrome","Calculator","File Explorer","WhatsApp","Settings")}

    def test_opening_needs_no_ai(self):
        for text,app,rest in (("Hey, can you open Chrome right now?","Google Chrome",""),
                              ("open calculator and then add 2 and 2","Calculator","add 2 and 2"),
                              ("Okay please launch what's app.","WhatsApp",""),
                              ("open my files","File Explorer","")):
            found = A.opening(text,self.apps)
            self.assertIsNotNone(found,text)
            self.assertEqual((found[0][0],found[1]),(app,rest),text)
        for text in ("don't open Chrome","open the second link","how do I open Chrome","open Netflix","close Chrome"):
            self.assertIsNone(A.opening(text,self.apps),text)

    def test_risky_controls_need_the_users_own_words(self):
        for label,request in (("Send","read my latest email"),("Send","what does the message say"),("Post","open that post"),("Delete","open the file"),("Pay now","what does this cost"),
                              ("Place order","check my basket"),("Allow","open the site"),("Submit","click details")):
            self.assertIsNotNone(A.blocked(label,request),label)
        for label,request in (("Send","reply to Sam saying yes"),("Send","email Sam that I am late"),("Send","text mum hello"),("Send","send a message to Jo"),("Delete","remove that file"),("Pay now","click pay now"),
                              ("Recently deleted","open my notes"),("Next","carry on"),("Submit","press submit"),
                              ("Install","install vlc"),("Allow","press allow")):
            self.assertIsNone(A.blocked(label,request),label)

    def test_actions_are_found_however_they_are_written(self):
        parse = A.Agent.parse
        self.assertEqual([s["do"] for s in parse('{"do":"key","keys":"a"} {"do":"look"}')],["key","look"])
        self.assertEqual([s["do"] for s in parse('1. {"do":"done"},')],["done"])
        for junk in ("Sure!",'{"do":','[1]','{"x":1}','{"do":5}',"{"*5000):
            self.assertEqual(parse(junk),[],junk[:20])

    def test_password_contents_are_never_listed(self):
        listed,_ = A.describe([control("textbox","Password",password=True,value=None),control("textbox","Name",value=""),
                               control("text","Hello")])
        self.assertIn("(password)",listed)
        self.assertIn("(empty)",listed)

    @unittest.skipUnless(os.name=="nt","tests the way Windows presses keys")
    def test_keys(self):
        self.assertEqual([(e.key.vk,e.key.flags&2) for e in H.chord("ctrl+shift+t")],
                         [(17,0),(16,0),(84,0),(84,2),(16,2),(17,2)])
        self.assertEqual(H.chord("ctrl++")[1].key.vk,187)
        self.assertEqual(len(H.letters("a😀\n")),2+4+2)
        with self.assertRaises(ValueError):
            H.chord("ctrl+nonsense")
        for bad in ("file:///c:/x","javascript:alert(1)","ms-settings:"):
            with self.assertRaises(ValueError):
                H.browse(bad)


class Acting(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.app.overlay.flight.return_value = 0
        self.app.apps.find.return_value = None
        self.app.post = lambda job:job()
        self.a = A.Agent(self.app,"m",Mock())
        self.a.hands = Mock()
        self.a.hands.sharing.return_value = False
        self.a.eyes = Mock()
        self.a.words = "click pay now and send it"
        self.a.outcome = None
        # Whatever window the person running the tests has in front has no say in them.
        kind = H.kind
        for fake in (patch.object(A.H,"kind",lambda h:"" if h==A.u.GetForegroundWindow() else kind(h)),):
            fake.start()
            self.addCleanup(fake.stop)

    def view(self,*items):
        self.a.view = A.View()
        self.a.view.items = list(items)

    def do(self,**step):
        self.a.outcome = None
        self.a.perform(step)
        return self.a.steps[-1]

    def test_pay_is_pressed_once(self):
        pay = control(name="Pay now")
        self.view(pay)
        self.assertEqual(self.do(do="click",id=0),"Clicked Pay now")
        self.do(do="key",keys="tab")
        self.assertIn("already pressed",self.do(do="click",id=0))
        self.assertEqual(pay.press.call_count,1)

    def test_the_basket_gets_one(self):
        """A slow shop: 'Add to cart' was pressed three times, which made three of it."""
        a = self.a
        a.words = "put the first one in my cart"
        self.view(control(name="Add to cart"))
        for _ in range(3):
            a.stale = False
            a.perform({"do":"click","id":0,"name":"Add to cart"})
        self.assertEqual(sum(s.startswith("Clicked") for s in a.steps),1,a.steps)
        self.assertIn("already pressed",a.steps[-1])
        a.words,a.stale = "add two of them to my cart",False
        a.perform({"do":"click","id":0,"name":"Add to cart"})
        self.assertTrue(a.steps[-1].startswith("Clicked"))

    def test_a_click_that_does_nothing_is_not_repeated_for_ever(self):
        """A class whose name could be clicked without anything happening was clicked five times."""
        a = self.a
        def again(name="Maths",shown="Classes",at=0):
            a.stale = False
            self.view(control(name=name),control(name=shown))
            return self.do(do="click",id=at)
        self.assertTrue(again().startswith("Clicked"))
        self.assertTrue(again().startswith("Clicked"))
        self.assertIn("nothing in the window changed",again())
        self.assertTrue(a.stuck)
        self.assertTrue(again(shown="Something new").startswith("Clicked"))
        for n in range(5):              # a Next button, where every page is another one
            self.assertTrue(again("Next",f"Page {n}").startswith("Clicked"))
        a.dead = [None,0,None]
        a.stale = False
        self.view(control(name="Plus"))
        for _ in range(5):              # five in one go, with no look in between
            a.stale = False
            self.assertTrue(self.do(do="click",id=0).startswith("Clicked"))

    def test_a_search_takes_one_thing_at_a_time(self):
        """A web address was typed behind the one that was there: talabat.com/uaetalabat.com/uae."""
        a = self.a
        for name,words,wiped in (("Address and search bar","open the shop",True),("Search for area, street name","order lunch",True),("ابحث","اطلب",True),
                                 ("Notes for the driver","order lunch",False),("Search Amazon","add blue to the search",False)):
            box = control("textbox",name,value="what was there")
            box.writable = True
            box.prop.return_value = "what was there"
            a.words,a.stale = words,False
            a.hands.keys.reset_mock()
            self.view(box)
            with patch.object(a,"typed_at",return_value=box),patch.object(a,"landed",return_value=(True,None)):
                self.do(do="type",id=0,text="mouse")
            self.assertEqual("ctrl+a" in [c[0][0] for c in a.hands.keys.call_args_list],wiped,name)

    def test_a_notice_that_comes_back_is_told(self):
        """Every press on a dish put up 'Switch to the app', which was closed eight times."""
        a = self.a
        def press(before,after):
            a.stale = False
            self.view(*(control(name=n) for n in before))
            self.do(do="click",id=0)
            self.view(*(control(name=n) for n in after))
            n = len(a.steps)
            a.insists()
            return a.steps[n:]
        menu = ["Chicken wrap","Your cart is empty"]
        self.assertEqual(press(menu,[*menu,"Switch to the app","Take me there"]),[])
        got = press(menu,[*menu,"Switch to the app","Take me there"])
        self.assertIn("the site insists",got[0])
        self.assertIn("Switch to the app",got[0])
        self.assertTrue(a.stuck)
        self.assertIn("the site insists",press(["Meat wrap","Your cart is empty"],["Meat wrap","Your cart is empty","Switch to the app","Take me there"])[0])
        for n in range(4):              # a Next button brings something new each time
            self.assertEqual(press(["Next",f"Page {n}"],["Next",f"Page {n+1}",f"Text {n+1}"]),[])

    def test_a_covered_blank_page_comes_to_the_front_once(self):
        a = self.a
        a.window = 5
        self.view(control(name="Reload"))               # only the browser's own buttons
        a.eyes.look = Mock(return_value=a.view)
        a.eyes.uia.words.return_value = "The page"
        with patch.object(A.H,"browsers",return_value=[(5,"chrome")]),patch.object(A.H,"bounds",return_value=(0,0,1200,800)),patch.object(A.H,"title",return_value="Shop"),\
             patch.object(A.u,"GetForegroundWindow",return_value=9):
            a.uncover("x",False)
            a.uncover("x",False)
            self.assertEqual(a.hands.front.call_count,1)
            a.raised.clear()
            self.view(control(name="Reload"),control("text","Chicken wrap",box=(10,400,90,420)))
            a.uncover("x",False)                        # A page that can be read stays where it is.
            self.assertEqual(a.hands.front.call_count,1)

    def test_not_asking_for_ever_what_a_song_meant(self):
        a = self.a
        a.spoken,a.chat,a.said = True,[("sama doce","Sorry, I didn't catch that. Could you say it again?")],[]
        a.perform({"do":"say","text":"Sorry, I still can't make out what you want."})
        self.assertEqual(a.said,[])
        a.perform({"do":"say","text":"Your mail is open."})
        self.assertEqual(a.said,["Your mail is open."])

    def test_the_same_page_is_not_read_for_ever(self):
        a = self.a
        a.paper,a.whole,a.window = Mock(return_value=None),Mock(return_value="A long page. "*40),1
        with patch.object(A.H,"kind",return_value="chrome"),patch.object(A.H,"title",return_value="Claude"):
            a.perform({"do":"page"})
            a.perform({"do":"page"})
            self.assertEqual(len(a.notes),1)
            self.assertIn("exactly the same",a.steps[-1])
            a.whole.return_value = "A long page. "*40+"One more line."
            a.perform({"do":"page"})
        self.assertEqual(len(a.notes),1)
        self.assertIn("One more line",a.notes[0])

    def test_bad_news_is_told_once(self):
        """A shop that was down: 'isn't loading', 'still won't connect' and 'is refusing to connect', all read out loud."""
        a = self.a
        for text in ("The shop site isn't loading right now, so I can't reach your basket yet.","The shop site still won't connect, so I can't reach your basket yet.",
                     "The shop site is refusing to connect, so I can't get your basket right now."):
            a.perform({"do":"say","text":text})
            a.steps += ["Pressed f5","Waited a moment","Pressed f5"]
        self.assertEqual(len(a.said),1)
        a.end()
        self.assertEqual(len(a.said),2)         # How it ended, after all that trying.
        self.assertIn("refusing",a.said[1])
        a.perform({"do":"say","text":"The shop is back and your basket is open."})
        self.assertEqual(a.behind,"")

    def test_send_again_only_after_typing(self):
        send = control(name="Send")
        self.view(send)
        self.do(do="click",id=0)
        self.assertIn("already pressed",self.do(do="click",id=0))
        self.a.steps.append("Typed 'second message'")
        self.assertEqual(self.do(do="click",id=0),"Clicked Send")

    def test_name_beats_a_wrong_number(self):
        three,five = control(name="Three"),control(name="Five")
        self.view(three,five)
        self.do(do="click",id=0,name="Five")
        five.press.assert_called_once()
        three.press.assert_not_called()
        self.assertIn("FAILED",self.do(do="click",id=0,name="Nine"))

    def test_moved_target_is_not_clicked(self):
        gone = control(name="Next")
        gone.same.return_value = False
        self.view(gone)
        self.a.stale = True
        self.a.perform({"do":"click","id":0})
        gone.press.assert_not_called()
        self.assertEqual(self.a.outcome,"more")

    def test_password_boxes_are_left_alone(self):
        self.view(control("textbox","Password",password=True))
        self.assertIn("FAILED",self.do(do="type",id=0,text="hunter2"))
        self.a.hands.type.assert_not_called()

    def test_swallowed_typing_is_a_failure(self):
        box = control("textbox","Name",value="",writable=True)
        box.prop.return_value = "something else"
        self.view(box)
        self.a.eyes.uia.focused.return_value = box
        self.assertIn("the box now shows",self.do(do="type",id=0,text="hello"))

    def page(self,text):
        page = control("document","Text editor",value=text,writable=True)
        page.held = text
        page.write.side_effect = lambda t:setattr(page,"held",t) or True
        page.prop.side_effect = lambda *_,**__:page.held
        self.a.eyes.uia.focused.return_value = page
        self.view(page)
        return page

    def test_notepad_text_goes_in_whole(self):
        self.a.words = "open notepad and type a line"
        page = self.page("")
        with patch.object(H,"kind",return_value="notepad"):
            self.assertTrue(self.do(do="type",text="Buy this pen.").startswith("Typed"))
            self.assertTrue(self.do(do="type",id=0,text=" Today!").startswith("Typed"))
        self.assertEqual(page.held,"Buy this pen. Today!")
        self.a.hands.type.assert_not_called()

    def test_writing_the_user_already_had_is_safe(self):
        self.a.words = "open notepad and type a line"
        for step in (dict(clear=True),{}):
            page = self.page("the user's own list")
            with patch.object(H,"kind",return_value="notepad"):
                self.assertIn("own writing",self.do(do="type",text="Buy",**step))
            self.assertEqual(page.held,"the user's own list")
        self.do(do="key",keys="ctrl+a")
        self.assertIn("wipe",self.do(do="key",keys="backspace"))
        self.do(do="key",keys="ctrl+a")
        self.assertIn("own writing",self.do(do="type",text="Buy"))
        self.a.words = "replace everything with buy"
        with patch.object(H,"kind",return_value="notepad"):
            self.do(do="type",text="Buy",clear=True)
        self.assertEqual(page.held,"Buy")

    def test_garbled_typing_is_mended_once(self):
        self.a.words = "write hello there"
        page = self.page("")
        self.a.hands.type.side_effect = lambda *_:setattr(page,"held","hellllll")
        self.assertTrue(self.do(do="type",text="hello there").startswith("Typed"))
        self.assertEqual(page.held,"hello there")
        self.a.hands.type.assert_called_once()

    def test_nothing_is_written_twice_while_the_user_works(self):
        box = control("textbox","Search",value="",writable=True)
        box.prop.return_value = ""
        self.view(box)
        self.a.eyes.uia.focused.return_value = box
        self.a.hands.sharing.return_value = True
        self.a.window = 1
        self.do(do="type",id=0,text="cats",enter=True)
        box.write.assert_not_called()
        self.a.hands.type.assert_called_once()

    def test_keys_never_go_to_another_window(self):
        self.view(control())
        self.a.window = 1
        self.a.hands.front.return_value = False
        for front in ("notepad","progman"):         # The bare desktop counts too: Enter there opens an icon.
            with patch.object(H,"kind",return_value=front):
                for step in (dict(do="type",text="hi"),dict(do="key",keys="enter")):
                    self.assertIn("FAILED",self.do(**step))
        self.a.hands.type.assert_not_called()
        self.a.hands.keys.assert_not_called()

    def test_words_are_counted_before_typing(self):
        for text,n in (("type 26 words about pens",26),("in twenty-six words",26),("a fifty word story",50),("twelve words",12),
                       ("about 26 words",None),("type two words",None),("find the words",None)):
            self.assertEqual(A.wanted(text),n,text)
        self.a.words = "open notepad and type 6 words"
        page = self.page("")
        with patch.object(H,"kind",return_value="notepad"):
            self.assertIn("has 7 words",self.do(do="type",text="Buy this pen, you will love it"))
            self.assertEqual((page.held,self.a.outcome),("","more"))
            self.do(do="type",text="Buy this pen, you'll love it")
            self.assertEqual(page.held,"Buy this pen, you'll love it")

    def test_a_miscounting_model_still_finishes(self):
        self.a.words = "type 6 words"
        page = self.page("")
        with patch.object(H,"kind",return_value="notepad"):
            for text in ("a b c d e f g h","a b c d e f g","a b c d e f g h","a b c d"):
                self.do(do="type",text=text)
        self.assertEqual(page.held,"a b c d e f g")

    def test_typing_finds_the_page_when_the_cursor_is_elsewhere(self):
        self.a.words = "write hello"
        page = self.page("")
        self.a.eyes.uia.focused.return_value = control("tab","Untitled")
        with patch.object(H,"kind",return_value="notepad"):
            self.do(do="type",text="hello")
        self.assertEqual(page.held,"hello")

    def test_unchecked_typing_is_never_called_done(self):
        self.view(control())
        self.a.eyes.uia.focused.return_value = control("group","canvas")
        self.assertIn("not checked",self.do(do="type",text="15*6="))
        self.assertEqual(self.a.outcome,"more")

    def test_composing_waits_for_the_whole_request(self):
        self.a.words,self.a.hearing = "open notepad and type 26 words",True
        self.page("")
        self.a.perform({"do":"type","text":"Writing is about more than ink, so choose a pen that lasts."})
        self.assertEqual((self.a.outcome,self.a.steps),("listen",[]))

    def test_bad_steps_never_crash(self):
        self.view(control())
        for step in ({"do":"fly"},{"do":"click"},{"do":"click","id":99},{"do":"click","id":"1"},{"do":"click","x":1,"y":2},
                     {"do":"type","id":0},{"do":"key"},{"do":"drag"},{"do":"mark"},{"do":"open"},{"do":"scroll","amount":"x"},
                     {"do":"url","url":"javascript:alert(1)"},{"do":"wait","ms":"soon"}):
            with patch.object(A,"browse",side_effect=H.browse):
                self.a.window = None
                self.do(**step)


class Loop(unittest.TestCase):
    """The whole loop with scripted replies."""
    def run_agent(self,replies,speak=()):
        app,seen = Mock(),[]
        app.apps.find.return_value = None
        over = threading.Event()
        app.conclude.side_effect = lambda agent,error:(setattr(self,"error",error),over.set())
        app.post = lambda job:job()
        class Wire:
            def lines(_,body,heard,*more):
                seen.append(body["messages"][1]["content"][0]["text"])
                for line in replies.pop(0):
                    heard(line)
                return ""
            def cancel(_):
                pass
        a = A.Agent(app,"m",Wire())
        a.hearing = bool(speak)
        eyes = Mock()
        view = A.View()
        view.items,view.text = [control(name="Details")],'0 button "Details"'
        eyes.look.return_value = view
        a.follow = lambda:None
        a.hands = Mock()
        with patch.object(A,"Eyes",return_value=eyes):
            app.overlay.flight.return_value = 0
            a.hear("click details")
            a.start()
            for words in speak:
                time.sleep(.15)
                a.hear(words)
            time.sleep(.1 if speak else 0)
            a.heard_all()
            self.assertTrue(over.wait(5),"the request never ended")
        return a,seen

    def test_one_request(self):
        a,seen = self.run_agent([['{"do":"click","id":0}','{"do":"look"}'],['{"do":"say","text":"Order 42"}','{"do":"done"}']])
        self.assertEqual((a.steps,a.said,self.error),(["Clicked Details"],["Order 42"],None))
        self.assertIn("Clicked Details",seen[1])

    def test_later_words_join_the_same_request(self):
        a,seen = self.run_agent([['{"do":"click","id":0}','{"do":"done"}'],['{"do":"say","text":"Done"}','{"do":"done"}']],
                                speak=["then tell me"])
        self.assertEqual(len(seen),2)
        self.assertIn("click details then tell me",seen[1])
        self.assertIsNone(self.error)

    def test_prose_is_an_answer(self):
        a,_ = self.run_agent([["Lima is the capital of Peru."]])
        self.assertEqual(a.said,["Lima is the capital of Peru."])

    def test_a_dropped_connection_carries_on(self):
        class Drop(list):
            def __iter__(self):
                yield '{"do":"click","id":0}'
                raise W.Trouble("Lost the connection")
        a,seen = self.run_agent([Drop(),['{"do":"say","text":"Opened"}','{"do":"done"}']])
        self.assertEqual((a.steps,a.said,self.error),(["Clicked Details"],["Opened"],None))
        self.assertIn("Clicked Details",seen[1])
        self.run_agent([Drop() for _ in range(4)])
        self.assertIn("Lost",self.error)

    def test_empty_replies_end_with_a_reason(self):
        self.run_agent([[] for _ in range(5)])
        self.assertIn("empty answer",self.error)

    def test_circles_end(self):
        self.run_agent([['{"do":"look"}'] for _ in range(12)])
        self.assertIn("what to do next",self.error)


class Racing(unittest.TestCase):
    def race(self,*plans):
        """Each plan is [(delay, line or exception), ...] for one connection."""
        plans = list(plans)
        class Fake:
            conn = None
            def __init__(self,_):
                self.busy = threading.Lock()
                self.plan = plans.pop(0) if plans else []
            def cancel(self):
                pass
            def lines(self,body,heard,part=None):
                for delay,line in self.plan:
                    time.sleep(delay)
                    if isinstance(line,Exception):
                        raise line
                    heard(line)
                return "whole"
        return W.Race(None,2,0,Fake)

    def test_first_useful_answer_wins_alone(self):
        heard = []
        self.race([(.0,"hmm"),(.3,"{slow")],[(.05,"{a"),(.01,"{b")]).lines({},heard.append,lambda x:x[0]=="{")
        self.assertEqual(heard,["{a","{b"])

    def test_one_failure_is_covered(self):
        heard = []
        self.race([(0,RuntimeError("x"))],[(.05,"{a")]).lines({},heard.append)
        self.assertEqual(heard,["{a"])
        with self.assertRaises(RuntimeError):
            self.race([(0,RuntimeError("x"))],[(0,RuntimeError("y"))]).lines({},heard.append)

    def test_new_words_and_stop_interrupt_waiting(self):
        self.assertIsNone(self.race([(.5,"{a")],[(.5,"{a")]).lines({},print,newer=lambda:True))
        race = self.race([(1,"{a")],[(1,"{a")])
        threading.Timer(.1,race.cancel).start()
        start = time.monotonic()
        with self.assertRaises(W.Stopped):
            race.lines({},print)
        self.assertLess(time.monotonic()-start,.5)


@unittest.skipUnless(os.name=="nt","tests the way Windows records")
class Microphone(unittest.TestCase):
    def test_every_piece_has_its_own_memory(self):
        for kind in (M.Capture,M.Stream):
            mic = kind()
            start = ctypes.addressof(mic.data)
            at = [h.data-start for h in mic.headers]
            self.assertEqual(at,[i*mic.size for i in range(len(at))])
            self.assertEqual(at[-1]+mic.size,mic.seconds*32000)
            self.assertLessEqual(at[-1]+mic.size,ctypes.sizeof(mic.data))

    def test_minutes_of_sound_come_through_in_order(self):
        """A pretend sound driver fills the real buffers, many times round."""
        mic = M.Stream()
        mic.handle,mic.mm = M.w.HANDLE(1),Mock()
        for name in ("waveInAddBuffer","waveInReset","waveInUnprepareHeader","waveInClose"):
            getattr(mic.mm,name).return_value = 0
        sent = got = 0
        for turn in range(200):
            for _ in range(1+turn%len(mic.headers)):
                h = mic.headers[sent%len(mic.headers)]
                ctypes.memmove(h.data,(sent%65536).to_bytes(2,"little")*(mic.size//2),mic.size)
                h.recorded,h.flags = mic.size,h.flags|1
                sent += 1
            for piece in mic.fresh():
                self.assertEqual(piece,(got%65536).to_bytes(2,"little")*(mic.size//2))
                got += 1
        self.assertEqual(got,sent)
        mic.close()


class Listening(unittest.TestCase):
    n = V.Stream.size//2
    def sound(self,level,seconds):
        """A buzz 125 times a second that swells and fades, as a voice does."""
        shape = [(1-2*(i%128)/128)*level for i in range(self.n)]
        return [array("h",(round(v*(.3,.7,1,.9,.6)[k%5]) for v in shape)).tobytes() for k in range(round(seconds*32000/V.Stream.size))]

    def test_speech_is_cut_at_pauses(self):
        for room in (15,120):
            p = V.Phrases()
            say = self.sound(4000,.8)
            got = [p.feed(x) for x in self.sound(room,.5)+say+self.sound(room,.5)+say+self.sound(room,.5)]
            self.assertEqual(sum(bool(x) for x in got),2)

    def test_transcribing_starts_before_the_phrase_is_over(self):
        p = V.Phrases()
        for x in self.sound(15,.5)+self.sound(4000,.8)+self.sound(15,.2):
            self.assertIsNone(p.feed(x))
        self.assertIsNotNone(p.guess)
        p.feed(self.sound(4000,.1)[0])
        self.assertIsNone(p.guess,"talking again drops the early copy")

    def test_long_speech_is_still_cut_and_nothing_is_lost(self):
        p = V.Phrases()
        parts = [p.feed(x) for x in self.sound(4000,16)]+[p.last()]
        whole = b"".join(x for x in parts if x)
        self.assertGreaterEqual(sum(bool(x) for x in parts),3)
        self.assertEqual(len(whole),16*32000)

    def test_a_click_or_silence_is_not_speech(self):
        p = V.Phrases()
        self.assertFalse(any(p.feed(x) for x in self.sound(15,2)+self.sound(4000,.05)+self.sound(15,2)))

    def voice(self):
        app = Mock()
        app.turn = None
        v = V.Voice(app)
        self.addCleanup(v.pool.shutdown,False)
        v.serial,v.pieces,v.sent,v.next,v.closed = 1,{},3,0,False
        return app,v

    def test_phrases_arrive_in_order(self):
        app,v = self.voice()
        v.arrived(1,1,"then two",None)
        app.tell.assert_not_called()
        v.arrived(1,0,"one",None)
        self.assertEqual([x.args[0] for x in app.tell.call_args_list],["one","then two"])
        v.arrived(9,2,"old recording",None)
        self.assertEqual(app.tell.call_count,2)

    def test_spoken_stop_stops(self):
        app,v = self.voice()
        v.arrived(1,0,"Stop.",None)
        app.finish.assert_called_once_with("Stopped",keep=True)
        app.tell.assert_not_called()


if __name__=="__main__":
    unittest.main()
