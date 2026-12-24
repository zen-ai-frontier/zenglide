"""Conversation: the quick first word, not saying things twice, and being cut off."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import desktop as D
import manners as M
import voice as V


class Words(unittest.TestCase):
    def test_a_first_word_that_fits(self):
        for text,kind in (("Open Gmail for me","do"),("What's the weather tomorrow","search"),("What does this error mean","see"),("Why is the sky blue?","think"),("My name is Sam and I'm working on a rocket game","told"),("I want you to open Gmail","do"),("I'd like a new tab","do")):
            self.assertIn(M.nod(text),M.ENGLISH[kind],text)
        for text in ("Thanks!","Hello","thank you so much","good night","okay","Stop"):
            self.assertEqual(M.nod(text),"",text)
        self.assertNotEqual(M.nod("open my mail",turn=0),M.nod("open my mail",turn=1))
        self.assertEqual(M.nod("abre mi correo","es"),"Vale.")
        for language in M.OTHER:
            self.assertTrue(M.stock(language))

    def test_not_while_they_are_in_the_middle(self):
        for text in ("Open Gmail and","Write to","So um","open Notepad,","tell him that"):
            self.assertFalse(M.finished(text),text)
        for text in ("Open Gmail.","What time is it","turn it off"):
            self.assertTrue(M.finished(text),text)

    def test_twice(self):
        said = ["I opened your settings, cancelled the plan and deleted it now.","Three tabs are closed."]
        self.assertEqual(M.fresh("I have deleted it now.",["I have now deleted it."]),"")
        self.assertEqual(M.fresh("Three tabs are closed. Gmail is open.",said),"Gmail is open.")
        for news in ("Four tabs are closed.","Three tabs are not closed.","The email to Ana is sent.","Done."):
            self.assertEqual(M.fresh(news,[*said,"The email to Sam is sent."]),news)

    def test_little_sounds_do_not_stop_it(self):
        over = "I closed the six tabs about cooking and the rest are still open."
        for text in ("mm-hmm","Yeah.","okay","Right, right.","uh huh","","cool","go on"):
            self.assertEqual(M.meant(text,over,True),"",text)
        for text in ("wait","no not those","what about Tuesday","Why?","actually open Spotify"):
            self.assertEqual(M.meant(text,over,True),text)
        self.assertEqual(M.meant("tabs about cooking no bring them back",over,True),"no bring them back")
        self.assertEqual(M.meant("I closed the six taps about cooking wait what about Tuesday",over,False),"wait what about Tuesday")
        self.assertEqual(M.unechoed("prize. Say that again?","nothing but pride."),"Say that again?")
        self.assertEqual(M.unechoed("Stop. Open it","the rest are still open"),"Stop. Open it")
        self.assertEqual(M.meant("found it guitar an","Found it, chitauri is idle on the second screen",False),"","a garbled echo")
        self.assertEqual(M.meant("tabs about cooking",over,False),"","only its own voice")
        self.assertEqual(M.meant("tabs about cooking",over,True),"tabs about cooking","they said the same words themselves")

    def test_going_on(self):
        for text in ("go on","Carry on.","okay continue","sorry, go ahead","you were saying"):
            self.assertTrue(M.GO_ON.fullmatch(text),text)
        self.assertFalse(M.GO_ON.fullmatch("continue the essay"))


class Hearing(unittest.TestCase):
    def test_a_voice_over_its_own(self):
        n = V.Notice()
        self.assertFalse(any(n.hear(-32,True,-14-i%5) for i in range(60)),"its own voice, off a loudspeaker")
        self.assertEqual([n.hear(-16,True,-15) for _ in range(5)].index(True),3,"somebody close by, within a fifth of a second")
        n.wrong()
        self.assertGreater(n.extra,0)

    def test_with_headphones(self):
        n = V.Notice()
        self.assertFalse(any(n.hear(-62,False,-14) for _ in range(40)))
        self.assertTrue(any(n.hear(-40,True,-14) for _ in range(5)),"even a quiet voice counts")

    def test_a_knock_is_not_a_voice(self):
        n = V.Notice()
        for _ in range(40):
            n.hear(-50,False,-14)
        self.assertFalse(any(n.hear(-10 if i==1 else -50,i==1,-14) for i in range(12)))


class Memory(unittest.TestCase):
    def test_only_what_was_heard(self):
        reply = "It is in the drawer. The second thing is the key. Then the lamp."
        cut = D.heard_only(reply,"second thing is the key. Then the lamp.")
        self.assertTrue(cut.startswith("It is in the drawer. The") and cut.endswith(D.CUT) and "lamp" not in cut)
        self.assertEqual(D.heard_only(reply,""),reply)

    def test_the_ai_is_told_what_it_said(self):
        a = A.Agent(Mock(),"m",Mock())
        a.said = ["Your plan is cancelled."]
        a.do_say({"text":"Your plan is cancelled now."})
        self.assertEqual(len(a.said),1)
        self.assertTrue(a.echoed)
        a.do_say({"text":"The refund is on its way."})
        self.assertEqual(a.said[-1],"The refund is on its way.")
        self.assertEqual(a.app.post.call_count,1)


if __name__=="__main__":
    unittest.main()
