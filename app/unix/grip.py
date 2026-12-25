"""The parts of the hands that are the same on a Mac and on Linux. Each has its own hands.py on top."""
import re
import time
from apps import Halt

NAMES = {"return":"enter","escape":"esc","del":"delete","control":"ctrl","windows":"win","cmd":"win","command":"win","super":"win","meta":"win","option":"alt","apps":"menu",
         "prtsc":"printscreen","mute":"volumemute","volumemute":"mute","=":"plus","-":"minus"}
NAMES["mute"] = "mute"
PLAIN = {"enter","tab","esc","space","backspace","delete","insert","home","end","pageup","pagedown","left","up","right","down","menu","capslock","printscreen","volumeup","volumedown",
         "mute","playpause","nexttrack","prevtrack","plus","minus",*",./;'[]\\`",*"abcdefghijklmnopqrstuvwxyz0123456789",*(f"f{i}" for i in range(1,25))}
MODIFIERS = "win","ctrl","alt","shift"


def parts(keys):
    """(modifiers, key) of 'ctrl+shift+t', with one name for each key. Raises ValueError on one it does not know."""
    found = [NAMES.get(p.strip().lower(),p.strip().lower()) for p in re.split(r"\+(?!$)",keys) if p.strip()]
    found = ["plus" if p=="+" else p for p in found]
    if not found or any(p not in PLAIN and p not in MODIFIERS for p in found):
        raise ValueError(f"Unknown key {keys!r}")
    if any(p not in MODIFIERS for p in found[:-1]):
        raise ValueError("Press one key or shortcut at a time, with ctrl, alt, shift or win before the key")
    held = [m for m in MODIFIERS if m in found]
    return held,None if found[-1] in MODIFIERS else found[-1]


def spelling(keys,where=""):
    held,name = parts(keys)
    return "+".join(held+([name] if name else []))


class Grip:
    """Sharing the computer with its user. The system adds: idle, press, letters, point, button, turn, cursor, active, front."""
    def __init__(self,stopped=lambda:False,clear_way=lambda x,y:None):
        self.stopped,self.clear_way = stopped,clear_way
        self.sent = self.user = 0.
        self.esc = 0.

    def check(self):
        if self.stopped():
            raise Halt()
        self.quiet()            # Remember real activity before our own input hides it.

    def quiet(self):
        """Milliseconds since the user last touched anything, ignoring our own input."""
        now = time.monotonic()
        last = now-self.idle()
        if last>self.sent+.05:
            self.user = last
        return (now-self.user)*1000 if self.user else 60000

    def sharing(self):
        return self.quiet()<1500

    def pause(self,seconds):
        until = time.monotonic()+seconds
        while time.monotonic()<until:
            if self.stopped():
                raise Halt()
            time.sleep(min(.02,max(0,until-time.monotonic())))

    def gap(self,typing=False):
        """Wait briefly for a natural gap, so nothing lands in the middle of the user's own work."""
        until = time.monotonic()+2.5
        while time.monotonic()<until:
            if not self.busy() and (not typing or self.quiet()>350):
                return
            self.pause(.02)

    def keys(self,text):
        self.gap()
        self.check()
        held,name = parts(text)
        if name=="esc":
            self.esc = time.monotonic()
        self.press(held,name)
        self.sent = time.monotonic()

    def type(self,text,window=None,slow=False):
        """Quick bursts, only ever into the given window."""
        self.gap(typing=True)
        size = 1 if slow else 40
        text = text.replace("\r\n","\n")
        for i in range(0,len(text),size):
            if window and self.active()!=window and not self.front(window):
                raise RuntimeError("another window came to the front while typing")
            self.check()
            self.letters(text[i:i+size])
            self.sent = time.monotonic()
            self.pause(.02 if slow else .012)

    def mouse(self,x,y,act,settle=.02):
        """Go there, act, and give the pointer back where the user had it."""
        self.gap()
        if self.covered(x,y):
            self.clear_way(x,y)
            self.pause(.09)
        self.check()
        was = self.cursor()
        self.point(x,y)
        try:
            time.sleep(settle)
            act()
            time.sleep(settle)
        finally:
            self.point(*was)
            self.sent = time.monotonic()

    def click(self,x,y,button="left",count=1):
        def act():
            for i in range(count):
                self.button(x,y,button,True,i+1)
                self.button(x,y,button,False,i+1)
        self.mouse(x,y,act)

    def wheel(self,x,y,amount):
        """Positive scrolls down."""
        self.mouse(x,y,lambda:self.turn(amount),.01)

    def drag(self,x,y,x2,y2):
        def act():
            self.button(x,y,"left",True,1)
            try:
                for i in range(1,19):
                    if self.stopped():
                        raise Halt()
                    t = i/18
                    t = t*t*(3-2*t)
                    self.point(x+(x2-x)*t,y+(y2-y)*t,True)
                    time.sleep(.012)
                time.sleep(.05)
            finally:
                self.button(x2,y2,"left",False,1)
        self.mouse(x,y,act)
