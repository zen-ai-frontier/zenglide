"""The top bar. One per-pixel-alpha surface, drawn every frame and driven by springs.

Tk supplies the window, focus and events. No Tk widget is visible: every pixel is
composed here, so edges, shadows and motion stay smooth at any display scale.
"""
import ctypes as c
from ctypes import wintypes as wt
import math
import threading
import time
import tkinter as tk
from PIL import Image,ImageChops,ImageDraw,ImageFilter,ImageFont
import bar
import aloud
import mark
import notes
import shortcut
from mark import STEPS as TURN
from pointer import Surface,artwork
from faults import note
from summon import TOGGLE

INK = "#f4f7ff"
SEND,STOP = ("#e6ebf7","#12151b"),("#3b2a31","#ffb7ba")       # the disc and the sign on it
MUTED = "#b9c7df"
LIGHT = "#232731"

WIDTH,HEIGHT = 460,412          # surface, in DIP
PILL_TOP,PILL_H,PAD = 60,46,20  # pill box and shadow margin
CIRCLE = 62
SMALL,OPEN = 268,412
ROW = 42
ICONS = {"mic":"\ue720","send":"\ue74a","stop":"\ue71a","more":"\ue712","close":"\ue8bb"}
WORDS = {"Checking":"Looking","Focusing":"Looking","Observing":"Looking","Thinking":"Thinking","Click":"Clicking",
         "Type":"Typing","Scroll Down":"Scrolling","Scroll Up":"Scrolling"}
HELP = ("Click the circle and talk, or type here.","The mic stays on until you click it again.","Ctrl+Shift+Space talks from anywhere.",
        TOGGLE+" hides or shows Zenglide.","“Research green tea and write 200 words”","“Close every tab about shoes”",
        "“Make the video, wait for it, then post it”","Keep using your PC. Esc or Stop ends a task.")


class Spring:
    __slots__ = ("x","v","goal","k","d")
    def __init__(self,x=0.,k=430.,d=35.):
        self.x = self.goal = float(x)
        self.v,self.k,self.d = 0.,k,d

    def step(self,dt):
        while dt>0:
            h = min(dt,.004)
            self.v += (self.k*(self.goal-self.x)-self.d*self.v)*h
            self.x += self.v*h
            dt -= h
        if abs(self.goal-self.x)<.002 and abs(self.v)<.02:
            self.x,self.v = self.goal,0.

    def snap(self,x):
        self.x = self.goal = float(x)
        self.v = 0.

    @property
    def busy(self):
        return self.x!=self.goal or self.v!=0


class Button:
    def __init__(self,slot):
        self.slot = slot
        self.shown,self.hover,self.press = Spring(0),Spring(0),Spring(0,700,38)

    @property
    def springs(self):
        return self.shown,self.hover,self.press


def slab(w,h,r,pad,top="#171a21",bottom="#111419",glow=.09,shadow=.4):
    """Rounded glass panel with a lit rim and a soft shadow, later stretched as nine slices."""
    k = 4
    W,H = w+2*pad,h+2*pad
    mask = Image.new("L",(W*k,H*k))
    ImageDraw.Draw(mask).rounded_rectangle((pad*k,pad*k,(pad+w)*k-1,(pad+h)*k-1),r*k,fill=255)
    inner = Image.new("L",(W*k,H*k))
    ImageDraw.Draw(inner).rounded_rectangle((pad*k+k,pad*k+k,(pad+w)*k-1-k,(pad+h)*k-1-k),(r-1)*k,fill=255)
    small = mask.resize((W,H),Image.Resampling.LANCZOS)
    rim = ImageChops.subtract(mask,inner).resize((W,H),Image.Resampling.LANCZOS)
    out = Image.new("RGBA",(W,H))
    if shadow:
        soft = ImageChops.offset(small,0,round(pad*.28)).filter(ImageFilter.GaussianBlur(pad*.36))
        dark = Image.new("RGBA",(W,H),"#000000")
        dark.putalpha(soft.point(lambda v:round(v*shadow)))
        out = dark
    body = Image.new("RGB",(1,H))
    a,b = [tuple(int(col[i:i+2],16) for i in (1,3,5)) for col in (top,bottom)]
    for y in range(H):
        t = min(1,max(0,(y-pad)/max(1,h-1)))
        body.putpixel((0,y),tuple(round(p+(q-p)*t) for p,q in zip(a,b)))
    body = body.resize((W,H)).convert("RGBA")
    body.putalpha(small)
    out.alpha_composite(body)
    fade = Image.linear_gradient("L").resize((W,H)).point(lambda v:255-round(v*.7))
    light = Image.new("RGBA",(W,H),"#dfe9ff")
    light.putalpha(ImageChops.multiply(rim,fade).point(lambda v:round(v*glow*1.6)))
    out.alpha_composite(light)
    return out


