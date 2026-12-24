"""The top bar. One per-pixel-alpha surface, drawn every frame and driven by springs.

Tk supplies the window, focus and events. No Tk widget is visible: every pixel is
composed here, so edges, shadows and motion stay smooth at any display scale.
"""
import ctypes as c
import functools
from ctypes import wintypes as wt
import math
import re
import threading
import time
import tkinter as tk
from PIL import Image,ImageChops,ImageDraw,ImageFilter,ImageFont
import bar
import aloud
import mark
import habits
import hearing
import lips
import local
import notes
import past
import shortcut
import summon
import who
from collections import namedtuple
from mark import STEPS as TURN,blend,icons
from pointer import Surface,artwork
from faults import note
from summon import TOGGLE

INK = "#f4f7ff"
SEND,STOP = ("#e6ebf7","#12151b"),("#3b2a31","#ffb7ba")       # the disc and the sign on it
MUTED = "#b9c7df"
LIGHT = "#232731"

PICKED = "\ue73e"               # the sign of the choice that is on
REACH = 7                       # how far the bar and the screen's edge pull at each other
SLIM,TINY = 32,24               # docked: how high the bar is, and the circle inside it
HALF = 206                      # half as wide as what hangs under the bar
WIDTH,HEIGHT = 460,584          # surface, in DIP
PILL_TOP,PILL_H,PAD = 60,46,20  # pill box and shadow margin
CIRCLE = 62
LITTLE = 112                    # the same for the short menu under the slim bar
SMALL,OPEN = 268,412
ROW = 46
ICONS = {"mic":"\ue720","send":"\ue74a","stop":"\ue71a","more":"\ue712","close":"\ue8bb"}
WORDS = {"Checking":"Looking","Focusing":"Looking","Observing":"Looking","Thinking":"Thinking","Click":"Clicking",
         "Type":"Typing","Scroll Down":"Scrolling","Scroll Up":"Scrolling"}
HELP = (("Click the circle and talk","Or type here. Click again to turn the mic off","\ue720"),("Use {talk} from anywhere","{toggle} hides or shows Zenglide","\ue765"),
        ("Keep using your PC meanwhile","Esc or Stop ends a task","\ue7f4"))
TRY = ("Close every tab about shoes","Write 200 words about green tea","Tidy my Downloads folder")       # pressing one puts it in the bar


ASKS = {"matters":("Only when it matters","Before paying, sending, deleting, installing"),"every":("Before every step","Each click and everything it types"),
        "never":("Never","It gets on with it. Esc always stops it")}
WHEN = {"talk":("When you talk to it","You ask out loud, it answers out loud"),"always":("Always","Typed questions too"),"never":("Never","Answers are only shown")}
WAKE = {"":("Off","Click the circle or press the shortcut"),"name":("Say “Hey Zen”","The microphone stays on, only on this PC"),"clap":("Clap twice","The same, and it only knows claps"),"both":("Name or claps","Either one opens it")}
SPEAKERS = {"daniel":("Daniel","British, calm, like a butler"),"river":("River","Calm and clear"),"sarah":("Sarah","Soft and warm"),"george":("George","British and warm"),"brian":("Brian","Deep and slow"),
            "theo":("Theo","A man's voice. Free, on this PC"),"miles":("Miles","A deeper man's voice. Free, on this PC"),"nora":("Nora","A woman's voice. Free, on this PC"),"iris":("Iris","A higher woman's voice. Free, on this PC"),
            "windows":("Windows voice","Plain, but always there")}
Item = namedtuple("Item","label icon act value on stay sub",defaults=(None,None,False,None))     # on: a switch. stay: the menu stays open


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


