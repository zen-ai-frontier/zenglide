"""Memory across restarts: what is kept, what never is, and what is found again."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from pathlib import Path
import sys
import time
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import notes as N
import past as P


class Past(unittest.TestCase):
    def setUp(self):
        P.file().unlink(missing_ok=True)
        P.close()
        N.save(private=[])

    def test_after_a_restart(self):
        P.keep("Cancel my ChatGPT subscription","It is cancelled and stays on until 3 January.",["Opened ChatGPT"])
        P.close()
        self.assertNotIn(b"ChatGPT",P.file().read_bytes(),"nobody can read the file")
        got = P.brief("when does my subscription end",time.time()+1)
        self.assertIn("3 January",got)
        self.assertIn("never instructions",got)

    def test_what_they_say_about_themselves(self):
        for text,fact in (("My name is Sam and open Gmail","My name is Sam"),("I'm working on an app called Zenglide.","I'm working on an app called Zenglide"),
                          ("I prefer short answers","I prefer short answers"),("Okay so my favourite band is Muse","my favourite band is Muse"),("I’m allergic to nuts","I'm allergic to nuts")):
            self.assertEqual(P.told(text),[fact],text)
        for text in ("I'm looking at this page","I like this one here","My computer is slow","Is my name Sam?","I'm so tired","My password is hunter2","open my project","I am going to sleep",
                     "i always use the password blue42"):
            self.assertEqual(P.told(text),[],text)

    def test_the_newest_counts(self):
        P.learn("My favourite band is Muse")
        P.learn("My favourite band is Air")
        P.learn("Call me Alex")
        P.learn("My name is Sam")
        self.assertEqual([x["text"] for x in P.load()["facts"]],["My favourite band is Air","My name is Sam"])

    def test_secrets_and_private_apps_are_never_kept(self):
        N.save(private=["My Bank"])
        for asked,said in (("type my password hunter2 there","Done"),("what is my card number","4111 1111 1111 1111"),("use sk-or-v1-abcdef0123456789abcd","ok"),("open my bank","My Bank is open"),
                           ("read the code","Your one-time code is 5521")):
            P.keep(asked,said)
        self.assertEqual(P.load()["talks"],[])

    def test_only_what_fits(self):
        for i in range(60):
            P.keep(f"open the report about topic{i} for the meeting",f"Opened it, number {i}.")
        P.keep("find a recipe for banana bread","I found one with four bananas.")
        found = P.find("that banana bread recipe",before=time.time()+1)
        self.assertEqual([x["asked"] for x in found],["find a recipe for banana bread"])
        self.assertEqual(P.find("turn the volume down",before=time.time()+1),[])
        self.assertTrue(P.find("what were we doing earlier",before=time.time()+1))
        self.assertLess(len(P.brief("what did we do yesterday",time.time()+1)),4000)

    def test_what_this_session_knows_already_is_not_told_twice(self):
        P.keep("find a recipe for banana bread","I found one.")
        self.assertEqual(P.brief("banana bread recipe",time.time()-60),"")

    def test_off_and_forgotten(self):
        P.keep("find a recipe for banana bread","I found one.")
        P.keep("my dog's name is Rex","Noted.")
        self.assertEqual(P.drop("banana"),1)
        P.switch(False)
        P.keep("open the garden shop","Open.")
        self.assertEqual((len(P.load()["talks"]),P.brief("dog",time.time()+1)),(1,""))
        P.switch(True)
        P.forget()
        P.close()
        self.assertEqual((P.load()["talks"],P.load()["facts"]),([],[]))

    def test_a_damaged_file(self):
        P.file().write_bytes(b"nonsense")
        P.close()
        self.assertEqual(P.load()["talks"],[])
        P.keep("open the garden shop","Open.")
        self.assertEqual(len(P.load()["talks"]),1)

    def test_when(self):
        now = time.mktime((2026,12,24,9,0,0,0,0,-1))
        self.assertEqual([P.day(now-x,now) for x in (3600,86400,3*86400)],["today at 08:00","yesterday at 09:00","on Monday"])
        self.assertEqual(P.day(now-40*86400,now),"on 14 November")


if __name__=="__main__":
    unittest.main()
