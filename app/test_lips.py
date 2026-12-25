"""The voice on this PC, and that every AI somebody can pick ends up with ears and a voice. The model and the services are pretend ones."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import json
from pathlib import Path
import os
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import aloud
import brain as B
import desktop
import lips
import local
import notes as N
import plan
import voice as V


class Alone(unittest.TestCase):
    """A folder of its own, no keys, and no other sound."""
    def setUp(self):
        room = tempfile.TemporaryDirectory(prefix="zen lips é ")
        self.addCleanup(room.cleanup)
        p = patch.object(N,"FILE",Path(room.name)/"notes.json")
        p.start()
        self.addCleanup(p.stop)

    def on(self,**what):
        for name,value in what.items():
            p = patch.object(lips,name,value)
            p.start()
            self.addCleanup(p.stop)


class Words(Alone):
    def test_which_language_it_reads_in(self):
        for text,setting,want in (("Hello","en","en"),("Bonjour","fr","fr"),("Hello","","en"),("Hello","ur","en"),("Hello","zh","en"),("مرحبا بك","en","ar"),("こんにちは、世界","en","ja"),
                                  ("नमस्ते","","hi"),("آپ کیسے ہیں","ur",None),("今天天气","zh",None),("안녕하세요","en","ko"),("Привет","en","ru")):
            self.assertEqual(lips.tongue(text,setting),want,text)

    def test_a_long_sentence_starts_with_its_first_part(self):
        asked = []
        def ask(raw,seconds):
            asked.append(json.loads(raw))
            return b"\1\0"*9000
        self.on(helper=Mock(ask=ask))
        got = []
        long = "The engines push the plane forward, and that rush of air over the wings is what gets it off the ground."
        lips.Line().sound(long,"miles",got.append)
        self.assertEqual(" ".join(x["text"] for x in asked),long)
        self.assertEqual((len(asked),asked[0]["voice"],asked[0]["language"],sum(map(len,got))),(2,lips.VOICES["miles"],"en",36000))
        asked.clear()
        lips.Line().sound(long,"theo",lambda _:False)
        self.assertEqual(len(asked),1,"it stops when the user cuts in")
        lips.Line().sound("今天天气很好","theo",got.append)
        self.assertEqual(len(asked),1,"what it can't speak is left to Windows")

    def test_quiet_around_it_goes(self):
        sound = [0.]*20000+[.5,-.5]*3000+[0.]*20000
        cut = lips.trim(sound)
        self.assertTrue(12000<len(cut)<18000,len(cut))
        self.assertEqual(lips.trim([0.]*5000),b"")
        self.assertEqual(max(memoryview(lips.trim([9.]*500)).cast("h")),32767,"never wraps around")


class Every(Alone):
    """Each AI in the list, with nothing else set up."""
    def setUp(self):
        super().setUp()
        for p in (patch("vault.load",return_value=None),patch("vault.save"),patch("vault.delete")):
            p.start()
            self.addCleanup(p.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)
        self.on(ready=lambda:True)

    def pick(self,kind):
        service = kind(address="http://localhost:1") if kind is B.Own else kind()
        self.app.session.use(Mock(spec=plan.Plan) if kind is B.ChatGPT else "mock-placeholder-key",service)
        return service

    def test_every_choice_can_speak(self):
        for kind in B.ALL.values():
            for voice in ("daniel","sarah","miles","windows"):
                with self.subTest(kind.name,voice=voice):
                    service = self.pick(kind)
                    N.save(voice=voice)
                    got = self.app.mouth()
                    if voice=="windows":
                        self.assertIsNone(got)
                    elif voice=="miles" or not service.mouth:
                        self.assertIs(got[0],lips.HERE)
                        self.assertIn(got[2],lips.VOICES)
                    else:
                        self.assertEqual((got[0],got[2]),(service,voice))
                        self.assertIn(voice,service.voices)
                    self.assertTrue(self.app.panel.speaker())

    def test_every_choice_can_listen(self):
        with patch.object(local,"possible",return_value=True),patch.object(local,"ready",return_value=True):
            for kind in B.ALL.values():
                with self.subTest(kind.name):
                    service = self.pick(kind)
                    ears = self.app.session.ears()
                    self.assertIs(ears[0],service if service.speech else local.HERE)

    def test_without_the_download(self):
        self.on(ready=lambda:False)
        N.save(voice="theo")
        self.pick(B.Claude)
        self.assertIsNone(self.app.mouth(),"Windows speaks until it is here")
        self.pick(B.Grok)
        self.assertEqual(self.app.mouth()[2],"daniel")

    def test_getting_it(self):
        self.on(ready=lambda:False,fetch=Mock(error="",busy=False,share=0.))
        self.pick(B.Claude)
        lips.get(self.app)
        self.assertEqual(N.load()["voice"],"theo")
        N.save(voice="george")
        self.pick(B.OpenRouter)
        lips.get(self.app)
        self.assertEqual(N.load()["voice"],"george","what the user picked stays when it works")

    def test_what_is_missing_is_said_and_filled(self):
        self.app.connect()
        card = self.app.account
        for guide in (True,False):
            for kind in B.ALL.values():
                for ready in (False,True):
                    with self.subTest(kind.name,ready=ready,guide=guide),patch.object(local,"possible",return_value=True),patch.object(local,"ready",return_value=ready),\
                            patch.object(desktop.hearing,"missing",return_value=""),patch.object(desktop.hearing,"fetch") as ears,patch.object(lips,"get") as get,patch.object(card,"finish") as finish:
                        self.on(ready=lambda r=ready:r,possible=lambda:True)
                        N.save(ears="",voice="daniel")
                        service = self.pick(kind)
                        card.guide = guide
                        said = []
                        with patch.object(card,"text",side_effect=lambda text,*a,**k:said.append(text)):
                            card.after_ai()
                            whole = " ".join(said)
                            if service.speech and service.mouth and service.looks:
                                self.assertNotIn("Thinks",whole,"nothing is missing, so nothing is said")
                                continue
                            self.assertIn("Hears you",whole)
                            self.assertEqual("One download" in whole,not ready)
                            self.assertEqual("Your own browser" in whole,not service.looks)
                            card.spots["go"].act() if hasattr(card.spots["go"],"act") else card.spots["go"][-1]()
                        self.assertEqual((ears.called,get.called),(not ready,not ready))
                        self.assertEqual(finish.called,not guide)

    def test_the_menu_and_the_setup_show_it(self):
        for ready,kind in ((False,B.Claude),(True,B.Claude),(True,B.OpenRouter),(True,B.Gemini)):
            self.on(ready=lambda r=ready:r,possible=lambda:True)
            self.pick(kind)
            self.app.panel.speakers()
            names = [x.label for x in self.app.panel.items]
            self.assertEqual("Theo" in names,ready)
            self.assertEqual("Natural voices, free" in names,not ready)
            self.assertEqual("Daniel" in names,kind is not B.Claude)
            self.assertIn("Windows voice" if os.name=="nt" else "Mac voice" if sys.platform=="darwin" else "System voice",names)


class Falls(Alone):
    """The one online doesn't answer."""
    def test_the_rest_is_said_here(self):
        from test_aloud import Box
        said,plain = [],[]
        class Broken:
            service,stop = None,Mock(is_set=lambda:False)
            def sound(self,text,voice,heard):
                raise RuntimeError("no credit")
        class Here:
            def __init__(self): self.service,self.stop = lips.HERE,threading.Event()
            def sound(self,text,voice,heard):
                said.append((text,voice))
                heard(b"\1\0"*2400)
        self.on(ready=lambda:True,Line=Here)
        for p in (patch.object(aloud,"Speaker",Box),patch.object(aloud,"builtin",lambda reply,parts,kept,holding:plain.extend(parts)),patch.object(aloud,"mouth",lambda:(None,None,"river")),patch.object(aloud,"note",lambda *_:None),
                  patch.object(aloud,"wire",Broken())):
            p.start()
            self.addCleanup(p.stop)
        aloud.grow("The first sentence is finished here. The second one comes a little later.",True)
        import time
        end = time.monotonic()+6
        while aloud.speaking.is_set() and time.monotonic()<end:
            time.sleep(.01)
        self.assertEqual([x[0] for x in said],["The first sentence is finished here.","The second one comes a little later."])
        self.assertEqual({x[1] for x in said},{"theo"})
        self.assertEqual(plain,[])

    def test_ears_too(self):
        v = V.Voice(Mock())
        self.addCleanup(v.pool.shutdown)
        v.here,v.language,v.text = False,"en",""
        v.wires = [Mock(busy=threading.Lock(),transcribe=Mock(side_effect=RuntimeError("no credit"))) for _ in range(2)]
        with patch.object(local,"possible",return_value=True),patch.object(local,"ready",return_value=True),patch.object(local.ears,"hear",return_value="Open my email please."):
            self.assertEqual(v.transcribe(b"\1\0"*32000).result(5),"Open my email please.")
        with patch.object(local,"ready",return_value=False),self.assertRaisesRegex(RuntimeError,"no credit"):
            v.transcribe(b"\1\0"*32000).result(5)


if __name__=="__main__":
    unittest.main()
