"""Voice, typing and stopping in the real window, with a pretend microphone and service."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import sys
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import desktop
from desktop import Desktop


class Dialogs(unittest.TestCase):
    def setUp(self):
        desktop.system.aware()
        self.root = tk.Tk()
        self.app = Desktop(self.root)
        self.addCleanup(self.app.close)
        self.errors = []
        self.root.tk.createcommand("bgerror",self.errors.append)

    def pump(self,seconds):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.root.update()
            time.sleep(.01)

    def test_a_request_starts_the_agent_and_more_text_joins_it(self):
        import bar
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        # Signed out: the sign-in opens and the words wait in the bar.
        app.session.ready = False
        with patch("desktop.Agent") as made,patch.object(app,"connect") as connect:
            app.panel.line.set("what is the order number")
            bar.submit(app.panel)
            made.assert_not_called()
            connect.assert_called_once()
        self.assertEqual(app.panel.line.get(),"what is the order number")
        app.session.ready = True
        with patch.object(desktop.Agent,"start"),patch("desktop.Race"):
            app.panel.line.set("open the report")
            bar.submit(app.panel)
            agent = app.turn
            self.assertTrue(app.active)
            app.panel.line.set("and read it")
            bar.submit(app.panel)
            self.assertIs(app.turn,agent)
            self.assertEqual(agent.words,"open the report and read it")
            app.finish("Stopped")
        self.assertTrue(agent.halt.is_set())
        self.assertFalse(app.active)

    def test_be_quiet_and_a_stray_yes_start_nothing(self):
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        with patch.object(desktop.Agent,"start") as made,patch("desktop.Race"),patch.object(desktop.aloud,"hush") as hush:
            for text in ("You can stop speaking.","Please stop speaking.","What same result? You can stop speaking, okay?"):
                app.tell(text,spoken=True)
            self.assertEqual(hush.call_count,3)
            app.tell("是的。",spoken=True)
            app.tell("Yes.",spoken=True)
            made.assert_not_called()
            app.chat,app.idle = [("daily?","Should I run the daily one?")],time.monotonic()
            app.tell("Yes.",spoken=True)
            made.assert_called_once()
            app.turn = None

    def test_a_drawing_error_does_not_kill_stop(self):
        app,ran = self.app,[]
        self.root.report_callback_exception = lambda *a:ran.append("reported")
        app.post(lambda:1/0)
        app.post(lambda:ran.append("next"))
        self.pump(.2)
        self.assertEqual(ran,["reported","next"])

    def talk(self,text):
        """Click the circle once, with generated audio and a fake transcript."""
        from array import array
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        app.warm = Mock()
        n = desktop.Voice.__init__.__globals__["Stream"].size//2
        # A buzz 125 times a second that swells and fades, as a voice does.
        loud = [array("h",(round((1-2*(i%128)/128)*3000*(.6+.1*(k%5))) for i in range(n))).tobytes() for k in range(16)]
        quiet = array("h",[20,-20]*(n//2)).tobytes()
        import microphone
        with patch("voice.Stream") as mic,patch("voice.Wire") as wire,patch.object(app,"tell") as tell:
            mic.return_value.fresh.side_effect = [[quiet]*10+loud+[quiet]*10]+[[quiet]]*4000
            wire.return_value.transcribe.return_value = text
            app.panel.voice()
            self.assertTrue(app.panel.listening)
            self.pump(1.2)
            self.assertTrue(app.panel.listening,"it stays on until the user turns it off")
            self.assertIsNotNone(app.voice.recorder)
            app.panel.voice()
            self.pump(.4)
        self.assertFalse(app.panel.listening)
        self.assertIsNone(app.voice.recorder)
        return tell

    def test_one_click_voice(self):
        self.talk("Point to the Details button.").assert_called_once_with("Point to the Details button.",listening=True,spoken=True)

    def test_spoken_stop_runs_nothing(self):
        self.talk("Stop.").assert_not_called()

    def test_the_mic_outlives_a_task_and_a_second_press_ends_it(self):
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        with patch("voice.Stream") as capture,patch("voice.Wire"),patch.object(app,"warm"), \
             patch.object(desktop.Agent,"start"),patch("desktop.Race"):
            capture.return_value.fresh.return_value = []
            app.panel.voice()
            self.assertEqual(app.panel.mode(),"listening")
            self.assertFalse(app.active,"listening alone is not a task")
            app.tell("open notepad",listening=True)
            self.assertTrue(app.active)
            self.assertEqual(app.panel.mode(),"working")
            app.panel.stop_now()
            self.pump(.2)
            self.assertFalse(app.active)
            self.assertTrue(app.panel.listening,"Stop ends the task, not the microphone")
            capture.return_value.close.assert_not_called()
            # A task that ends by itself leaves it on as well.
            app.tell("open paint",listening=True)
            app.turn.unread = ""
            app.conclude(app.turn,None)
            self.pump(.1)
            self.assertIsNotNone(app.voice.recorder)
            # Typing works while it is on.
            app.panel.edit("hello",5)
            self.pump(.1)
            self.assertTrue(app.panel.adding)
            app.panel.escape()
            self.assertEqual(app.panel.line.get(),"hello","Esc meant for the task that just ended does nothing else")
            self.pump(.7)
            app.panel.escape()
            self.assertEqual(app.panel.line.get(),"")
            app.panel.escape()
            self.pump(.3)
            self.assertIsNone(app.voice.recorder)
            capture.return_value.close.assert_called_once()
        self.assertFalse(app.panel.listening)
        self.assertEqual(app.panel.mode(),"idle")

    def test_saying_stop_listening_turns_it_off(self):
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        with patch("voice.Stream") as capture,patch("voice.Wire"),patch.object(app,"warm"),patch.object(desktop.Agent,"start") as made:
            capture.return_value.fresh.return_value = []
            app.panel.voice()
            app.tell("Stop listening.",listening=True)
            self.pump(.3)
            made.assert_not_called()
        self.assertIsNone(app.voice.recorder)

    @unittest.skipIf(sys.platform=="darwin","the pretend home folder has no Keychain")
    def test_saved_key_round_trip(self):
        import vault
        name = "Zenglide/self-test"
        self.addCleanup(vault.delete,name)
        vault.save("mock-placeholder",name)
        self.assertEqual(vault.load(name),"mock-placeholder")
        vault.delete(name)
        self.assertIsNone(vault.load(name))

    def test_hiding_never_leaves_the_mic_on(self):
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        for hide in (app.panel.hide,lambda:app.called("toggle"),lambda:app.tell("hide"),lambda:app.panel.press("close")):
            with patch("voice.Stream") as capture,patch("voice.Wire"),patch.object(app,"warm"):
                capture.return_value.fresh.return_value = []
                app.panel.voice()
                self.assertIsNotNone(app.voice.recorder)
                hide()
                self.pump(.3)
                self.assertIsNone(app.voice.recorder)
                self.assertTrue(app.panel.tucked)
                app.called("toggle")
                self.assertFalse(app.panel.tucked)

    def test_talk_in_the_room_stops_starting_requests(self):
        app = self.app
        app.session = Mock(ready=True,mouth=lambda:None)
        with patch.object(desktop.Agent,"start") as start,patch("desktop.Race"):
            for i in range(3):
                app.tell("and then the detective said",spoken=True)
                app.turn.unread = ""
                app.conclude(app.turn,None)
            self.assertEqual(start.call_count,3)
            app.tell("he was never there",spoken=True)
            self.assertIsNone(app.turn)
            app.tell("Zenglide, open paint",spoken=True)
            self.assertEqual(start.call_count,4)
            app.finish("Stopped")
            app.tell("open paint",spoken=True)
            self.assertEqual(start.call_count,5)
            app.finish("Stopped")

    def test_a_new_sign_in_is_used_at_once(self):
        """Signing in again must not leave old connections asking with the old key."""
        app = self.app
        app.session.use("first-placeholder")
        with patch("desktop.Race") as race:
            app.warm()
            give = race.call_args.args[0]
        app.session.forget()
        app.session.use("second-placeholder")
        headers = {}
        give(headers)
        self.assertEqual(headers["Authorization"],"Bearer second-placeholder")

    def test_everything_fits_after_the_screen_changes(self):
        app = self.app
        self.pump(.1)
        app.overlay.answers.show("Hello there")
        app.panel.place(0,0,1280)
        app.overlay.resize((0,0,1280,680),1280,720)
        self.pump(.6)
        x,y,right,bottom = app.overlay.answers.live.rect()
        self.assertTrue(0<=x and 0<=y and right<=1280 and bottom<=680)
        self.assertLessEqual(app.panel.x.x,1280)
        self.assertEqual(app.overlay.ink.size,(1280,720))


if __name__=="__main__":
    unittest.main(verbosity=2)
