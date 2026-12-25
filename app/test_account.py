"""Signing in, against a pretend OpenRouter. Nothing leaves this PC and no real key is touched."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import http.client
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
import urllib.parse
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import connection as C
import desktop


def visit(port,path):
    conn = http.client.HTTPConnection("127.0.0.1",port,timeout=5)
    conn.request("GET",path)
    reply = conn.getresponse()
    out = reply.status,reply.read().decode()
    conn.close()
    return out


class Browser(unittest.TestCase):
    def begin(self):
        s = C.SignIn()
        self.addCleanup(s.server.server_close)
        parts = urllib.parse.urlsplit(s.address)
        query = {k:v[0] for k,v in urllib.parse.parse_qs(parts.query).items()}
        return s,parts,query,urllib.parse.urlsplit(query["callback_url"])

    def test_the_whole_trip(self):
        s,parts,query,back = self.begin()
        self.assertEqual((parts.scheme,parts.hostname,parts.path),("https","openrouter.ai","/auth"))
        self.assertEqual((back.hostname,back.path,query["code_challenge_method"]),("localhost","/callback","S256"))
        self.assertNotIn(s.verifier,s.address)
        got = []
        with patch.object(C,"ask",return_value=(200,{"key":"mock-placeholder"})) as ask:
            worker = threading.Thread(target=lambda:got.append(s.wait()))
            worker.start()
            # Strangers first: a wrong path, a made-up state and no code at all.
            self.assertEqual(visit(back.port,"/")[0],404)
            self.assertEqual(visit(back.port,"/callback?code=evil&state=guess")[0],400)
            self.assertEqual(visit(back.port,"/callback?state="+query["state"])[0],400)
            self.assertFalse(got)
            status,page = visit(back.port,"/callback?code=good&state="+query["state"])
            worker.join(5)
        self.assertEqual((status,got),(200,["mock-placeholder"]))
        self.assertIn("signed in",page)
        body = ask.call_args.kwargs["body"]
        self.assertEqual((body["code"],body["code_verifier"]),("good",s.verifier))
        self.assertNotIn("placeholder",page)

    def test_the_challenge_follows_the_standard(self):
        import base64,hashlib
        s,_,query,_ = self.begin()
        self.assertEqual(base64.urlsafe_b64decode(query["code_challenge"]+"="),hashlib.sha256(s.verifier.encode()).digest())
        self.assertTrue(43<=len(s.verifier)<=128)

    def test_going_back_ends_it(self):
        s,*_ = self.begin()
        s.cancel()
        with patch.object(C,"ask") as ask:
            self.assertIsNone(s.wait())
            ask.assert_not_called()

    def test_a_refused_code_is_said_plainly(self):
        s,_,query,back = self.begin()
        s.code = "old"
        with patch.object(C,"ask",return_value=(403,{})),self.assertRaisesRegex(C.Refused,"Try again"):
            s.server.handle_request = Mock()
            s.wait()


class Keys(unittest.TestCase):
    def test_every_answer_has_plain_words(self):
        for bad in ("","short","has space in it ok","ключключключключ"):
            with patch.object(C,"ask") as ask,self.assertRaisesRegex(C.Refused,"doesn't look like"):
                C.about(bad)
            ask.assert_not_called()
        for status,words in ((401,"didn't work"),(500,"busy"),(429,"busy")):
            with patch.object(C,"ask",return_value=(status,{})),self.assertRaisesRegex(C.Refused,words):
                C.about("mock-placeholder")
        with patch.object(C,"ask",return_value=(200,{"data":{"usage_daily":1}})):
            self.assertEqual(C.about("mock-placeholder"),{"usage_daily":1})
        with patch("http.client.HTTPSConnection") as conn,self.assertRaisesRegex(C.Refused,"internet"):
            conn.return_value.request.side_effect = OSError
            C.about("mock-placeholder")


class Screens(unittest.TestCase):
    def setUp(self):
        desktop.system.aware()
        self.root = tk.Tk()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)
        self.errors = []
        self.root.report_callback_exception = lambda *a:self.errors.append(a)
        room = tempfile.TemporaryDirectory(prefix="zen setup é ")
        self.addCleanup(room.cleanup)
        import notes
        for p in (patch.object(notes,"FILE",Path(room.name)/"in"/"notes.json"),patch("vault.load",return_value=None),
                  patch("shortcut.startup",return_value=Path(room.name)/"a.lnk"),patch("shortcut.place",return_value=Path(room.name)/"b.lnk")):
            p.start()
            self.addCleanup(p.stop)
        notes.save(seen="1")
        self.notes = notes
        for name in ("vault.save","vault.delete","connection.browse"):
            p = patch(name)
            setattr(self,name.split(".")[1],p.start())
            self.addCleanup(p.stop)
        self.app.enable_ai = Mock()

    def tearDown(self):
        self.assertEqual(self.errors,[])

    def pump(self,seconds,until=lambda:False):
        end = time.monotonic()+seconds
        while time.monotonic()<end and not until():
            self.root.update()
            time.sleep(.005)

    def click(self,name):
        self.pump(.15)
        card = self.app.account
        a,b,r,d = card.spots[name][0]
        for kind in ("<ButtonPress-1>","<ButtonRelease-1>"):
            card.canvas.event_generate(kind,x=(a+r)//2,y=(b+d)//2)
        self.root.update()

    def test_pasting_a_key(self):
        self.app.connect()
        self.pump(.2)
        self.click("key")
        entry = self.app.account.entry
        entry.insert(0," sk-or-mock-placeholder\n")
        with patch.object(C,"about",side_effect=C.Refused("That key didn't work.")):
            self.click("go")
            self.pump(2,lambda:"go" in self.app.account.spots)
        self.assertFalse(self.app.session.ready)
        self.app.account.entry.insert(0,"sk-or-mock-placeholder")
        with patch.object(C,"about",return_value={"is_free_tier":False}):
            self.click("go")
            self.pump(2,lambda:self.app.session.ready and not self.app.account.alive)
        self.assertTrue(self.app.session.ready)
        self.save.assert_called_once_with("sk-or-mock-placeholder")
        self.assertEqual(self.app.panel.items,self.app.panel.tries)

    def test_browser_then_no_credit_then_sign_out(self):
        self.app.connect()
        with patch.object(C.SignIn,"wait",return_value="mock-placeholder"),patch.object(C,"about",return_value={"is_free_tier":True}):
            self.click("in")
            self.pump(2,lambda:"add" in self.app.account.spots)
        self.assertIn("openrouter.ai/auth?",self.browse.call_args_list[0].args[0])
        self.click("add")
        self.assertEqual(self.browse.call_args.args[0],"https://openrouter.ai/credits")
        self.click("go")
        self.pump(.2)
        with patch.object(C,"about",return_value={"usage_daily":.5}):
            self.app.connect()
            self.pump(.3)
        self.click("out")
        self.assertFalse(self.app.session.ready)
        self.delete.assert_called_once()
        self.assertIn("in",self.app.account.spots)

    def test_closing_in_the_middle(self):
        self.app.connect()
        self.click("in")
        trying = self.app.account.trying
        self.app.connect()                  # A second press shows the same card.
        self.click("close")
        self.pump(.7)
        self.assertTrue(trying.stopped.is_set())
        self.assertFalse(self.app.session.ready)
        self.app.connect()
        self.pump(.1)
        self.assertTrue(self.app.account.alive)

    def test_the_whole_setup(self):
        """From the first hello to the three things to try, only with clicks."""
        self.notes.FILE.unlink()
        self.app.connect()
        card = self.app.account
        self.assertTrue(card.guide)
        self.click("start")
        self.click("key")
        card.entry.insert(0,"AIza-mock-placeholder")
        with patch("brain.check",side_effect=lambda service,key:service) as check:
            self.click("go")
            self.pump(2,lambda:"try" in card.spots)
        self.assertEqual(check.call_args.args[0].id,"google")
        self.save.assert_called_once_with("AIza-mock-placeholder","Zenglide/google")
        self.click("language")
        self.click("sayfr")
        self.click("next")
        self.click("next")                  # Asking when it matters is already picked for somebody new.
        self.app.summon = Mock()
        card.keys()
        self.app.called("talk")
        self.assertFalse(self.app.panel.listening,"on this page the shortcut is only tried out")
        self.app.summon.use.return_value = False
        self.assertIn("Another app",self.app.rekey("ctrl+alt+k"))
        self.app.summon.use.return_value = True
        self.assertIsNone(self.app.rekey("ctrl+alt+k"))
        self.assertIn("nearly every app",self.app.rekey("ctrl+c"))
        self.assertIsNotNone(self.app.rekey(None))
        self.click("next")
        self.click("done")
        self.pump(.2)
        got = self.notes.load()
        self.assertEqual((got["ai"],got["language"],got["ask"],got["shortcut"],got["seen"]),("google","fr","matters","ctrl+alt+k","1"))
        self.assertNotIn("placeholder",self.notes.FILE.read_text(),"a key is never in the settings file")
        self.assertFalse(card.alive)
        self.assertEqual(self.app.panel.items,self.app.panel.tries)
        self.app.summon = None

    def test_a_key_is_never_shown_to_the_wrong_company(self):
        self.app.connect()
        card = self.app.account
        card.paste()
        card.entry.insert(0,"sk-"+"a"*32)
        with patch("brain.ask") as ask:
            card.enter()
            self.pump(.3)
            ask.assert_not_called()
        self.assertTrue({"isdeepseek","isopenai"}<=set(card.spots))

    def test_the_old_ai_stays_until_the_new_one_works(self):
        self.app.session.use("old-placeholder")
        self.app.connect()
        card = self.app.account
        card.paste()
        card.entry.insert(0,"sk-ant-mock-placeholder")
        with patch("brain.check",side_effect=C.Refused("That key didn't work.")):
            card.enter()
            self.pump(2,lambda:"go" in card.spots)
        self.assertEqual((self.app.session.service.id,self.app.session._secret),("openrouter","old-placeholder"))
        self.save.assert_not_called()

    def test_history(self):
        h = self.app.history
        h.show()
        h.write("You · close the tabs\n      Closed 3 of 9 tabs\nZenglide · Done")
        text = h.log.get("1.0","end")
        self.assertEqual(text.split("\n")[:3],["close the tabs","Closed 3 of 9 tabs","Done"])
        h.card.close()
        h.write("You · x\nZenglide · y")
        h.show()
        self.assertIn("Closed 3",h.log.get("1.0","end"))
        h.clear()
        self.assertIn("Nothing yet",h.log.get("1.0","end"))


if __name__=="__main__":
    unittest.main()
