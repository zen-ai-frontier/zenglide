from answers import Answers
from halo import Halo
from ink import Ink
from pointer import Pointer,Ripple
import math
import system
import tkinter as tk

KEY = "#010203"


class Overlay:
    def __init__(self, root, w, h):
        win = self.win = tk.Toplevel(root)
        win.withdraw()
        win.overrideredirect(True)
        win.geometry(f"{w}x{h}+0+0")
        win.attributes("-topmost", True)
        self.canvas = tk.Canvas(win, bg=KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        if not system.glass(win,KEY):
            win.destroy()
            raise RuntimeError("Click-through overlay unavailable")

        self.answers = Answers(root,w,h)
        self.ink = Ink(root,w,h)
        self.halo = Halo(root,w,h)
        self.pointer = Pointer(root)
        self.ripple = Ripple(root)
        self.root = root
        self.home = None
        self.last = None
        self.serial = 0

    def resize(self,area,w,h):
        """The main display changed."""
        self.halo.hide()
        self.reset_pointer()
        self.ink.clear()
        self.answers.fit(area)
        self.ink.fit(w,h)

    def point(self,x,y):
        self.serial += 1
        self.last = x,y
        self.pointer.show(x,y)

    def glide(self,x,y):
        """Fly out of the dock, or the last spot. last is the goal at once."""
        a,b = self.last or (self.home(False) if self.home else (x,y))
        self.serial += 1
        self.last = x,y
        self.pointer.fly(a,b,x,y,min(70,math.hypot(x-a,y-b)*.12))

    def flight(self,x,y):
        """Seconds a glide to this point takes."""
        a,b = self.last or (self.home(False) if self.home else (x,y))
        return self.pointer.seconds(a,b,x,y)

    def tap(self):
        if self.last:
            self.ripple.play(*self.last)

    def reset_pointer(self):
        self.serial += 1
        self.pointer.hide()
        self.last = None

    def return_home(self,wait=1900):
        if not self.last or not self.home:
            return
        version = self.serial
        x,y = self.last
        def fly():
            if version != self.serial:
                return
            a,b = self.home(False)
            self.pointer.fly(x,y,a,b,min(70,math.hypot(x-a,y-b)*.12))
            self.root.after(round(1000*self.pointer.seconds(x,y,a,b))+20,land)
        def land():
            if version == self.serial:
                self.reset_pointer()
                self.home(True)
        self.root.after(wait,fly)

    def clear(self):
        self.halo.hide()
        self.reset_pointer()
        self.ink.clear()
        self.answers.clear()

    def draw(self,shape,**place):
        self.ink.draw(shape,**place)