def nine(art,cap,w,h):
    """Stretch only the flat middle of a slab. Corners stay pixel exact."""
    aw,ah = art.size
    low = min(cap,(ah-1)//2)
    w,h = max(w,2*cap+1),max(h,2*low+1)
    if (w,h)==(aw,ah):
        return art
    out = Image.new("RGBA",(w,h))
    xs = ((0,cap,0,cap),(cap,aw-cap,cap,w-cap),(aw-cap,aw,w-cap,w))
    ys = ((0,low,0,low),(low,ah-low,low,h-low),(ah-low,ah,h-low,h))
    for sx,sx2,dx,dx2 in xs:
        for sy,sy2,dy,dy2 in ys:
            piece = art.crop((sx,sy,sx2,sy2))
            if piece.size!=(dx2-dx,dy2-dy):
                piece = piece.resize((dx2-dx,dy2-dy),Image.Resampling.BILINEAR)
            out.paste(piece,(dx,dy))
    return out


def icons(size):
    """Windows 11 calls its icon font one thing and Windows 10 another. The signs used are in both."""
    try:
        return ImageFont.truetype("SegoeIcons.ttf",size)
    except OSError:
        return ImageFont.truetype("segmdl2.ttf",size)


class Panel:
    def __init__(self,app):
        self.app = app
        root = self.root = app.root
        area = wt.RECT()
        if c.windll.user32.SystemParametersInfoW(48,0,c.byref(area),0):
            self.left,self.right,self.top = area.left,area.right,area.top
        else:
            self.left,self.right,self.top = 0,app.w,0
        self.scale = min(max(1,root.winfo_fpixels("1i")/96),(self.right-self.left)/WIDTH)
        p = self.px
        self.W,self.H = p(WIDTH),p(HEIGHT)
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost",True)
        root.configure(bg="black")
        root.geometry(f"{self.W}x{self.H}+{(self.left+self.right-self.W)//2}+{self.top}")
        root.deiconify()
        root.update_idletasks()
        self.surface = Surface(root,self.W,self.H)
        self.hwnd = self.surface.hwnd

        self.anchor = 1
        self.line = tk.StringVar(root)
        self.caret = self.mark = 0
        self.scroll = 0
        self.focused = False
        self.adding = False
        self.listening = False
        self.note = None
        self.settled = 0
        self.done = False                       # the last task finished by itself, which the bar says for a moment
        self.menu_open = False
        self.page = "menu"
        self.pulse = 0
        self.phase = 0.
        self.typed = time.monotonic()
        self.last = time.perf_counter()
        self.drag = None
        self.over = self.pointer = None
        self.shake = 0
        self.dead = False
        self.frames = 0
        self.width = Spring(SMALL,360,30)
        self.x = Spring(self.rest(1,SMALL),300,30)
        self.y = Spring(-70,260,24)
        self.y.goal = 0
        self.drop = Spring(0,380,33)
        self.row = Spring(0,520,40)
        self.row_on = Spring(0)
        self.bloom = Spring(.4,300,16)
        self.bloom.goal = 1
        self.buttons = {"mic":Button(2),"send":Button(2),"more":Button(1),"close":Button(0),"stop":Button(0)}
        self.items = [("Account","\ue77b",app.connect),("History","\ue81c",app.history.show),
                      ("Help","\ue897",self.help),("Hide","\ue70e",self.hide),("Quit","\ue7e8",app.close)]
        self.main = self.items
        self.tries = [(text,"\ue768",lambda t=text:app.tell(t)) for text in ("Find lo-fi on YouTube","Write a poem in Notepad","What is on my screen?")]

        self.font = ImageFont.truetype("segoeui.ttf",p(15))
        self.bold = ImageFont.truetype("seguisb.ttf",p(15))
        self.icon_font = icons(p(16)*4)
        self.cache = {}
        self.pill = slab(p(PILL_H)+8,p(PILL_H),p(PILL_H)//2,p(PAD))
        self.sheet = slab(p(60),p(60),p(18),p(PAD),"#171a21","#12151b")
        self.glass = slab(p(34),p(34),p(11),0,"#232833","#232833",.0,0)
        self.ring = mark.Aurora(p(CIRCLE))
        self.pool = self.ring.pool()
        self.parked = artwork(self.scale)
        self.rim = mark.Rim(p(76))
        self.away = Spring(0,170,24)            # the light that runs round while the pointer is out
        self.lap = 0.
        self.splash = -9.,0.                    # when the water was last disturbed, and how hard
        self.hearing = Spring(0,260,24)         # how far the dock has turned to listening
        self.past = [0.]*90                     # how loud it was, newest first, 60 steps a second
        self.beat = self.loud = 0.
        self.lean = Spring(0,130,19),Spring(0,130,19)
        self.leaned = 0.,0.
        self.between = {}
        self.gone_out = False
        self.tucked = False
        self.blooms = {}
        self.body = None
        threading.Thread(target=self.warm,args=(self.ring,self.blooms),daemon=True).start()

        self.line.trace_add("write",self.changed)
        for event,fn in (("<ButtonPress-1>",self.down),("<B1-Motion>",self.move),("<ButtonRelease-1>",self.up),
                         ("<Motion>",self.hover),("<Leave>",self.leave),("<Key>",self.key),
                         ("<FocusIn>",self.focus),("<FocusOut>",self.blur)):
            root.bind(event,fn,add="+")
        root.bind("<Control-m>",lambda _:self.action(self.voice))
        root.bind("<Alt-F4>",lambda _:self.action(app.close))
        root.bind("<Escape>",self.escape)
        root.bind("<Destroy>",self.gone,add="+")
        self.timing = c.windll.winmm
        # Stay smooth when other programs keep every core busy.
        kernel = c.windll.kernel32
        kernel.GetCurrentThread.restype = wt.HANDLE
        kernel.SetThreadPriority(wt.HANDLE(kernel.GetCurrentThread()),2)
        self.fast = False
        self.loop()

    # ---- geometry -------------------------------------------------------------

    def px(self,v):
        return round(v*self.scale)

    def rest(self,anchor,width):
        """Pill centre in screen pixels for a dock, so the pill grows away from the edge."""
        half,gap = self.px(width)/2,self.px(14)
        return (self.left+gap+half,(self.left+self.right)/2,self.right-gap-half)[anchor]

    def mode(self):
        if self.listening and (self.app.voice.talking or not self.app.active):
            return "listening"
        return "working" if self.app.active else "idle"

    def pill_box(self):
        """Pill edges inside the surface, in pixels."""
        half = self.width.x*self.scale/2
        return self.W/2-half,self.px(PILL_TOP),self.W/2+half,self.px(PILL_TOP+PILL_H)

    def circle_at(self):
        return self.W/2,self.px(PILL_TOP+8)-self.px(CIRCLE)/2+self.px(2)

    def slot(self,button):
        _,_,right,_ = self.pill_box()
        return right-self.px(24+36*button.slot),self.px(PILL_TOP+PILL_H/2)

    def drop_height(self):
        return self.drop.x*(len(self.items)*ROW+16 if self.page=="menu" else len(HELP)*28+26)

    def drop_box(self):
        left = self.W/2-self.px(128 if self.page=="menu" else 178)
        top = self.px(PILL_TOP+PILL_H+8)
        return left,top,self.W-left,top+self.px(max(0,self.drop_height()))

    def hit(self,x,y):
        if self.menu_open:
            a,b,r,d = self.drop_box()
            if a<=x<=r and b<=y<=d:
                if self.page=="menu":
                    index = int((y-b-self.px(8))/self.px(ROW))
                    return ("item",max(0,min(index,len(self.items)-1)))
                return ("sheet",0)
        for name,button in self.buttons.items():
            bx,by = self.slot(button)
            if button.shown.goal and math.hypot(x-bx,y-by)<=self.px(17):
                return ("button",name)
        fx,fy = self.circle_at()
        if math.hypot(x-fx,y-fy)<=self.px(29):
            return ("circle",0)
        a,b,r,d = self.pill_box()
        return ("pill",0) if a<=x<=r and b<=y<=d else None

    def home(self,arrived):
        if arrived:
            self.pulse = time.monotonic()
            self.bloom.v += 5
            self.splash = time.monotonic(),-6.5
        # The tip's place when the pointer rests centred in the ring.
        fx,fy = self.circle_at()
        return round(self.x.x-self.W/2+fx-11*self.scale),round(self.top+self.y.x*self.scale+fy-12*self.scale)

    def tuck(self,away):
        """Slide up out of sight, or back down."""
        self.tucked = away
        self.y.goal = -130 if away else 0
        if away:
            self.close_menu()
            self.app.voice.stop()       # Never listening while there is nothing to show it.

    def place(self,left,top,right):
        self.left,self.top,self.right = left,top,right
        self.x.snap(self.rest(self.anchor,self.width.goal))

    def avoid(self,x,y):
        """Get out of the way when a target sits under the bar."""
        half,gap = self.px(max(self.width.x,CIRCLE))/2,self.px(10)
        if abs(x-self.x.x)>half+gap or y>self.top+self.px(PILL_TOP+PILL_H)+gap:
            return
        self.anchor = max(range(3),key=lambda i:abs(self.rest(i,self.width.goal)-x))
        self.x.snap(self.rest(self.anchor,self.width.goal))
        self.frame(0)

    # ---- state ----------------------------------------------------------------

    def action(self,fn,*args):
        fn(*args)
        return "break"

    def changed(self,*_):
        n = len(self.line.get())
        self.caret = self.mark = min(self.caret,n) if self.editing else n
        self.typed = time.monotonic()

    editing = False
    missed = 0

    def edit(self,text,caret):
        self.editing = True
        self.caret = caret
        self.line.set(text)
        self.editing = False
        self.caret = self.mark = caret

    def settle(self):
        """A turn, recording or countdown ended."""
        self.settled = time.monotonic()
        self.listening = self.app.voice.recorder is not None
        self.note = None

    def draft(self,text):
        self.line.set(" ".join(text.split()))
        self.grab()

    def show(self,_=True):
        self.tuck(False)
        self.root.deiconify()

    def grab(self):
        self.root.focus_force()

    def voice(self):
        self.close_menu()
        app = self.app
        if app.voice.recorder:
            app.voice.stop()
        elif app.active and not hasattr(app.turn,"hear"):
            app.finish("Stopped")
        elif app.session.ready:
            self.tuck(False)
            app.voice.start()
        else:
            app.connect()

    def just_ended(self):
        """A task finished by itself this very moment, so a press meant for it must not do the next thing instead."""
        return not self.app.active and time.monotonic()-self.settled<.7

    def stop_now(self):
        if self.just_ended():
            return
        if self.app.active:
            self.app.finish("Stopped")
        elif self.app.voice.recorder:
            self.app.voice.stop()       # Nothing is running, so Stop turns the microphone off.
        else:
            self.app.overlay.clear()

    def submit(self):
        self.close_menu()
        if not self.line.get().strip():
            self.shake = time.monotonic()
            return
        bar.submit(self)

    def menu(self):
        if self.menu_open:
            self.close_menu()
        else:
            self.items = self.main if shortcut.place().exists() else [*self.main[:3],("Add to Start menu","\ue710",self.pin),*self.main[3:]]
            on = notes.load()["aloud"]
            self.items = [*self.items[:3],("Stop reading aloud" if on else "Read replies aloud","\ue767",self.loudly),*self.items[3:]]
            self.page,self.menu_open = "menu",True
            self.grab()

    def close_menu(self):
        self.menu_open = False

    def hide(self):
        self.tuck(True)
        self.app.overlay.answers.show("I'm still here. "+TOGGLE+" brings me back.")

    def loudly(self):
        on = not notes.load()["aloud"]
        notes.save(aloud=on)
        text = "I'll read my replies out loud now. Esc stops me." if on else "Okay, I'll stay quiet."
        self.app.overlay.answers.show(text)
        aloud.say(text) if on else aloud.hush()

    def pin(self):
        try:
            shortcut.add(*shortcut.here())
            text = "Added. You'll find Zenglide in the Start menu."
        except (OSError,KeyError) as exc:
            note(exc)
            text = "Windows didn't allow that. You can still open me from my folder."
        self.app.overlay.answers.show(text)

    def welcome(self):
        """The first minute: what to do, and three things to try with one click."""
        self.show()
        self.items = self.tries
        self.page,self.menu_open = "menu",True
        self.bloom.v += 7
        self.grab()
        self.app.overlay.answers.show("Click the circle and talk, or pick one of these to see it work.","You're ready",pinned=True)

    def help(self):
        self.page,self.menu_open = "help",True
        self.drop.x = .55

    def escape(self,_=None):
        aloud.hush()
        if self.menu_open:
            self.close_menu()
        elif self.just_ended():
            pass
        elif self.app.active:
            self.app.finish("Stopped")
        elif self.line.get():
            self.line.set("")
        elif self.app.voice.recorder:
            self.app.voice.stop()
        else:
            self.app.overlay.clear()
        return "break"

    def press(self,name):
        """Run a control exactly as a click does."""
        {"mic":self.voice,"send":self.submit,"stop":self.stop_now,"more":self.menu,
         "close":self.hide,"circle":self.voice}[name]()

    # ---- input ----------------------------------------------------------------

    def down(self,event):
        target = self.hit(event.x,event.y)
        if not self.app.active and target and target[0]=="button" and time.monotonic()-self.settled<.7:
            # The press that stopped a turn must not land on X, which takes Stop's place.
            target = None
        self.drag = [event.x_root,self.x.x,target,False]
        if target and target[0]=="button":
            self.buttons[target[1]].press.goal = 1
        elif target and target[0]=="circle":
            self.bloom.goal = .9
        if not target or target[0] not in ("item","sheet") and target!=("button","more"):
            self.close_menu()
        if target and not self.app.active:
            self.grab()
        elif target and target[0]=="pill" and self.open_ended():
            self.adding = True
            self.grab()

    def move(self,event):
        if not self.drag:
            return
        start,x,target,moved = self.drag
        if target and target[0] in ("circle","pill") and (moved or abs(event.x_root-start)>5):
            self.drag[3] = True
            half = self.px(self.width.x)/2
            self.x.snap(max(self.left+half,min(x+event.x_root-start,self.right-half)))

    def up(self,event):
        if not self.drag:
            return
        _,_,target,moved = self.drag
        self.drag = None
        for button in self.buttons.values():
            button.press.goal = 0
        self.bloom.goal = 1
        if moved:
            self.anchor = min(range(3),key=lambda i:abs(self.rest(i,self.width.goal)-self.x.x))
            return
        if not target or self.hit(event.x,event.y)!=target:
            return
        kind,value = target
        if kind=="button":
            self.press(value)
        elif kind=="circle":
            self.voice()
        elif kind=="item":
            # Let the press be seen, then close and act.
            action = self.items[value][2]
            if action!=self.help:
                self.close_menu()
            self.root.after(90,action)
        elif kind=="pill" and not self.app.session.ready:
            self.app.connect()
        elif kind=="pill" and self.mode()=="idle":
            x = event.x-self.pill_box()[0]-self.px(20)+self.scroll
            text = self.line.get()
            self.caret = self.mark = min(range(len(text)+1),key=lambda i:abs(self.font.getlength(text[:i])-x))
            self.typed = time.monotonic()

    def hover(self,event):
        self.pointer = event.x,event.y
        self.over = self.hit(event.x,event.y)
        self.root.configure(cursor="xterm" if self.over and self.over[0]=="pill" and self.mode()=="idle"
                            else "hand2" if self.over and self.over[0]!="sheet" else "arrow")
        if self.over and self.over[0]=="item":
            if not self.row_on.goal:
                self.row.snap(self.over[1])
            self.row.goal = self.over[1]

    def leave(self,_):
        self.over = self.pointer = None

    def focus(self,event):
        if event.widget is self.root:
            self.focused,self.typed = True,time.monotonic()

    def blur(self,event):
        if event.widget is self.root:
            self.focused = False
            self.close_menu()

    def open_ended(self):
        """A running request that still takes more words, or a microphone that is on. Typing works during both."""
        return hasattr(self.app.turn,"hear") or self.listening and self.app.voice.recorder is not None and not self.app.active

    def key(self,event):
        if event.widget is not self.root or self.app.active and not self.open_ended():
            return None
        text,i = self.line.get(),self.caret
        lo,hi = sorted((self.caret,self.mark))
        ctrl,shift = bool(event.state&4) and not event.state&0x20000,bool(event.state&1)
        name = event.keysym
        self.typed = time.monotonic()
        def word(step):
            j = i
            while 0<=j+min(step,0)<len(text) and text[j+min(step,0)]==" ":
                j += step
            while 0<=j+min(step,0)<len(text) and text[j+min(step,0)]!=" ":
                j += step
            return j
        if name=="Return":
            self.submit()
        elif name in ("Left","Right","Home","End"):
            step = -1 if name=="Left" else 1
            if name in ("Home","End"):
                self.caret = 0 if name=="Home" else len(text)
            elif ctrl:
                self.caret = word(step)
            elif lo!=hi and not shift:
                self.caret = lo if step<0 else hi
            else:
                self.caret = max(0,min(len(text),i+step))
            if not shift:
                self.mark = self.caret
        elif name in ("BackSpace","Delete"):
            if lo==hi:
                step = -1 if name=="BackSpace" else 1
                lo,hi = sorted((i,word(step) if ctrl else max(0,min(len(text),i+step))))
            self.edit(text[:lo]+text[hi:],lo)
        elif ctrl and name.lower()=="a":
            self.mark,self.caret = 0,len(text)
        elif ctrl and name.lower() in ("c","x"):
            if lo!=hi:
                self.root.clipboard_clear()
                self.root.clipboard_append(text[lo:hi])
                if name.lower()=="x":
                    self.edit(text[:lo]+text[hi:],lo)
        elif ctrl and name.lower()=="v":
            try:
                new = " ".join(self.root.clipboard_get().split())
            except tk.TclError:
                new = ""
            new = new[:1200-len(text)+hi-lo]
            self.edit(text[:lo]+new+text[hi:],lo+len(new))
        elif not ctrl and event.char and event.char.isprintable() and len(text)<1200:
            self.edit(text[:lo]+event.char+text[hi:],lo+len(event.char))
        else:
            return None
        return "break"

    # ---- drawing --------------------------------------------------------------

    def warm(self,ring,blooms):
        """Render the idle rotation off the UI thread, so the first turn is smooth."""
        # Coarse steps first, so there is something close to show at once.
        for i in sorted(range(TURN),key=lambda i:(i%8!=0,i%4!=0,i)):
            if self.dead or ring is not self.ring:
                return
            if i not in blooms:
                blooms[i] = ring.frame(i/TURN)
            time.sleep(.004)

    def circle(self,index):
        """The nearest ready rotation. Never render one in the middle of an animation."""
        if not self.blooms:
            self.blooms[0] = self.ring.frame(0)
        if index in self.blooms:
            return self.blooms[index]
        ready = list(self.blooms)
        return self.blooms[min(ready,key=lambda i:min(abs(i-index),TURN-abs(i-index)))]

    def words(self,text,font,color):
        key = "text",text,font is self.bold,color
        if key not in self.cache:
            if len(self.cache)>160:
                self.cache.clear()
            mask = Image.new("L",(max(1,math.ceil(font.getlength(text))+2),self.px(26)))
            ImageDraw.Draw(mask).text((0,mask.height/2),text,font=font,fill=255,anchor="lm")
            layer = Image.new("RGBA",mask.size,color)
            layer.putalpha(mask)
            self.cache[key] = layer
        return self.cache[key]

    def icon(self,name,color,size):
        key = "icon",name,color,size
        if key not in self.cache:
            n = self.px(24)*4
            mask = Image.new("L",(n,n))
            ImageDraw.Draw(mask).text((n/2,n/2),ICONS.get(name,name),font=self.icon_font,fill=255,anchor="mm")
            mask = mask.resize((size,size),Image.Resampling.LANCZOS)
            layer = Image.new("RGBA",mask.size,color)
            layer.putalpha(mask)
            self.cache[key] = layer
        return self.cache[key]

    def disc(self,size,color):
        key = "disc",size,color
        if key not in self.cache:
            mask = Image.new("L",(size*4,size*4))
            ImageDraw.Draw(mask).ellipse((0,0,size*4-1,size*4-1),fill=255)
            layer = Image.new("RGBA",(size,size),color)
            layer.putalpha(mask.resize((size,size),Image.Resampling.LANCZOS))
            self.cache[key] = layer
        return self.cache[key]

    @staticmethod
    def stamp(canvas,layer,x,y,alpha=1.):
        if alpha<=.01:
            return
        if alpha<.99:
            layer = layer.copy()
            layer.putalpha(layer.getchannel("A").point(lambda v:round(v*alpha)))
        x,y = round(x),round(y)
        a,b = max(0,-x),max(0,-y)
        r,d = min(layer.width,canvas.width-x),min(layer.height,canvas.height-y)
        if r>a and d>b:
            canvas.alpha_composite(layer,(x+a,y+b),(a,b,r,d))

    def targets(self,mode):
        """Point every spring at the state it should be moving to."""
        text = self.line.get()
        if mode=="idle" or self.listening and not text:
            self.adding = False
        elif text and self.open_ended():
            self.adding = True
        held = self.drag and self.drag[2] and self.drag[2][0]!="pill"
        if self.pointer:
            self.over = self.hit(*self.pointer)
        wide = mode=="idle" and (self.focused or bool(text) or self.menu_open)
        if held:
            pass  # A pressed button must not slide out from under the finger.
        elif self.adding:
            self.width.goal = OPEN
        elif mode=="listening":
            self.width.goal = OPEN if self.app.voice.text else 300
        elif mode=="working":
            self.width.goal = max(200,self.bold.getlength(self.status())/self.scale+96)+(76 if self.listening else 0)
        else:
            self.width.goal = OPEN if wide else SMALL
        visible = {"idle":{"send" if text.strip() else "mic","more","close"}}.get(mode,{"stop"})
        if mode=="listening" and not self.app.active and not self.adding:
            visible = {"stop","more"}   # Nothing is running, so the menu stays in reach.
        for name,button in self.buttons.items():
            button.shown.goal = float(name in visible)
            button.hover.goal = float(self.over==("button",name))
        self.drop.goal = float(self.menu_open)
        self.row_on.goal = float(bool(self.menu_open and self.over and self.over[0]=="item"))
        if not (self.drag and self.drag[3]):
            self.x.goal = self.rest(self.anchor,self.width.x)
            # The pill edge must not lag behind its own width near a dock.
            if self.anchor!=1 and abs(self.x.goal-self.x.x)<self.px(12):
                self.x.snap(self.x.goal)
        if not self.drag:
            self.bloom.goal = 1.07 if self.over and self.over[0]=="circle" else 1.

    def status(self):
        if self.note:
            return self.note
        turn = self.app.turn
        stage = getattr(turn,"stage","")
        return (WORDS.get(stage,stage) or "Thinking")+"…"

    def frame(self,dt):
        mode = self.mode()
        if self.tucked and self.y.x<-100 and not self.listening:
            return False,False              # Out of sight, so nothing to paint.
        self.targets(mode)
        springs = [self.width,self.x,self.y,self.drop,self.row,self.row_on,self.bloom,
                   self.hearing,self.away,
                   *[s for b in self.buttons.values() for s in b.springs]]
        self.hearing.goal = float(self.listening)
        self.listen(dt)
        for spring in springs:
            spring.step(dt)
        now = time.monotonic()
        p = self.px
        # Paint only the rows in use. The menu area costs nothing while closed.
        deep = self.drop_box()[3] if self.drop.x>.01 else self.pill_box()[3]
        canvas = Image.new("RGBA",(self.W,min(self.H,round(deep)+p(PAD))))
        left,top,right,bottom = self.pill_box()
        nudge = 0
        if now-self.shake<.4:
            t = (now-self.shake)/.4
            nudge = p(7)*math.sin(t*math.pi*5)*(1-t)
        if self.drop.x>.01:
            self.draw_drop(canvas)
        pad = p(PAD)
        size = round(right-left)+2*pad
        if self.body is None or self.body.width!=size:
            self.body = nine(self.pill,pad+p(PILL_H)//2+1,size,self.pill.height)
        pill = self.body
        self.stamp(canvas,pill,left-pad+nudge,top-pad)
        middle = (top+bottom)/2
        inside = left+p(20)+nudge
        if mode=="idle" or self.adding:
            self.draw_field(canvas,inside,middle,right-p(114 if mode=="idle" else 60))
        elif mode=="working":
            self.draw_shimmer(canvas,inside,middle,now)
            if self.listening and right-left>p(250):
                # The microphone is still on, so its lights stay in view.
                self.draw_wave(canvas,right-p(116),middle,right-p(52),dt)
        else:
            heard = self.app.voice.text
            edge = right-p(52 if self.app.active else 90)
            if heard:
                self.draw_heard(canvas,inside,middle,edge-p(82),heard)
            self.draw_wave(canvas,edge-p(72) if heard else inside,middle,edge,dt)
        for name,button in self.buttons.items():
            self.draw_button(canvas,name,button,nudge)
        self.draw_circle(canvas,mode,now,dt)
        self.surface.upload(canvas)
        self.surface.move(self.x.x-self.W/2,self.top+self.y.x*self.scale,min(1,max(0,1+self.y.x/60)))
        self.frames += 1
        flying = bool(self.app.overlay.last) or now-self.splash[0]<1.5
        away = self.watch(dt)
        # The microphone can be on all day. While the room is quiet it only needs a gentle pace.
        lit = mode=="working" or mode=="listening" and (self.app.voice.talking or self.loud>.02 or not self.app.voice.recorder)
        return (flying or any(s.busy for s in springs) or lit or away or now-self.shake<.45 or bool(self.drag),
                self.focused or self.listening)

    def draw_field(self,canvas,x,middle,limit):
        text = self.line.get()
        span = max(1,round(limit-x))
        box = Image.new("RGBA",(span,self.px(26)))
        if text:
            at = self.font.getlength(text[:self.caret])
            full = self.font.getlength(text)
            self.scroll = max(0,min(self.scroll,max(0,full-span+self.px(6))))
            if at-self.scroll>span-self.px(6):
                self.scroll = at-span+self.px(6)
            elif at<self.scroll:
                self.scroll = max(0,at-self.px(20))
            lo,hi = sorted((self.caret,self.mark))
            if lo!=hi:
                a = max(0,self.font.getlength(text[:lo])-self.scroll)
                b = min(span,self.font.getlength(text[:hi])-self.scroll)
                ImageDraw.Draw(box).rounded_rectangle((a,self.px(2),b,self.px(23)),self.px(3),fill="#3a4152")
            self.stamp(box,self.words(text,self.font,INK),-self.scroll,0)
        else:
            at = self.scroll = 0
            ready = self.app.session.ready
            fresh = self.done and time.monotonic()-self.settled<2.2
            hint = "Add something…" if self.adding else "Done" if fresh else "Ask me anything…" if ready else "Click here to sign in"
            self.stamp(box,self.words(hint,self.font,"#8f9bb3"),0,0)
        if self.focused:
            age = time.monotonic()-self.typed
            glow = 1 if age<.5 else .5+.5*math.cos((age-.5)*math.pi*1.8)
            caret = Image.new("RGBA",(max(1,self.px(1.6)),self.px(19)),"#b9c4dc")
            self.stamp(box,caret,min(at-self.scroll,span-self.px(2)),self.px(4),glow)
        if self.scroll>1:
            # Scrolled text fades out at the left instead of being sliced.
            soft = min(span,self.px(18))
            fade = Image.new("L",box.size,255)
            fade.paste(Image.linear_gradient("L").rotate(90).resize((soft,box.height)),(0,0))
            box.putalpha(ImageChops.multiply(box.getchannel("A"),fade))
        self.stamp(canvas,box,x,middle-self.px(13))

    def draw_shimmer(self,canvas,x,middle,now):
        base = self.words(self.status(),self.bold,"#8391ad")
        lit = self.words(self.status(),self.bold,"#ffffff")
        band = self.px(90)
        ramp = Image.new("L",(base.width,1))
        at = (now%1.5)/1.5*(base.width+2*band)-band
        for i in range(base.width):
            d = abs(i-at)/band
            if d<1:
                ramp.putpixel((i,0),round(255*(.5+.5*math.cos(d*math.pi))))
        self.stamp(canvas,Image.composite(lit,base,ramp.resize(base.size)),x,middle-self.px(13))

    def draw_heard(self,canvas,x,middle,limit,text):
        """What has been understood so far, newest words always in view."""
        text = text[-90:]
        layer = self.words(text,self.font,INK)
        span = max(1,round(limit-x))
        over = max(0,layer.width-span)
        piece = layer.crop((over,0,over+min(span,layer.width),layer.height))
        if over:
            soft = min(piece.width,self.px(28))
            fade = Image.new("L",piece.size,255)
            fade.paste(Image.linear_gradient("L").rotate(90).resize((soft,piece.height)),(0,0))
            piece.putalpha(ImageChops.multiply(piece.getchannel("A"),fade))
        self.stamp(canvas,piece,x,middle-self.px(13))

    def listen(self,dt):
        """Keep the last second and a half of loudness, so sound can be seen travelling."""
        live = self.app.voice.level() if self.app.voice.recorder else 0.
        if not live and not self.hearing.goal and self.loud<.004:
            return
        self.beat += dt*60
        for _ in range(min(12,int(self.beat))):
            # Quick to jump, slower to fall.
            self.loud += (live-self.loud)*(.42 if live>self.loud else .13)
            self.past = [self.loud,*self.past[:-1]]
        self.beat %= 1

    def draw_wave(self,canvas,x,middle,limit,dt):
        """A grid of small lights. New sound starts in the middle and runs outwards."""
        cell,rows = max(4,self.px(4.4)),7
        n = max(9,int((limit-x)/cell))
        n -= 1-n%2
        w,h = n*cell,rows*cell
        key = "lights",n
        if key not in self.cache:
            q = 8
            dot = Image.new("L",(cell*q,cell*q))
            r = cell*q*.36
            ImageDraw.Draw(dot).ellipse((cell*q/2-r,cell*q/2-r,cell*q/2+r,cell*q/2+r),fill=255)
            dot = dot.resize((cell,cell),Image.Resampling.LANCZOS)
            grid = Image.new("L",(w,h))
            for i in range(n*rows):
                grid.paste(dot,(i%n*cell,i//n*cell))
            colors = Image.new("RGB",(n,1))
            for i in range(n):
                colors.putpixel((i,0),mark.blend(i/(n-1)))
            self.cache[key] = grid,colors.resize((w,h),Image.Resampling.BILINEAR)
        grid,colors = self.cache[key]
        now,mid = time.monotonic(),n//2
        shine = [0]*(n*rows)
        for i in range(n):
            far = abs(i-mid)
            edge = 1-(far/(mid+1))**2.6
            loud = self.past[min(89,round(far*1.35))]
            # Neighbouring columns differ, the way a real voice does.
            tall = 4.1*loud**.8*edge*(.62+.38*math.sin(far*1.15+now*2.4)*math.cos(far*.43-now*1.7))
            calm = .5+.5*math.sin(now*3-far*.32)
            for r in range(rows):
                off = abs(r-rows//2)
                on = max(0.,min(1.,tall-off+.6))
                rest = (.36+.3*calm)*(.35+.65*edge) if not off else .085*edge
                shine[r*n+i] = round(255*max(rest,on))
        level = Image.new("L",(n,rows))
        level.putdata(shine)
        lights = colors.convert("RGBA")
        lights.putalpha(ImageChops.multiply(level.resize((w,h),Image.Resampling.NEAREST),grid))
        # The loud ones turn nearly white and light up the space around them.
        hot = Image.new("RGBA",(w,h),(255,255,255,0))
        hot.putalpha(ImageChops.multiply(level.point(lambda v:max(0,v-150)*.45).resize((w,h),Image.Resampling.BICUBIC),grid))
        haze = colors.convert("RGBA")
        haze.putalpha(level.point(lambda v:max(0,v-90)*.22).resize((w,h),Image.Resampling.BICUBIC))
        haze.alpha_composite(lights)
        haze.alpha_composite(hot)
        self.stamp(canvas,haze,x+((limit-x)-w)/2,middle-h/2)

    def draw_button(self,canvas,name,button,nudge):
        shown = max(0,min(1,button.shown.x))
        if shown<.02:
            return
        x,y = self.slot(button)
        size = (.6+.4*button.shown.x)*(1+.06*button.hover.x-.13*button.press.x)
        ring = max(2,round(self.px(32)*size/2)*2)
        fill,sign = {"send":SEND,"stop":STOP}.get(name,(None,"#c3cde0"))
        if fill:
            self.stamp(canvas,self.disc(ring,fill),x-ring/2+nudge,y-ring/2,shown)
            self.stamp(canvas,self.disc(ring,"#ffffff"),x-ring/2+nudge,y-ring/2,shown*.16*button.hover.x)
        else:
            self.stamp(canvas,self.disc(ring,"#9db7ea"),x-ring/2+nudge,y-ring/2,shown*(.2*button.hover.x+.1*button.press.x))
        glyph = max(2,round(self.px({"stop":19,"close":17}.get(name,24))*size/2)*2)
        self.stamp(canvas,self.icon(name,sign,glyph),x-glyph/2+nudge,y-glyph/2,shown)

    def draw_circle(self,canvas,mode,now,dt):
        """The circle. It is the dock: the pointer rests here and dives out to work."""
        out = bool(self.app.overlay.last)
        speed = {"listening":self.ring.pace[0],"working":self.ring.pace[1]}.get(mode,self.ring.calm)      # turns a second
        self.phase = (self.phase+dt*speed)%1
        glow = max(0.,1-(now-self.pulse)/1.2)
        if mode=="listening":
            glow = .75
        elif mode=="working":
            glow = .35+.35*math.sin(now*4)
        if out!=self.gone_out:
            self.gone_out = out
            self.away.goal = float(out)
            if out:
                self.splash = now,7.
                self.bloom.v -= 1.6             # a small recoil as it jumps
                self.lap = .1
        since,hard = now-self.splash[0],self.splash[1]
        # One quick lap as it leaves, then steady until it is back.
        self.lap = (self.lap+dt*(.6+(2.6*math.exp(-since*3.4) if out else 0)))%1
        size = self.bloom.x
        x,y = self.circle_at()
        k = self.scale
        halo = self.cache.get("halo")
        if halo is None:
            r = self.px(CIRCLE*1.5)//2*2
            soft = Image.radial_gradient("L").resize((r,r)).point(lambda v:round(max(0,150-v*1.2)))
            halo = Image.new("RGBA",(r,r),"#9c8cff")
            halo.putalpha(soft)
            self.cache["halo"] = halo
        self.stamp(canvas,halo,x-halo.width/2,y-halo.height/2,.08+.3*max(0,glow))
        grown = max(0,self.hearing.x)
        if grown>.02:
            self.stamp(canvas,self.rim.light,x-self.rim.n/2,y-self.rim.n/2,min(1,grown*(.12+.6*self.loud)))
        if hard<0 and since<.7:
            self.stamp(canvas,self.rim.light,x-self.rim.n/2,y-self.rim.n/2,.6*(1-since/.7)**2)
        self.stamp(canvas,self.pool,x-self.pool.width/2,y-self.pool.height/2)
        def kick(at):
            """The water jumps after the pointer, or dips under it, and the wave runs out to the sides."""
            if not 0<=since<1.5:
                return 0.
            far = abs(at-31)
            return hard*math.exp(-since*3.2-far/26)*math.cos(since*15-math.hypot(far,3)*.24)*min(1,since*14)
        art = None
        if self.ring.always or grown>.02 or self.loud>.01 or since<1.5:
            art = self.ring.live(self.phase,lambda age:self.past[min(89,int(age))]*min(1,grown),kick)
        if art is None:
            art = self.circle(int(self.phase*TURN)%TURN)
        n = max(2,round(art.width*size/2)*2)
        if n!=art.width:
            art = art.resize((n,n),Image.Resampling.BILINEAR)
        self.stamp(canvas,art,x-n/2,y-n/2)
        if self.away.x>.02:
            self.stamp(canvas,self.rim.run(self.lap),x-self.rim.n/2,y-self.rim.n/2,.75*min(1,self.away.x))
        if not out:
            # It stays docked while you talk, floating a little on your voice.
            bob = 3*self.loud*grown+kick(31)*.35
            self.float_at(canvas,self.parked,x-17*k+self.lean[0].x,y-17*k+self.lean[1].x-bob*k)

    def watch(self,dt):
        """The parked pointer leans a little towards the mouse, as if paying attention."""
        spot = wt.POINT()
        c.windll.user32.GetCursorPos(c.byref(spot))
        fx,fy = self.circle_at()
        dx,dy = spot.x-(self.x.x-self.W/2+fx),spot.y-(self.top+fy)
        far = math.hypot(dx,dy) or 1
        reach = 3.4*self.scale*(1-math.exp(-far/220))
        for spring,v in zip(self.lean,(dx,dy)):
            spring.goal = v/far*reach
            spring.step(dt)
        spot = self.lean[0].x,self.lean[1].x
        moved = math.dist(spot,self.leaned)>.02 or any(abs(s.goal-s.x)>.05 for s in self.lean)
        self.leaned = spot
        return moved

    def float_at(self,canvas,layer,x,y):
        """Draw between pixels. Whole-pixel steps are what made small movements look like blocks."""
        a,b = math.floor(x),math.floor(y)
        fx,fy = round((x-a)*8),round((y-b)*8)       # eighths of a pixel, so each is made once
        a,fx = (a+1,0) if fx==8 else (a,fx)
        b,fy = (b+1,0) if fy==8 else (b,fy)
        key = fx,fy
        if key not in self.between:
            room = Image.new("RGBA",(layer.width+1,layer.height+1))
            room.paste(layer)
            # Colour is weighed by its own opacity, or soft edges would turn dark.
            self.between[key] = room.convert("RGBa").transform(room.size,Image.Transform.AFFINE,(1,0,-fx/8,0,1,-fy/8),
                                                               Image.Resampling.BILINEAR).convert("RGBA") if fx or fy else room
        self.stamp(canvas,self.between[key],a,b)

    def draw_drop(self,canvas):
        a,b,r,d = self.drop_box()
        p,pad = self.px,self.px(PAD)
        alpha = max(0,min(1,self.drop.x*1.4-.2))
        sheet = nine(self.sheet,pad+p(19),round(r-a)+2*pad,max(round(d-b),p(40))+2*pad)
        self.stamp(canvas,sheet,a-pad,b-pad,alpha)
        lift = (1-self.drop.x)*p(10)
        if self.page=="help":
            for i,line in enumerate(HELP):
                y = b+p(13+28*i)-lift
                if y+p(26)<d:
                    quote = line.startswith("“")
                    self.stamp(canvas,self.words(line,self.font,"#eef2fb" if quote else "#a3adc2"),a+p(20),y,alpha)
            return
        if self.row_on.x>.01:
            glass = nine(self.glass,p(12),round(r-a)-p(16),p(ROW-4))
            self.stamp(canvas,glass,a+p(8),b+p(10)+self.row.x*p(ROW)-lift,self.row_on.x*alpha)
        for i,(label,icon,_) in enumerate(self.items):
            y = b+p(8)+(i+.5)*p(ROW)-lift
            if y+p(14)>d:
                break
            tone = "#dfe5f2"
            size = p(24)
            self.stamp(canvas,self.icon(icon,tone,size),a+p(20),y-size/2,alpha)
            self.stamp(canvas,self.words(label,self.font,tone),a+p(56),y-p(13),alpha)

    def loop(self):
        if self.dead:
            return
        now = time.perf_counter()
        dt,self.last = min(.05,now-self.last),now
        try:
            moving,lively = self.frame(dt)
            self.missed = 0
        except (OSError,ValueError,ZeroDivisionError,MemoryError) as exc:
            # The screen is locked or changing. Try again soon instead of freezing for good.
            moving,lively = False,False
            self.missed += 1
            if self.missed==1:
                note(exc)
        if moving!=self.fast:
            # One-millisecond timers only while something is actually moving.
            (self.timing.timeBeginPeriod if moving else self.timing.timeEndPeriod)(1)
            self.fast = moving
        spent = (time.perf_counter()-now)*1000
        if not self.dead:
            self.root.after(max(1,round(15-spent)) if moving else 33 if lively else 66,self.loop)

    def gone(self,event):
        if event.widget is self.root:
            self.dead = True
            if self.fast:
                self.timing.timeEndPeriod(1)
                self.fast = False
