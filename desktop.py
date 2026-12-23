"""Zenglide for Windows."""
import ctypes as c
import ctypes.wintypes
import sys
import os
import queue
import re
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor

from connection import Session
from panel import Panel
from voice import Voice
from ears import off
from agent import MODEL,Agent
from history import History
from hands import Apps,Hands,front_window
import aloud
import notes
import summon
from wire import Race
from overlay import Overlay
from faults import note

USER = c.windll.user32
NAME = re.compile(r"(?:[zsx][ea]nd?|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|slide|guide|lied)\b",re.I)


def aware():
    """Real pixels on every display. Must run before the first window."""
    try:
        if USER.SetProcessDpiAwarenessContext(c.c_void_p(-4)):
            return
    except AttributeError:
        pass
    USER.SetProcessDPIAware()


POOL = ThreadPoolExecutor(max_workers=2)


class Desktop:
    def __init__(self,root):
        self.root = root
        root.title("Zenglide")
        self.w,self.h = USER.GetSystemMetrics(0),USER.GetSystemMetrics(1)
        self.overlay = Overlay(root,self.w,self.h)
        self.session = Session()
        self.last_window = None
        self.jobs = queue.SimpleQueue()
        self.apps = Apps(load=False)
        self.wire = None
        self.unseen = set()
        self.past = []
        self.chat = []
        self.wasted,self.hinted = 0,False
        self.area,self.checked = None,0.
        self.turn = None
        self.history = History(root)
        self.voice = Voice(self)
        self.active = False
        self.status = tk.StringVar(value="Ready")
        self.panel = Panel(self)
        self.overlay.home = self.panel.home
        self.summon = None
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<Destroy>",self.shutdown,add="+")
        self.poll()

    def enable_ai(self):
        """A working key is all it takes. Requests still only start when the user makes one."""
        self.apps = Apps()
        self.warm()

    def connect(self):
        from connection import setup
        setup(self,self.connected)

    def connected(self):
        self.enable_ai()
        self.panel.welcome()

    def sign_out(self):
        """Forget the key, here and in Windows."""
        import vault
        if self.active:
            self.finish("Stopped")
        self.voice.close()
        self.panel.settle()
        self.session.forget()
        vault.delete()
        self.wire = None

    def shutdown(self,event):
        if event.widget is not self.root:
            return
        self.session.forget()
        if self.summon:
            self.summon.close()
        if self.turn:
            self.turn.cancel()
        self.voice.close()
        for timer in self.root.tk.splitlist(self.root.tk.call("after","info")):
            self.root.after_cancel(timer)

    def poll(self):
        try:
            self.watch()
        finally:
            # Whatever went wrong, Esc and Stop must keep working.
            if not self.gone():
                self.root.after(8 if self.active else 15,self.poll)

    def watch(self):
        agent = self.turn if isinstance(self.turn,Agent) else None
        if self.active and USER.GetAsyncKeyState(27) & 0x8000 and not (
                agent and time.monotonic()-agent.hands.esc<.4):
            self.finish("Stopped with Esc")
        self.drain()
        if time.monotonic()-self.checked>1:
            self.checked = time.monotonic()
            self.fit()
        if not self.active:
            self.last_window = front_window() or self.last_window

    def fit(self):
        """A screen was plugged in, taken away or resized. Everything moves to where it can be seen."""
        rect = c.wintypes.RECT()
        USER.SystemParametersInfoW(48,0,c.byref(rect),0)
        area = rect.left,rect.top,rect.right,rect.bottom,USER.GetSystemMetrics(0),USER.GetSystemMetrics(1)
        if self.area and area!=self.area and area[2]>area[0]:
            self.w,self.h = area[4:]
            self.panel.place(*area[:3])
            self.overlay.resize(area[:4],*area[4:])
        self.area = area

    # ---- the agent --------------------------------------------------------------

    def post(self,fn):
        """Run something on the UI thread. Safe from any thread."""
        self.jobs.put(fn)

    def drain(self):
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                return
            try:
                job()
            except Exception as exc:
                note(exc)
                # One bad drawing must never take Stop and Esc down with it.
                if self.gone():
                    return
                self.root.report_callback_exception(*sys.exc_info())

    def gone(self):
        try:
            return not self.root.winfo_exists()
        except tk.TclError:
            return True

    def warm(self):
        """Open the connection ahead of the request."""
        if self.wire is None or self.wire.stop.is_set():
            self.wire = Race(lambda headers:self.session._authorize(headers))
        self.wire.warm()

    def overheard(self,text):
        """Talk in the room that keeps turning out not to be for Zenglide. After three of those it waits for its name."""
        if self.wasted<3:
            return False
        if NAME.search(text):
            self.wasted = 0
            return False
        if not self.hinted:
            self.hinted = True
            self.overlay.answers.show("I hear other voices, so start with “Zenglide” when you want me.")
        return True

    def tell(self,text,listening=False,spoken=False):
        """A typed request or a spoken phrase. It starts a request or joins the running one."""
        if self.voice.recorder and off(text):
            self.voice.stop()
            return
        if isinstance(self.turn,Agent):
            self.turn.hear(text)
            return
        quick = summon.instant(text)
        if quick and self.instant(*quick):
            return
        if spoken and self.overheard(text):
            return
        if not spoken:
            self.wasted = 0
        if self.wire is None or self.wire.stop.is_set():
            self.wire = Race(lambda headers:self.session._authorize(headers))
        window = self.last_window if self.last_window and USER.IsWindow(self.last_window) else None
        aloud.hush()
        agent = self.turn = Agent(self,MODEL,self.wire,window)
        if self.past:
            agent.before = "Earlier in this chat:\n"+"\n".join(self.past[-3:])+"\n\n"
        agent.chat = list(self.chat)
        agent.hearing,agent.spoken = listening,spoken
        self.active = True
        self.overlay.reset_pointer()
        self.overlay.ink.clear()
        self.overlay.answers.clear()
        agent.hear(text)
        agent.start()

    def instant(self,what,arg):
        """Everyday commands, done at once with no AI and nothing sent anywhere."""
        say = self.overlay.answers.show
        if what=="keys":
            def press():
                try:
                    hands = Hands()
                    for _ in range(arg[1]):
                        hands.keys(arg[0])
                except RuntimeError as exc:
                    self.post(lambda text=str(exc):say(text))
            POOL.submit(press)
        elif what=="lock":
            USER.LockWorkStation()
        elif what=="hide":
            self.panel.tuck(True)
        elif what=="come":
            spot = c.wintypes.POINT()
            USER.GetCursorPos(c.byref(spot))
            self.panel.tuck(False)
            self.overlay.glide(spot.x+26,spot.y+10)
            self.overlay.return_home(6000)
        elif what=="dock":
            self.overlay.return_home(0)
        elif what=="time":
            say("It's "+time.strftime("%I:%M %p").lstrip("0"))
        elif what=="date":
            say("It's "+time.strftime("%A, ")+str(time.localtime().tm_mday)+time.strftime(" %B %Y"))
        else:
            return False
        return True

    def called(self,what):
        """A shortcut, or Zenglide opened a second time."""
        if what=="toggle" and not self.panel.tucked:
            self.panel.tuck(True)
            return
        if what.startswith("taken"):
            self.overlay.answers.show(f"Another app uses {what[6:]}, so that shortcut won't work here.")
            return
        self.panel.tuck(False)
        if what=="talk":
            self.panel.voice()
        elif not self.active:
            self.panel.grab()

    def clip(self,text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def remind(self,minutes,text):
        def ring():
            self.panel.tuck(False)
            self.panel.bloom.v += 9
            self.overlay.answers.show(text,"Reminder",pinned=True)
            self.root.bell()
        self.root.after(round(minutes*60000),ring)

    def conclude(self,agent,error):
        """The agent finished by itself."""
        if self.turn is not agent:
            return
        self.turn = None
        did = [s[:140] for s in agent.steps if not s.startswith(("FAILED","Looked","The user","Those same","Not typed","Unknown","The connection"))]
        self.wasted = self.wasted+1 if agent.spoken and not did and not agent.said and not error else 0
        reply = " ".join(agent.said) or error or "Done"
        self.history.write(f"You · {agent.words}\n"+"".join(f"      {s}\n" for s in did[-20:])+f"Zenglide · {reply}")
        self.past.append(f"User: {agent.words[:300]}\nYou did: {'; '.join(agent.steps[-8:])[:500]}\nYou said: {reply[:300]}")
        if agent.said and not error:
            self.chat = [*self.chat[-11:],(agent.words[:1500],reply[:1200])]
        if error:
            self.overlay.answers.show(error)
        if (agent.said or error) and notes.load()["aloud"]:
            aloud.say(reply)
        late = "" if error else agent.unread.strip()
        self.finish(error or "Finished",hold=7000 if agent.pointed else 900,keep=True)
        if late:
            self.tell(late,self.voice.talking)          # Said just as the last request ended.

    def hide_from_capture(self,on):
        """Keep the bar, pointer and cards out of the pictures the model sees, during a request only."""
        import ctypes.wintypes as wt
        if on and not isinstance(self.turn,Agent):
            return
        mine = set()
        @c.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
        def visit(h,_):
            pid = wt.DWORD()
            USER.GetWindowThreadProcessId(wt.HWND(h),c.byref(pid))
            if pid.value==os.getpid() and USER.IsWindowVisible(wt.HWND(h)):
                mine.add(h)
            return True
        if on:
            USER.EnumWindows(visit,0)
        for h in (mine-self.unseen if on else self.unseen):
            USER.SetWindowDisplayAffinity(wt.HWND(h),0x11 if on else 0)
        if on and mine-self.unseen:
            self.unseen = self.unseen|mine
            for _ in range(2):
                c.windll.dwmapi.DwmFlush()
        elif not on:
            self.unseen = set()

    def finish(self,msg,hold=None,keep=False):
        """End what is running. The microphone is the user's own switch, so it stays as it is.

        Phrases still being written down are dropped, unless keep says they were meant for what comes next."""
        turn,self.turn = self.turn,None
        if not msg.startswith("Finished"):
            aloud.hush()
        if isinstance(turn,Agent):
            turn.cancel()
            if self.session.ready:
                self.warm()             # Stopping closed the connection. Have the next one waiting.
            self.history.write(f"You · {turn.words}\nZenglide · {msg}")
            self.past.append(f"User: {turn.words[:300]}\nYou did: {'; '.join(turn.steps[-8:])[:500]}\nThen it was stopped.")
        self.hide_from_capture(False)
        if not keep:
            self.voice.forget()
        self.active = False
        self.panel.settle()
        self.panel.done = msg.startswith("Finished")
        self.overlay.halo.hide()
        self.status.set(msg)
        if not msg.startswith("Finished"):
            self.overlay.answers.show(msg)
        # Leave a "right there" pointer up long enough to be seen.
        self.overlay.return_home(hold or 1900)

    def close(self):
        if self.active:
            self.finish("Stopped")
        self.root.destroy()


def main():
    event = None
    if len(sys.argv)<2:
        event = summon.claim()
        if event is None:
            return                      # Already open. That copy has just been called up.
    aware()
    c.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Zenglide")     # Or the taskbar calls it Python.
    root = tk.Tk()
    from PIL import ImageTk
    from mark import icon
    root.window_icon = ImageTk.PhotoImage(icon(64),master=root)
    root.iconphoto(True,root.window_icon)
    app = Desktop(root)
    if "--smoke" not in sys.argv:
        app.session.restore()
        if event:
            app.summon = summon.Summon(lambda what:app.post(lambda:app.called(what)),event)
        if app.session.ready:
            app.enable_ai()
        else:
            root.after(300,app.connect)
    else:
        app.overlay.draw("box",x=140,y=120,w=200,h=90)
        app.overlay.draw("arrow",x=110,y=280,x2=220,y2=210)
        app.overlay.point(240,190)
        def check():
            ok = not app.active and app.overlay.ink.count==2 and bool(USER.IsWindowVisible(app.overlay.pointer.hwnd))
            print("overlay",ok,app.status.get())
            app.close()
            if not ok:
                raise SystemExit(1)
        root.after(1500,check)
    root.mainloop()
