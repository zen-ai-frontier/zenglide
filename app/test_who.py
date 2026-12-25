"""Whose voice counts, and nothing the user says getting lost."""
import pretend  # noqa: F401  before anything that looks for the user's folder
from concurrent.futures import Future
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import desktop as D
import notes as N
import voice as V
import who as W


class Known(unittest.TestCase):
    def tearDown(self):
        W.forget()

    def test_kept_locked_and_forgotten(self):
        self.assertFalse(W.on())
        a = [1.]+[0.]*127
        W.keep([a,a,a])
        raw = W.file().read_bytes()
        self.assertNotIn(b"[",raw[:3])
        W.held = None
        self.assertAlmostEqual(W.known()[0],1,3)
        N.save(mine=True)
        with patch.object(W,"ready",return_value=True),patch.object(W,"mark",side_effect=[a,[0.,1.]+[0.]*126]):
            self.assertTrue(W.on())
            self.assertGreater(W.score(bytes(32000)),.99)
            self.assertLess(W.score(bytes(32000)),.01)
            self.assertIsNone(W.score(bytes(900)),"too short to say")
        W.forget()
        self.assertFalse(W.file().exists() or W.on())

    def test_off_without_the_model_or_the_voice(self):
        N.save(mine=True)
        self.assertFalse(W.on())
        N.save(mine="yes")
        self.assertFalse(N.load()["mine"])

    def test_a_broken_helper_lets_the_user_through(self):
        W.keep([[1.]*128])
        with patch.object(W.helper,"hear",side_effect=W.local.Trouble("gone")):
            self.assertIsNone(W.score(bytes(32000)))


class Heard(unittest.TestCase):
    over = "Sunlight scatters off the molecules in the air, and blue gets scattered far more than red."

    def send(self,text,like=None,held=None,over="",seconds=2):
        app = Mock()
        app.post.side_effect = lambda f:f()
        v = V.Voice(app)
        self.addCleanup(v.pool.shutdown)
        v.sent = v.deciding = 0
        got = []
        v.arrived = lambda serial,n,text,error:got.append(text)
        job = Future()
        job.set_result(text)
        with patch.object(V.who,"score",return_value=like),patch.object(V.aloud,"interrupt",return_value=None),patch.object(V.aloud,"resume"):
            v.submit(0,job,over,held,bytes(int(32000*seconds)) if like is not None else b"")
        return got[0],app

    def test_strangers_are_left_alone(self):
        self.assertEqual(self.send("buy one get one free today",like=.05)[0],"")
        self.assertEqual(self.send("open my email please",like=.6)[0],"open my email please")
        self.assertEqual(self.send("stop",like=.05)[0],"stop","anybody may stop it")
        self.assertEqual(self.send("yes please",like=.1,seconds=.7)[0],"yes please","too short to judge")
        self.assertEqual(self.send("the match starts at nine tonight",like=.05,over=self.over)[0],"")

    def test_short_questions_over_it_count(self):
        for text in ("Why?","And how far?","What about Mars?"):
            self.assertEqual(self.send(text,over=self.over)[0],text)
            self.assertEqual(self.send(text,like=.5,over=self.over)[0],text)
            self.assertEqual(self.send(text,like=.15,over=self.over,seconds=1.2)[0],text,"too short to tell a voice by")
        self.assertEqual(self.send("Open Gmail instead",like=.5,over=self.over)[0],"Open Gmail instead")
        self.assertEqual(self.send("Open Gmail",over=self.over)[0],"","a misheard echo must never become an order")
        for text in ("more than red","mm-hmm","molecules in there","sunlight"):
            self.assertEqual(self.send(text,over=self.over)[0],"",text)


class Answered(unittest.TestCase):
    def app(self):
        app = Mock(wasted=0,idle=0.,past=[],chat=[],hinted=False)
        app.speaks.return_value = True
        app.voice.talking = False
        app.interrupting.return_value = False
        return app

    def agent(self,**k):
        return Mock(**{**dict(spoken=True,aloud=True,steps=["Opened Gmail"],said=[],words="open gmail",unread="",cut="",pointed=False),**k})

    def test_said_as_the_last_answer_ended(self):
        app = self.app()
        agent = app.turn = self.agent(said=["It's open."],unread="and why is that")
        with patch.object(D,"POOL"):
            D.Desktop.conclude(app,agent,None)
        app.tell.assert_called_once_with("and why is that",False,spoken=True)

    def test_done_is_said_out_loud(self):
        for spoken in (True,False):
            app = self.app()
            agent = app.turn = self.agent(spoken=spoken)
            with patch.object(D,"POOL"),patch.object(D.aloud,"say") as say:
                D.Desktop.conclude(app,agent,None)
            self.assertEqual(say.called,spoken)

    def test_done_is_not_said_over_them(self):
        app = self.app()
        app.interrupting.return_value = True
        agent = app.turn = self.agent()
        with patch.object(D,"POOL"),patch.object(D.aloud,"say") as say:
            D.Desktop.conclude(app,agent,None)
        say.assert_not_called()

    def test_it_does_not_go_deaf(self):
        app = self.app()
        app.wasted,app.idle = 9,D.time.monotonic()-61
        self.assertFalse(D.Desktop.overheard(app,"what about now"))
        app.wasted,app.idle = 9,D.time.monotonic()
        self.assertTrue(D.Desktop.overheard(app,"so I told her"))


if __name__=="__main__":
    unittest.main()