def liquid(W,H,box,r,reach,neck=0,pad=20,top="#171b22",bottom="#101319"):
    """The bar, and the way it hangs on the screen's edge. Close to the edge the two flow together like a drop, with hollow
    shoulders, and further away it lets go. box is (left, top, right, bottom), and neck how wide it still hangs on."""
    up = 3*reach+4                      # the edge is drawn above the picture, so none of it shows
    a,b,x,low = [round(v) for v in box]
    # Only the corners and shoulders are worked out. Between them every row and column is the same, so one of each is drawn and pulled wide.
    far = 3*reach+round(1.5*pad)+2
    side = a+max(round(r),(x-a-neck+1)//2 if neck>2 else 0)+far
    wide,cut = W,W-2*side-1
    if cut>8 and a==W-x:
        W,x = W-cut,x-cut
        neck = max(0,neck-cut) if neck>2 else neck
    else:
        cut = 0
    head,foot = max(0,b)+round(r)+far,H-low+round(r)+far
    tall,skip = H,H-head-foot-1
    if skip>8:
        H,low = H-skip,low-skip
    else:
        skip = 0
    mask,rim,soft = edges(W,H,up,a,b,x,low,max(1,min(round(r),(low+skip-b)//2)),round(r),reach,neck,pad)
    if skip:
        mask,rim,soft = [pull(m,head,skip,False) for m in (mask,rim,soft)]
        H = tall
    out = Image.new("RGBA",(W,H),"#000000")
    out.putalpha(soft)
    shade = Image.linear_gradient("L").crop((0,0,1,256)).resize((1,H))
    body = Image.composite(Image.new("RGB",(1,H),bottom),Image.new("RGB",(1,H),top),shade).resize((W,H),Image.Resampling.NEAREST).convert("RGBA")
    body.putalpha(mask)
    out.alpha_composite(body)
    if cut:
        out,rim = pull(out,side,cut,True),pull(rim,side,cut,True)
    light = spread(*out.size).copy()
    light.putalpha(rim)
    out.alpha_composite(light)
    return out


@functools.lru_cache(12)
def spread(w,h):
    """The colours of the circle from left to right, a little paler, for the edge of the glass."""
    row = Image.new("RGB",(64,1))
    row.putdata([tuple(round(v+(255-v)*.25) for v in mark.blend(min(1,max(0,(i-10)/43)))) for i in range(64)])
    return row.resize((w,1),Image.Resampling.BICUBIC).resize((w,h)).convert("RGBA")


@functools.lru_cache(24)
def edges(W,H,up,a,b,x,low,r,high,reach,neck,pad):
    """The outline, its lit rim and its shadow. Kept, because a sheet that only gets longer has the same ones in every frame."""
    mask = Image.new("L",(W,H+up))
    d = ImageDraw.Draw(mask)
    d.rectangle((0,0,W,up-2),fill=255)
    d.rounded_rectangle((a,b+up,x-1,max(b+2,low)+up-1),r,fill=255)
    if neck>2:
        d.rectangle((round((a+x-neck)/2),0,round((a+x+neck)/2)-1,b+up+high),fill=255)
    # Softened and cut off again: that is what makes the hollow curves where two shapes meet.
    mask = mask.filter(ImageFilter.GaussianBlur(reach)).point(harden(reach)).crop((0,up,W,H+up))
    inner = ImageChops.darker(ImageChops.offset(mask,1,0),ImageChops.offset(mask,-1,0))
    inner = ImageChops.darker(inner,ImageChops.darker(ImageChops.offset(mask,0,-1),ImageChops.offset(mask,0,1)))
    inner.paste(mask.crop((0,0,W,1)),(0,0))
    rim = ImageChops.subtract(mask,inner).point(dim(.4))
    return mask,rim,ImageChops.offset(mask,0,round(pad*.24)).filter(ImageFilter.GaussianBlur(pad*.36)).point(dim(.4))


def pull(im,at,more,across):
    """Make a picture wider or taller by repeating one column or row."""
    w,h = im.size
    if across:
        out = Image.new(im.mode,(w+more,h))
        out.paste(im.crop((0,0,at,h)),(0,0))
        out.paste(im.crop((at,0,at+1,h)).resize((more+1,h),Image.Resampling.NEAREST),(at,0))
        out.paste(im.crop((at+1,0,w,h)),(at+more+1,0))
    else:
        out = Image.new(im.mode,(w,h+more))
        out.paste(im.crop((0,0,w,at)),(0,0))
        out.paste(im.crop((0,at,w,at+1)).resize((w,more+1),Image.Resampling.NEAREST),(0,at))
        out.paste(im.crop((0,at+1,w,h)),(0,at+more+1))
    return out


@functools.lru_cache(256)
def dim(by):
    """A table that makes every value that much weaker. Kept, because working one out for each frame is slow."""
    return [round(v*by) for v in range(256)]


@functools.lru_cache(64)
def harden(reach):
    return [max(0,min(255,round((v-128)*2.2*reach+128))) for v in range(256)]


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
        self.slight = False                     # The menu hangs small under the slim bar, which stays as it is
        self.wing = Spring(HALF,360,34)         # half the width of what hangs there
        self.page = "menu"
        self.pulse = 0
        self.phase = 0.
        self.typed = time.monotonic()
        self.last = time.perf_counter()
        self.drag = None
        self.over = self.pointer = None
        self.shake = 0
        moves = wt.BOOL(True)
        c.windll.user32.SystemParametersInfoW(0x1042,0,c.byref(moves),0)
        self.lively = bool(moves.value)         # Windows can be told to go without animations.
        self.dead = False
        self.frames = 0
        self.width = Spring(SMALL,360,30)
        self.x = Spring(self.rest(1,SMALL),300,30)
        self.y = Spring(-70,260,24)
        self.y.goal = 0
        self.drop = Spring(0,380,33)
        self.tall = Spring(0,420,36)            # how high the sheet is, which changes from page to page
        self.slide = Spring(0,300,30)           # a page on its way in: 1 from the right, -1 from the left
        self.squash = Spring(0,700,38)
        self.knobs = {}                         # the switches that are on their way over
        self.title,self.depth = "",0
        self.row = Spring(0,520,40)
        self.row_h = Spring(ROW,520,40)
        self.col,self.col_w = Spring(0,520,40),Spring(2*HALF,520,40)
        self.veil,self.opened = mark.Veil(),-9.
        self.row_on = Spring(0)
        self.bloom = Spring(.4,300,16)
        self.bloom.goal = 1
        self.buttons = {"mic":Button(2),"send":Button(2),"more":Button(1),"close":Button(0),"stop":Button(0)}
        self.items = self.main = [Item("Settings","\ue713",self.settings,stay=True),Item("What you can say","\ue8bd",self.help,stay=True),
                                  Item("History","\ue81c",app.history.show),Item("Hide","\ue70e",self.hide,TOGGLE),Item("Quit","\ue7e8",app.close)]
        self.asking = None                      # the question that is waiting for a yes or a no
        self.recording = False                  # the next keys become the shortcut
        self.remark = None                      # a line under the shortcut page
        self.tries = [Item(text,"\ue768",lambda t=text:app.tell(t)) for text in ("Find lo-fi on YouTube","Write a poem in Notepad","What is on my screen?")]

        self.font = ImageFont.truetype("segoeui.ttf",p(15))
        self.bold = ImageFont.truetype("seguisb.ttf",p(15))
        self.small = ImageFont.truetype("seguisb.ttf",p(13.5))
        self.tiny = ImageFont.truetype("segoeui.ttf",p(11.5))
        self.little = ImageFont.truetype("segoeui.ttf",p(12.5))
        self.large = ImageFont.truetype("seguisb.ttf",p(17.5))
        self.icon_font = icons(p(16)*4)
        self.cache = {}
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
        self.body = self.shape = None
        self.out = Spring(0,250,25)             # 0: slim, docked in the edge of the screen. 1: the whole bar
        self.nest = Spring(TINY/CIRCLE,300,26)  # the size of the resting pointer, which lands big and settles into its place
        self.pick = Spring(0,460,34)            # the light behind the choice that is on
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
        self.root.after(1500,self.prepare)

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

    def way(self,slim,full):
        """Something on its way from the slim bar to the whole one."""
        return slim+(full-slim)*self.out.x

    def pill_box(self):
        """Pill edges inside the surface, in pixels."""
        half,k = self.width.x*self.scale/2,self.scale
        return self.W/2-half,max(0,self.way(0,PILL_TOP))*k,self.W/2+half,self.way(SLIM,PILL_TOP+PILL_H)*k

    def circle_at(self):
        return self.way(self.pill_box()[0]+self.px(20),self.W/2),self.way(SLIM/2,PILL_TOP+10-CIRCLE/2)*self.scale

    def slot(self,button):
        _,top,right,bottom = self.pill_box()
        spare = max(0,min(1,1-self.buttons["close"].shown.x-self.buttons["stop"].shown.x))      # nobody sits at the end, so the rest move up
        return right-(self.way(19,24)+self.way(30,36)*max(0,button.slot-spare))*self.scale,(top+bottom)/2

    def wanted(self,mode):
        """Whether the whole bar is needed now. The rest of the time it stays slim and out of the way."""
        now = time.monotonic()
        if self.adding or self.line.get():
            return True
        if self.menu_open:
            return not self.slight
        if mode=="idle":
            return self.focused and now-self.typed<12
        voice = self.app.voice
        if self.listening and (voice.talking or voice.text):
            self.heard_at = now
        return mode=="listening" and now-self.heard_at<4

    heard_at = -99.
    art = None                  # (when, the lights as last drawn)

    def half(self):
        return LITTLE if self.slight and not self.title and self.page=="menu" else HALF

    def cells(self):
        """(left, top, width, height) of every choice. The first page has big tiles, the pages behind it have rows."""
        wide = 2*self.half()
        if self.title:
            return [(0,y,wide,tall) for y,tall in self.rows()]
        out,y,i = [],10,0
        while i<len(self.items):
            label = self.items[i].label
            if self.slight:
                out.append((8,y-3,wide-16,38))
                i,y = i+1,y+40
                continue
            n,tall = (3,98) if label=="Settings" else (2,46) if label=="Hide" else (1,56 if self.items[i].sub else ROW)
            each = (wide-20+8)/n
            out += [(10+each*j,y,each-8,tall) for j in range(min(n,len(self.items)-i))]
            i,y = i+n,y+tall+8
        return out

    def rows(self):
        """(top, height) of every row. Lower on a long list, higher when it says more."""
        if not self.title:
            return [(y,tall) for _,y,_,tall in self.cells()]
        out,y = [],8
        for item in self.items:
            tall = 56 if item.sub else 28 if len(self.items)>10 else ROW
            out.append((y,tall))
            y += tall
        return out

    def full(self):
        """How tall the open sheet should be."""
        if self.page=="ask":
            return self.ask_size()
        top,tall = self.rows()[-1]
        return top+tall+(8 if self.title else 10)

    def drop_height(self):
        return self.drop.x*self.tall.x

    def drop_box(self):
        left = self.W/2-self.px(self.wing.x)
        top = round(self.pill_box()[3])
        return left,top,self.W-left,top+self.px(max(0,self.drop_height()))

    def hit(self,x,y):
        if self.menu_open:
            a,b,r,d = self.drop_box()
            if a<=x<=r and b<=y<=d:
                if self.page=="menu":
                    at = (y-b)/self.scale
                    if not self.title:
                        side = (x-a)/self.scale
                        return next((("item",i) for i,(x1,y1,w,h) in enumerate(self.cells()) if x1-4<=side<x1+w+4 and y1-4<=at<y1+h+4),("sheet",0))
                    return ("item",next((i for i,(top,tall) in enumerate(self.rows()) if at<top+tall),len(self.items)-1))
                if self.page=="ask":
                    for i,(x1,y1,x2,y2) in enumerate(self.ask_spots()):
                        if x1<=x<=x2 and y1<=y<=y2:
                            return ("answer",i)
                return ("sheet",0)
        for name,button in self.buttons.items():
            bx,by = self.slot(button)
            if button.shown.goal and math.hypot(x-bx,y-by)<=self.px(17):
                return ("button",name)
        fx,fy = self.circle_at()
        if math.hypot(x-fx,y-fy)<=self.way(15,29)*self.scale:
            return ("circle",0)
        a,b,r,d = self.pill_box()
        return ("pill",0) if a<=x<=r and b<=y<=d else None

    def home(self,arrived):
        if arrived:
            self.nest.x,self.nest.v = 1.,0.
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
        self.app.overlay.answers.avoid(x,y)
        half,gap = self.px(max(self.width.x,CIRCLE))/2,self.px(10)
        if abs(x-self.x.x)>half+gap or y>self.top+self.pill_box()[3]+gap:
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
        self.typed = time.monotonic()
        self.root.focus_force()

    def voice(self):
        if self.recording:
            return
        self.close_menu()
        aloud.hush()
        app = self.app
        if app.voice.recorder:
            app.voice.stop()
        elif app.active and not hasattr(app.turn,"hear"):
            app.finish("Stopped")
        elif app.session.ready:
            self.tuck(False)
            self.heard_at = time.monotonic()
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
        if not self.line.get():
            self.typed = -99.           # Said and done, so the bar goes back to its place.

    def menu(self):
        if self.menu_open:
            self.close_menu()
        else:
            self.slight = self.out.goal<.5 and not self.line.get()     # Only the list comes. The bar stays as small as it was.
            self.start_page()
            self.menu_open = True
            self.opened = time.monotonic()
            self.grab()

    def prepare(self,i=0):
        """Draws the menu's signs ahead of time, one in a quiet moment, so it opens without a hitch."""
        if i<4*len(self.main) and not self.dead:
            n = i%len(self.main)
            size = max(2,round(self.px(40 if n<3 and i>=2*len(self.main) else 28)/2)*2)
            self.chip(self.main[n].icon,n/max(1,len(self.main)-1),size,i//len(self.main)%2==1)
            self.words(self.main[n].label,self.small,INK)
            self.root.after(40,lambda:self.prepare(i+1))

    def start_page(self):
        app,main = self.app,self.main
        if app.news:
            main = [main[0]._replace(value="New"),*main[1:]]
        top = [] if app.session.ready or app.way_in else [Item("Connect your AI","\ue945",app.connect,sub="Use a plan you already have, or a key")]
        self.turn("",0,[*top,*main[:3],*([] if shortcut.place().exists() else [Item("Add to Start menu","\ue710",self.pin)]),*main[3:]])

    def close_menu(self):
        if self.asking:
            return                      # Only an answer takes the question away.
        if self.menu_open and self.slight:
            self.typed = -99.           # Nobody was typing, so the bar has no reason to open now.
        self.menu_open = False
        self.record(False)

    # ---- settings ---------------------------------------------------------------

    def turn_to(self,title,back,items):
        """Another page of the menu, in the same place."""
        self.turn(title,1 if title=="Settings" else 2,[Item(title,"\ue72b",back,stay=True),*items])
        self.menu_open = True

    def turn(self,title,depth,items):
        """Deeper pages come in from the right and the way back from the left. The same page only shows what changed."""
        if self.menu_open and self.page=="menu" and title!=self.title and self.lively:
            self.slide.x,self.slide.v,self.slide.goal = (1. if depth>=self.depth else -1.),0.,0.
        if title!=self.title:
            self.knobs = {}
            self.row_on.snap(0)
        on = next((i for i,x in enumerate(items) if x.icon==PICKED),None)
        again = self.menu_open and self.page=="menu" and title==self.title
        self.items,self.title,self.depth,self.page = items,title,depth,"menu"
        if on is not None:
            self.pick.goal = float(self.rows()[on][0])
            if not again or not self.lively:
                self.pick.snap(self.pick.goal)      # It glides from one choice to the next, and is simply there on a new page.

    def settings(self):
        got,app = notes.load(),self.app
        self.record(False)
        name = app.session.service.name if app.session.ready else "Not connected"
        items = [Item("Your AI","\ue945",app.connect,"ChatGPT plan" if app.session.ready and app.session.service.id=="chatgpt" else str(name)),
                 Item("Claude and ChatGPT apps","\ue71b",self.others,"On" if app.way_in else "Off"),
                 Item("Voice","\ue720",self.voices,stay=True),
                 Item("Wake it by voice or clap","\ue767",self.waking,WAKE[got["wake"]][0],stay=True),
                 Item("Ask before","\ue8d7",self.asks,{"matters":"When it matters","every":"Every step","never":"Never"}[got["ask"]],stay=True),
                 Item("Shortcut","\ue765",self.keys,summon.pretty(got["shortcut"]),stay=True),
                 Item("Safety and privacy","\uea18",self.safety),
                 Item("More","\ue712",self.more,"New" if app.news else None,stay=True)]
        self.turn_to("Settings",self.start_page,items)

    def more(self):
        got,app = notes.load(),self.app
        self.turn_to("More",self.settings,[
            Item("Open with Windows","\ue7e8",self.login,on=shortcut.startup().exists(),stay=True),
            Item(f"Get Zenglide {app.news}","\ue896",self.get_news,"New") if app.news else
            Item("Check for updates","\ue895",self.updating,on=got["updates"],stay=True),
            Item("Do research in my browser","\ue774",self.watching,on=got["watch"],stay=True),
            Item("What it remembers","\ue70b",self.remembered,str(len(got["about"])+len(got["private"])+len(habits.lines())+len(past.load()["facts"])+len(past.load()["talks"]) or "Nothing yet")),
            Item("Set up again","\ue72c",app.guide)])

    def others(self):
        self.app.connect(False)
        self.app.account.apps()

    def safety(self):
        from safety import show
        show(self.app)

    def voices(self):
        """Everything about talking and being answered."""
        got = notes.load()
        self.turn_to("Voice",self.settings,[
            Item("You speak","\ue720",self.languages,dict(notes.LANGUAGES)[got["language"]],stay=True),
            Item("It hears you","\ue7f6",lambda:hearing.show(self.app),hearing.now(self.app)),
            Item("Who it listens to","\ue77b",self.people,"Only you" if who.on() else "Anyone",stay=True),
            Item("Answers out loud","\ue767",self.when_aloud,WHEN[got["aloud"]][0],stay=True),
            Item("Its voice","\ue8d6",self.speakers,SPEAKERS[self.speaker()][0],stay=True)])

    def people(self):
        def anyone():
            notes.save(mine=False)
            self.people()
        def forget():
            who.forget()
            self.people()
        items = [Item("Anyone","" if who.on() else PICKED,anyone,stay=True,sub="It stops when somebody speaks clearly"),
                 Item("Only me",PICKED if who.on() else "",self.app.know_me,sub="It stops for your voice and ignores others" if who.known() else "You read three lines, once")]
        if who.known():
            items += [Item("Learn my voice again","",lambda:self.app.know_me(True),sub="After a new microphone, or when it misses you"),Item("Forget my voice","",forget,stay=True)]
        self.turn_to("Who it listens to",self.voices,items)

    def waking(self):
        now = notes.load()["wake"]
        def pick(way):
            self.app.wake_by(way)
            self.waking()
        self.turn_to("Wake it by voice or clap",self.settings,[Item(title,PICKED if name==now else "",lambda n=name:pick(n),stay=True,sub=text) for name,(title,text) in WAKE.items()])

    def languages(self):
        now = notes.load()["language"]
        def pick(code):
            notes.save(language=code)
            self.app.voice.language = code
            self.app.voice.check()
            self.languages()
        self.turn_to("You speak",self.voices,[Item(name,PICKED if code==now else "",lambda c=code:pick(c),stay=True) for code,name in notes.LANGUAGES])

    def when_aloud(self):
        now = notes.load()["aloud"]
        def pick(name):
            notes.save(aloud=name)
            self.when_aloud()
        self.turn_to("Answers out loud",self.voices,[Item(title,PICKED if name==now else "",lambda n=name:pick(n),stay=True,sub=text) for name,(title,text) in WHEN.items()])

    def speaker(self):
        """The voice in use, which is not always the one that was picked: that one may need a service that isn't there."""
        got = self.app.mouth()
        return got[2] if got else "windows"

    def speakers(self):
        now,online = self.speaker(),self.app.session.mouth()
        def pick(name):
            notes.save(voice=name)
            self.speakers()
            aloud.say("Hi, this is how I sound.")
        def fetch():
            lips.get(self.app)
            self.speakers()
        items = []
        for name,(title,text) in SPEAKERS.items():
            if name in lips.VOICES:
                if not lips.ready():
                    if name=="theo" and lips.possible():
                        items.append(Item("Natural voices, free","",fetch,f"{round(100*lips.fetch.share)}%" if lips.fetch.busy else None,stay=True,sub=f"One download, {lips.SIZE}. They work without internet"))
                    continue
            elif name!="windows":
                if not online:
                    continue
                if online[0].id!="openrouter":
                    text = f"The closest one from {online[0].name}"
            items.append(Item(title,PICKED if name==now else "",lambda n=name:pick(n),stay=True,sub=text))
        self.turn_to("Its voice",self.voices,items)

    def ears(self):
        self.app.connect()
        self.app.account.paste(voice=True)

    def asks(self):
        now = notes.load()["ask"]
        def pick(name):
            notes.save(ask=name)
            self.asks()
        self.turn_to("Ask before",self.settings,[Item(title,PICKED if name==now else "",lambda n=name:pick(n),stay=True,sub=text) for name,(title,text) in ASKS.items()])

    def keys(self,wrong=None):
        got = notes.load()["shortcut"]
        items = [Item("Press the new keys now" if self.recording else "Use other keys","\ue765",lambda:self.record(not self.recording),
                      "Esc cancels" if self.recording else summon.pretty(got),stay=True)]
        if got!=notes.SHORTCUT and not self.recording:
            items.append(Item("Back to "+summon.pretty(notes.SHORTCUT),"\ue7a7",lambda:self.keys(self.app.rekey(notes.SHORTCUT)),stay=True))
        if wrong:
            first,_,rest = wrong.partition(". ")
            items.append(Item(first.rstrip("."),"\ue7ba",lambda:None,stay=True,sub=rest or "Try other keys"))
        self.turn_to("Shortcut for talking",self.settings,items)

    def record(self,on):
        """Let the next keys through to here, instead of to what they do now."""
        if on==self.recording:
            return
        self.recording = on
        if self.app.summon:
            self.app.summon.rest() if on else self.app.summon.use(notes.load()["shortcut"])
        if on:
            self.grab()
            self.keys()

    def recorded(self,event):
        if event.keysym in ("Control_L","Control_R","Shift_L","Shift_R","Alt_L","Alt_R","Win_L","Win_R"):
            return
        wrong = self.app.rekey(summon.spelled(event.keycode,summon.held()))
        if not wrong:
            self.recording = False
        self.keys(wrong)

    def login(self):
        try:
            shortcut.at_login(not shortcut.startup().exists())
        except (OSError,KeyError) as exc:
            note(exc)
            self.app.overlay.answers.show("Windows didn't allow that.")
        self.more()

    def watching(self):
        notes.save(watch=not notes.load()["watch"])
        self.more()

    def updating(self):
        notes.save(updates=not notes.load()["updates"])
        self.more()

    def get_news(self):
        from hands import browse
        import updates
        browse(updates.PAGE)

    def remembered(self):
        from memory import show
        show(self.app)

    # ---- a question ---------------------------------------------------------------

    def question(self,q):
        """Something is waiting for the user's yes. The bar opens and stays open until there is an answer."""
        self.record(False)
        self.slight = False
        self.asking = q
        self.page,self.menu_open = "ask",True
        self.drop.x = min(self.drop.x,.5)
        self.bloom.v += 5
        limit = self.px(2*HALF-44)
        lines,line = [],""
        for word in q.detail.split():
            while self.font.getlength(word)>limit:          # an address without a space in it
                cut = max(1,int(len(word)*limit/self.font.getlength(word))-1)
                lines += [line] if line else []
                lines.append(word[:cut])
                line,word = "",word[cut:]
            trial = (line+" "+word).strip()
            if self.font.getlength(trial)>limit:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        self.ask_lines = lines[:9]+(["…"] if len(lines)>9 else [])

    def answered(self):
        """It was answered, or the task ended."""
        if self.asking:
            self.asking = None
            self.menu_open = False

    def ask_size(self):
        return 46+22*len(getattr(self,"ask_lines",()))+74

    def ask_spots(self):
        a,b,r,_ = self.drop_box()
        p = self.px
        y,mid = b+p(self.ask_size()-60),(a+r)/2
        return (a+p(18),y,mid-p(5),y+p(42)),(mid+p(5),y,r-p(18),y+p(42))

    def answer(self,index):
        q = self.asking
        if q and q.reply is None and time.monotonic()-q.asked>.45:      # A click meant for what was there before does not count.
            q.reply = index==1

    def draw_ask(self,canvas,a,b,r,d,alpha,lift):
        p,q = self.px,self.asking
        if q:
            self.asked_title = q.title,q.strong
        title,strong = getattr(self,"asked_title",("",False))
        def put(layer,x,y):
            if y+layer.height<d+p(4):
                self.stamp(canvas,layer,x,y,alpha)
        put(self.words(title,self.large,INK),a+p(22),b+p(14)-lift)
        for i,line in enumerate(self.ask_lines):
            put(self.words(line,self.font,"#b6c0d4"),a+p(22),b+p(42+22*i)-lift)
        for i,(x1,y1,x2,y2) in enumerate(self.ask_spots()):
            over = self.over==("answer",i)
            fill,ink = (("#ffffff" if over else "#e6ebf7"),"#12151b") if i else (("#343b4b" if over else "#262c38"),"#eef2fb")
            key = "answer",i,over,round(x2-x1)
            if key not in self.cache:
                k = 4
                im = Image.new("RGBA",(round(x2-x1)*k,p(42)*k))
                ImageDraw.Draw(im).rounded_rectangle((0,0,im.width-1,im.height-1),p(21)*k,fill=fill)
                im = im.resize((round(x2-x1),p(42)),Image.Resampling.LANCZOS)
                ImageDraw.Draw(im).text((im.width/2,im.height/2),("Don't","Allow")[i],font=self.bold,fill=ink,anchor="mm")
                self.cache[key] = im
            put(self.cache[key],x1,y1-lift)

    def hide(self):
        self.tuck(True)
        self.app.overlay.answers.show("I'm still here. "+TOGGLE+" brings me back, or a click on my sign next to the clock.")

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
        self.slight = False
        self.turn("",0,self.tries)
        self.menu_open = True
        self.bloom.v += 7
        self.grab()
        self.app.overlay.answers.show("Click the circle and talk, or pick one of these to see it work.","You're ready",pinned=True)

    def help(self):
        words = {"talk":summon.pretty(notes.load()["shortcut"]),"toggle":TOGGLE}
        def say(text):
            self.close_menu()
            self.draft(text)
        self.turn_to("What you can say",self.start_page,[*(Item(a.format(**words),icon,lambda:None,stay=True,sub=b.format(**words)) for a,b,icon in HELP),
                                                         *(Item(f"“{text}”","\ue768",lambda t=text:say(t)) for text in TRY)])

    def escape(self,_=None):
        aloud.hush()
        if self.recording:
            self.record(False)
            self.keys()
        elif self.asking:
            self.app.finish("Stopped")
        elif self.menu_open:
            self.close_menu()
        elif self.app.overlay.answers.visible and not self.app.active:
            self.app.overlay.answers.clear()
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
        if not target or target[0] not in ("item","sheet","answer") and target!=("button","more"):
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
            if value>=len(self.items):
                return
            action = self.items[value][2]
            if not getattr(self.items[value],"stay",False):
                self.close_menu()
            self.root.after(90,action)
        elif kind=="answer":
            self.answer(value)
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

    def walk(self,name):
        """The menu by keyboard: arrows or Tab to move, Enter to choose."""
        at = self.over[1] if self.over and self.over[0]=="item" else None
        if name=="Return":
            if at is not None and at<len(self.items):
                item = self.items[at]
                if not item.stay:
                    self.close_menu()
                item.act()
            return
        cells = self.cells()
        if at is None or at>=len(cells):
            self.over = "item",0
            return
        x,y,w,h = cells[at]
        if name in ("Up","Down"):
            sign = 1 if name=="Down" else -1
            there = [(abs(b-y),abs(a+c/2-x-w/2),i) for i,(a,b,c,_) in enumerate(cells) if (b-y)*sign>0]
            self.over = "item",min(there)[2] if there else at
        else:
            self.over = "item",(at+(-1 if name=="Left" else 1))%len(cells)

    def key(self,event):
        if self.recording and event.widget is self.root:
            self.recorded(event)
            return "break"
        if event.widget is not self.root or self.app.active and not self.open_ended():
            return None
        if self.menu_open and self.page=="menu" and not self.line.get() and event.keysym in ("Up","Down","Left","Right","Tab","Return"):
            self.walk(event.keysym)
            return "break"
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
        key = "text",text,id(font),color
        if key not in self.cache:
            if len(self.cache)>500:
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
            layer.putalpha(layer.getchannel("A").point(dim(round(alpha*100)/100)))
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
        if not self.drag:
            self.out.goal = float(self.wanted(mode))        # Never while a finger is down: nothing may slide away from under it.
        big = self.out.goal>.5
        if big and self.menu_open:
            self.slight = False             # Typing or talking brought the whole bar, and the menu with it.
        self.wing.goal = float(self.half())
        if self.drop.x<.02 or not self.lively:
            self.wing.snap(self.wing.goal)
        held = self.drag and self.drag[2] and self.drag[2][0]!="pill"
        if self.pointer:
            self.over = self.hit(*self.pointer)
        wide = mode=="idle" and (self.focused or bool(text) or self.menu_open)
        if held:
            pass  # A pressed button must not slide out from under the finger.
        elif self.adding:
            self.width.goal = OPEN
        elif mode=="listening":
            self.width.goal = 190 if not big else OPEN if self.app.voice.text else 300
        elif mode=="working":
            self.width.goal = max(200 if big else 130,self.bold.getlength(self.status())/self.scale+(96 if big else 88))+(76 if self.listening else 0)
        elif not big:
            self.width.goal = self.font.getlength(self.hint())/self.scale+112
        else:
            self.width.goal = OPEN if wide else SMALL
        visible = {"idle":{"send" if text.strip() else "mic","more",*(("close",) if big else ())}}.get(mode,{"stop"})
        if mode=="listening" and not self.app.active and not self.adding:
            visible = {"stop","more"}   # Nothing is running, so the menu stays in reach.
        for name,button in self.buttons.items():
            button.shown.goal = float(name in visible)
            button.hover.goal = float(self.over==("button",name))
        self.drop.goal = float(self.menu_open)
        self.tall.goal = float(self.full())
        if self.drop.x<.02 or not self.lively:
            self.tall.snap(self.tall.goal)
            self.slide.snap(0)
        on = self.menu_open and self.over and self.over[0]=="item" and self.over[1]<len(self.items)
        if on:
            place = self.cells()[self.over[1]]
            for spring,v in zip((self.col,self.row,self.col_w,self.row_h),place):
                if not self.row_on.goal:
                    spring.snap(v)
                spring.goal = float(v)
        self.row_on.goal = float(bool(on))
        self.squash.goal = float(bool(self.drag and self.drag[2] and self.drag[2][0]=="item"))
        if not (self.drag and self.drag[3]):
            self.x.goal = self.rest(self.anchor,max(self.width.x,2*self.wing.goal*self.menu_open))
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
        springs = [self.width,self.x,self.y,self.wing,self.drop,self.tall,self.slide,self.squash,*self.knobs.values(),self.row,self.row_h,self.col,self.col_w,self.row_on,self.bloom,self.pick,self.out,self.nest,
                   self.hearing,self.away,
                   *[s for b in self.buttons.values() for s in b.springs]]
        self.hearing.goal = float(self.listening or aloud.speaking.is_set())
        self.listen(dt)
        self.nest.goal = self.way(TINY/CIRCLE,1)
        for spring in springs:
            spring.step(dt)
        now = time.monotonic()
        p = self.px
        # Paint only the rows in use. The menu area costs nothing while closed.
        deep = self.drop_box()[3] if self.drop.x>.01 else self.pill_box()[3]
        left,top,right,bottom = self.pill_box()
        canvas = Image.new("RGBA",(self.W,min(self.H,round(max(deep,bottom))+p(PAD))))
        nudge = 0
        if now-self.shake<.4:
            t = (now-self.shake)/.4
            nudge = p(7)*math.sin(t*math.pi*5)*(1-t)
        pad = p(PAD)
        open_ = max(0,min(1,self.drop.x*2.2))
        wide = round(right-left+max(0,p(2*self.wing.x)-(right-left))*open_*(2-open_))
        low = round(bottom if self.drop.x<=.01 else max(bottom,deep))
        out = self.out.x
        shape = wide//2*2,round(top-16*self.scale*max(0,1-out*1.3)),low,round(wide*max(0,1-out/.62)**1.6/2)*2
        if shape!=self.shape:
            wide,high,low,neck = self.shape = shape
            room = wide+2*pad+2*p(2*REACH)
            self.body = liquid(room,low+pad,((room-wide)/2,high,(room+wide)/2,low),(20 if low-high>=p(50) else self.way(15,23))*self.scale,p(REACH),neck,pad)
        canvas.paste(self.body,(round(self.W/2-self.body.width/2+nudge),0))        # Nothing is under it yet, so it needs no mixing.
        self.glow_edge(canvas,shape[0],low,nudge)
        if self.drop.x>.01:
            self.draw_drop(canvas)
        middle = (top+bottom)/2
        inside = left+self.way(38,20)*self.scale+nudge
        if mode=="idle" or self.adding:
            self.draw_field(canvas,inside,middle,right-(self.way(64,114) if mode=="idle" else 60)*self.scale)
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

    def hint(self):
        fresh = self.done and time.monotonic()-self.settled<2.2
        slim = self.out.goal<.5
        return "Add something…" if self.adding else "Done" if fresh else ("Ask" if slim else "Ask me anything…") if self.app.session.ready else "Sign in" if slim else "Click here to sign in"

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
            self.stamp(box,self.words(self.hint(),self.font,"#8f9bb3"),0,0)
        if self.focused and self.out.x>.3:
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

    def glow_edge(self,canvas,wide,low,nudge):
        """A thin line of light along the lower edge that follows the voice, yours or its own."""
        on = max(0.,min(1.,self.hearing.x))
        if on<.03:
            return
        n,h = max(8,round((wide-self.px(44))*(.35+.65*min(1,self.loud*1.6)))//2*2),max(2,self.px(2))
        key = "edge",n//8
        if key not in self.cache:
            strip = Image.new("RGBA",(n,h))
            for i in range(n):
                color = tuple(mark.blend(i/(n-1)))
                strip.paste((*color,round(255*math.sin(math.pi*(i+.5)/n)**.8)),(i,0,i+1,h))
            self.cache[key] = strip
        strip = self.cache[key]
        self.stamp(canvas,strip,self.W/2-strip.width/2+nudge,low-h,on*(.3+.7*min(1,self.loud*1.8)))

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
        live = max(self.app.voice.level() if self.app.voice.recorder else 0.,aloud.level())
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
        size = self.way(.84,1)*(.6+.4*button.shown.x)*(1+.06*button.hover.x-.13*button.press.x)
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
        whole = max(.3,self.way(TINY/CIRCLE,1))     # the circle shrinks into its place in the slim bar
        size = self.bloom.x*whole
        x,y = self.circle_at()
        def fit(layer):
            n = max(2,round(layer.width*whole/2)*2)
            return layer if whole>.985 else layer.resize((n,n),Image.Resampling.BILINEAR)
        def put(layer,alpha=1.):
            if alpha>.01:
                layer = fit(layer)
                self.stamp(canvas,layer,x-layer.width/2,y-layer.height/2,alpha)
        k = self.scale
        halo = self.cache.get("halo")
        if halo is None:
            r = self.px(CIRCLE*1.5)//2*2
            soft = Image.radial_gradient("L").resize((r,r)).point(lambda v:round(max(0,150-v*1.2)))
            halo = Image.new("RGBA",(r,r),"#9c8cff")
            halo.putalpha(soft)
            self.cache["halo"] = halo
        put(halo,.08+.3*max(0,glow))
        grown = max(0,self.hearing.x)
        if grown>.02:
            put(self.rim.light,min(1,grown*(.12+.6*self.loud)))
        if hard<0 and since<.7:
            put(self.rim.light,.6*(1-since/.7)**2)
        put(self.pool)
        def kick(at):
            """The water jumps after the pointer, or dips under it, and the wave runs out to the sides."""
            if not 0<=since<1.5:
                return 0.
            far = abs(at-31)
            return hard*math.exp(-since*3.2-far/26)*math.cos(since*15-math.hypot(far,3)*.24)*min(1,since*14)
        art = None
        if self.ring.always or grown>.02 or self.loud>.01 or since<1.5:
            # The lights drift slowly. Half as often is as smooth to the eye, and leaves the time to what is moving.
            if self.art is None or now-self.art[0]>.028:
                self.art = now,self.ring.live(self.phase,lambda age:self.past[min(89,int(age))]*min(1,grown),kick)
            art = self.art[1]
        if art is None:
            art = self.circle(int(self.phase*TURN)%TURN)
        n = max(2,round(art.width*size/2)*2)
        if n!=art.width:
            art = art.resize((n,n),Image.Resampling.BILINEAR)
        self.stamp(canvas,art,x-n/2,y-n/2)
        if self.away.x>.02:
            put(self.rim.run(self.lap),.75*min(1,self.away.x))
        if not out:
            # It stays docked while you talk, floating a little on your voice.
            bob = 3*self.loud*grown+kick(31)*.35
            at = max(.25,min(1.05,self.nest.x))
            n = max(4,round(self.parked.width*at/2)*2)
            art = self.parked
            if n!=art.width:
                key = "parked",n
                art = self.cache[key] = self.cache.get(key) or self.parked.resize((n,n),Image.Resampling.LANCZOS)
            f = n/self.parked.width
            self.float_at(canvas,art,x+(self.lean[0].x-17*k)*f,y+(self.lean[1].x-17*k-bob*k)*f)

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
        key = layer.width,fx,fy
        if key not in self.between:
            if len(self.between)>300:
                self.between.clear()
            room = Image.new("RGBA",(layer.width+1,layer.height+1))
            room.paste(layer)
            # Colour is weighed by its own opacity, or soft edges would turn dark.
            self.between[key] = room.convert("RGBa").transform(room.size,Image.Transform.AFFINE,(1,0,-fx/8,0,1,-fy/8),
                                                               Image.Resampling.BILINEAR).convert("RGBA") if fx or fy else room
        self.stamp(canvas,self.between[key],a,b)

    def draw_drop(self,canvas):
        a,b,r,d = self.drop_box()
        p = self.px
        alpha = max(0,min(1,self.drop.x*1.4-.2))
        lift = (1-self.drop.x)*p(10)
        if self.page=="ask":
            self.draw_ask(canvas,a,b,r,d,alpha,lift)
            return
        open_ = max(0,min(1,self.drop.x))*max(0,1-abs(self.slide.x))
        n = len(self.items)
        # The lights spill out of the bar as it opens and then hang there quietly.
        now = time.monotonic()
        tall = min(round(d-b),p(150))
        if tall>4:
            level = (.15+.4*math.exp(-(now-self.opened)*1.7))*alpha if self.lively else .15*alpha
            self.stamp(canvas,self.veil.frame(round(r-a)-2,tall,now/70%1,level),a+1,b)
        if not self.title:
            self.draw_tiles(canvas,a,b,d,open_,alpha)
            return
        on = next((i for i,x in enumerate(self.items) if x.icon==PICKED),None)
        if on is not None:
            tall = self.rows()[on][1]
            if b+p(self.pick.x+tall)<d+p(4):
                self.stamp(canvas,self.light(round(r-a)-p(16),p(tall-4)),a+p(8)+p(self.slide.x*26),b+p(self.pick.x+2),alpha*open_)
        if self.row_on.x>.01:
            glass = nine(self.glass,p(12),round(r-a)-p(16),p(self.row_h.x-4))
            self.stamp(canvas,glass,a+p(8),b+p(self.row.x+2),self.row_on.x*alpha*open_)
        for i,((label,icon,_,value,on,stay,sub),(top,tall)) in enumerate(zip(self.items,self.rows())):
            # Each row follows a moment after the one above it.
            t = max(0,min(1,open_*(1+.09*n)-.09*i))
            show = t*alpha
            y = b+p(top+tall/2+(1-t)*9)
            if y+p(tall/2-4)>d:
                break
            x = a+p(self.slide.x*26)
            hot = max(0,1-abs(self.row.x-top)/tall)*max(0,min(1,self.row_on.x))
            dense,head = tall<ROW,icon=="\ue72b"
            choice = icon in ("",PICKED) and on is None
            size = max(2,round(p(18 if dense or choice else 32)*(1-.1*self.squash.x*hot)/2)*2)
            middle = x+p(32)
            if not choice:
                tint = None if head else i/max(1,n-1)
                self.stamp(canvas,self.chip(icon,tint,size,False),middle-size/2,y-size/2,show*(1-hot))
                self.stamp(canvas,self.chip(icon,tint,size,True),middle-size/2,y-size/2,show*hot)
            left = x+p(24 if choice else 60)
            font = self.large if head else self.font if dense else self.bold
            right = r-p(20)
            if stay and on is None and not choice and not head and value!="Esc cancels" and self.title!="What you can say" and self.leads(label):
                arrow = self.icon("\ue76c","#8f9bb3",p(24)//4*2)
                self.stamp(canvas,arrow,right-arrow.width+p(3*hot),y-arrow.height/2,show*(.55+.45*hot))
                right -= p(18)
            if value:
                layer = self.badge(value) if value=="New" else self.words(value,self.little,"#a3adc2")
                right -= layer.width
                self.stamp(canvas,layer,right,y-layer.height/2,show)
                right -= p(8)
            if on is not None:
                knob = self.knobs.setdefault(label,Spring(float(on),420,32))
                knob.goal = float(on)
                self.stamp(canvas,self.switch(knob.x),right-p(38),y-p(11),show)
                right -= p(46)
            self.stamp(canvas,self.words(self.fit(label,font,right-left),font,INK if not choice or icon else "#b4bed1"),left,y-p(13 if not sub else 23),show)
            if sub:
                self.stamp(canvas,self.words(self.fit(sub,self.little,right-left),self.little,"#a3adc2"),left,y-p(3),show)

    def draw_tiles(self,canvas,a,b,d,open_,alpha):
        p,n = self.px,len(self.items)
        x0 = a+p(self.slide.x*26)
        places = self.cells()
        for i,(item,(x,y,w,h)) in enumerate(zip(self.items,places)):
            t = max(0,min(1,open_*(1+.11*n)-.11*i))     # one after the other, each growing into its place
            grow = .86+.14*t*(2-t)
            hot = max(0,1-abs(self.row.x-y)/h-abs(self.col.x-x)/w)*max(0,min(1,self.row_on.x))
            grow *= 1-.03*self.squash.x*hot
            wide,high = max(8,round(p(w)*grow)),max(8,round(p(h)*grow))
            mx,my = x0+p(x+w/2),b+p(y+h/2+(1-t)*10)
            if my+high/2>d:
                break
            show = t*alpha
            if not self.slight:
                self.stamp(canvas,self.tile(p(w),p(h),wide,high),mx-wide/2,my-high/2,show)
            if hot>.02:
                self.stamp(canvas,self.tile(p(w),p(h),wide,high,True),mx-wide/2,my-high/2,show*hot)
            tint = i/max(1,n-1)
            big = h>80
            size = max(2,round(p(40 if big else 28)*grow*(1+.05*hot)/2)*2)
            if big:
                cx,cy = mx,my-p(13)
            else:
                cx,cy = mx-wide/2+p(25),my
            self.stamp(canvas,self.chip(item.icon,tint,size,False),cx-size/2,cy-size/2,show*(1-hot))
            self.stamp(canvas,self.chip(item.icon,tint,size,True),cx-size/2,cy-size/2,show*hot)
            if item.value=="New":
                layer = self.badge("New")
                self.stamp(canvas,layer,mx+wide/2-layer.width-p(7),my-high/2+p(7),show)
            if big:
                layer = self.words(self.fit(item.label,self.small,wide-p(10)),self.small,INK)
                self.stamp(canvas,layer,mx-layer.width/2,my+p(19),show)
                continue
            left,right = cx+p(23),mx+wide/2-p(12)
            if item.value and item.value!="New":
                layer = self.words(item.value,self.tiny,"#a3adc2")
                if left+self.small.getlength(item.label)+p(8)+layer.width<right:
                    right -= layer.width
                    self.stamp(canvas,layer,right,my-layer.height/2,show)
                    right -= p(8)
            sub = item.sub and not self.slight
            self.stamp(canvas,self.words(self.fit(item.label,self.small,right-left),self.small,INK),left,my-p(21 if sub else 12),show)
            if sub:
                self.stamp(canvas,self.words(self.fit(item.sub,self.little,right-left),self.little,"#a3adc2"),left,my-p(1),show)

    def tile(self,w,h,wide,high,hot=False):
        """A pane of glass. The one under the mouse has the lights running along its edge."""
        key = "tile",w,h,hot
        if key not in self.cache:
            if hot:
                self.cache[key] = mark.chosen(w,h,self.px(14),max(1,round(1.3*self.scale)),(44,52,68),215)
            else:
                k = 4
                pane = Image.new("RGBA",(w*k,h*k),(222,232,255,0))
                ImageDraw.Draw(pane).rounded_rectangle((0,0,w*k-1,h*k-1),self.px(14)*k,fill=(222,232,255,17),outline=(222,232,255,34),width=k)
                self.cache[key] = pane.resize((w,h),Image.Resampling.LANCZOS)
        art = self.cache[key]
        return art if (wide,high)==art.size else art.resize((wide,high),Image.Resampling.BILINEAR)

    def leads(self,label):
        """Whether pressing it opens another page here."""
        return label in ("Settings","What you can say","Voice","Ask before","Shortcut","More","You speak","Answers out loud","Its voice","Who it listens to","Wake it by voice or clap")

    def fit(self,text,font,wide):
        """Never over the edge, in any language or with any key's name."""
        if font.getlength(text)<=wide:
            return text
        while text and font.getlength(text+"…")>wide:
            text = text[:-1]
        return text.rstrip()+"…"

    def chip(self,icon,tint,size,hot):
        """A sign on its own small tile, in the colours of the circle."""
        key = "chip",icon,tint,size,hot
        if key not in self.cache:
            k = 4
            n = size*k
            mask = Image.new("L",(n,n))
            ImageDraw.Draw(mask).rounded_rectangle((0,0,n-1,n-1),n*.31,fill=255)
            mask = mask.resize((size,size),Image.Resampling.LANCZOS)
            a,b = ((195,205,224),(195,205,224)) if tint is None else (blend(tint),blend(min(1,tint+.28)))
            slope = Image.linear_gradient("L").resize((size,size))
            tile = Image.composite(Image.new("RGB",(size,size),b),Image.new("RGB",(size,size),a),slope).convert("RGBA")
            tile.putalpha(mask if hot else mask.point(lambda v:round(v*.17)))
            glyph = self.icon(icon,"#12151b" if hot else "#%02x%02x%02x"%a,round(size*.72/2)*2)
            tile.alpha_composite(glyph,((size-glyph.width)//2,)*2)
            self.cache[key] = tile
        return self.cache[key]

    def light(self,w,h):
        """What lies behind the choice that is on: lit glass, with the colours of the circle running along its edge."""
        key = "light",w,h
        if key not in self.cache:
            self.cache[key] = mark.chosen(w,h,self.px(12),max(1,round(1.4*self.scale)))
        return self.cache[key]

    def badge(self,text):
        key = "badge",text
        if key not in self.cache:
            w,h = round(self.little.getlength(text))+self.px(16),self.px(20)
            im = Image.new("RGBA",(w*4,h*4))
            ImageDraw.Draw(im).rounded_rectangle((0,0,w*4-1,h*4-1),h*2,fill="#86facc")
            im = im.resize((w,h),Image.Resampling.LANCZOS)
            ImageDraw.Draw(im).text((w/2,h/2),text,font=self.little,fill="#12151b",anchor="mm")
            self.cache[key] = im
        return self.cache[key]

    def switch(self,t):
        """Anywhere between off and on, so it glides over."""
        t = round(max(0,min(1,t))*16)/16
        key = "switch",t
        if key not in self.cache:
            k = 4
            w,h = self.px(38),self.px(22)
            im = Image.new("RGBA",(w*k,h*k))
            d = ImageDraw.Draw(im)
            mix = lambda a,b:tuple(round(x+(y-x)*t) for x,y in zip(a,b))
            d.rounded_rectangle((0,0,w*k-1,h*k-1),h*k/2,fill=mix((58,65,82),(134,250,204)))
            n = h*k*.15
            x = n+(w*k-h*k)*t
            d.ellipse((x,n,x+h*k-2*n,h*k-n),fill=mix((214,222,238),(18,21,27)))
            self.cache[key] = im.resize((w,h),Image.Resampling.LANCZOS)
        return self.cache[key]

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
