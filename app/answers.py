"""Answers, each in a small box of its own. Drag it anywhere, push it into the side of the screen to dock it, or close it.

The next answer comes where the last box was left. A docked one waits as a small tab until it is wanted again.
"""
import ctypes as c
import math
from ctypes import wintypes as wt
import re
import time
import tkinter as tk
from PIL import Image,ImageChops,ImageDraw,ImageFont
import aloud
from faults import note
from mark import icons
import notes
from panel import INK,Panel,Spring,liquid,nine,slab
from pointer import Surface

WIDTH,VIEW,PAD,GAP = 312,330,18,14      # a box, the most it grows to, the room for its shadow, and the space to the screen's edge
TAB = 38
BARS = 66                               # the grey lines that stand for an answer on its way
MOST = 5                                # boxes at once, docked ones too
u = c.windll.user32
stamp = Panel.stamp


def wrap(text,font,limit):
    """(first letter, words) of each line. Nothing is ever left out."""
    lines,first,line = [],0,""
    for found in re.finditer(r"\S+",text):
        word,at = found[0],found.start()
        while font.getlength(word)>limit:           # an address, or a language without spaces
            if line:
                lines.append((first,line))
                line = ""
            cut = max(1,int(len(word)*limit/font.getlength(word)))
            while cut>1 and font.getlength(word[:cut])>limit:
                cut -= 1
            lines.append((at,word[:cut]))
            word,at = word[cut:],at+cut
        if line and (font.getlength(line+" "+word)>limit or "\n" in text[max(0,at-2):at]):
            lines.append((first,line))
            line = ""
        line,first = (line+" "+word,first) if line else (word,at)
    return lines+([(first,line)] if line else [])


class Box:
    def __init__(self,home):
        self.home = home
        p = home.px
        self.W,self.H = p(WIDTH+2*PAD),p(VIEW+2*PAD)
        win = self.win = tk.Toplevel(home.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost",True)
        win.configure(bg="black")
        win.geometry(f"{self.W}x{self.H}+-20000+-20000")         # made out of sight
        win.update_idletasks()
        hwnd = u.GetAncestor(win.winfo_id(),2)
        u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000080)    # Never takes the keyboard from the app in use.
        win.deiconify()
        win.update_idletasks()
        self.surface = Surface(win,self.W,self.H)
        self.hwnd = self.surface.hwnd
        u.SetWindowLongW(self.hwnd,-20,u.GetWindowLongW(self.hwnd,-20)|0x08000080)
        self.away()
        self.x,self.y = Spring(0,330,31),Spring(0,330,31)       # the box itself, without its shadow
        self.tall = Spring(80,380,36)
        self.show = Spring(0,300,30)
        self.fold = Spring(0,420,37)                            # 0: open. 1: a tab in the side of the screen
        self.roll = Spring(0,170,26)
        self.near = Spring(0,300,30)
        self.up = self.live = self.kept = self.over = self.loud = self.running = False
        self.side = 0                                           # the side it is docked in: -1 or 1
        self.spot = [1.,1.]
        self.text = self.heading = ""
        self.lines,self.big,self.shine,self.stay,self.wheel = [],False,0.,0.,None
        self.drag = self.drawn = None
        self.trail = None                                       # while the answer is still being worked out: what is being done
        for event,fn in (("<ButtonPress-1>",self.down),("<B1-Motion>",self.move),("<ButtonRelease-1>",self.release),
                         ("<MouseWheel>",self.scroll),("<Motion>",self.enter),("<Leave>",self.leave)):
            win.bind(event,fn)

    def away(self):
        """Out of sight. Windows won't paint a hidden window of this kind again, so it waits off the screen instead."""
        self.surface.move(-20000,-20000,0)

    # ---- what it says ---------------------------------------------------------------

    def say(self,text,heading,loud,stay,fresh):
        self.trail = None
        if fresh:
            self.shine,self.wheel,self.big = 0.,None,len(text)<130
            self.roll.snap(0)
        self.big = self.big and len(text)<130
        self.text,self.heading,self.loud = text,heading,loud
        self.lines = wrap(text,self.font,self.home.px(WIDTH-36))
        self.stay = time.monotonic()+stay
        self.tall.goal = float(self.size())
        if not self.up:
            self.tall.snap(self.tall.goal)
        self.run()

    @property
    def font(self):
        return self.home.large if self.big else self.home.font

    @property
    def step(self):
        return 24 if self.big else 21

    def size(self):
        if self.trail is not None:
            return 34+22*len(self.trail[-3:])+BARS
        return min(VIEW,34+self.step*max(1,len(self.lines))+14)

    # ---- where it is ------------------------------------------------------------------

    def place(self,spot=None):
        """The corner of the box for a spot from 0 to 1. It fits on any screen, and one at the bottom grows upwards."""
        a,b,r,d = self.home.area
        gap,(fx,fy) = self.home.px(GAP),spot or self.spot
        w,h = self.home.px(WIDTH),self.home.px(self.tall.goal)
        return a+gap+fx*max(0,r-a-w-2*gap),b+gap+fy*max(0,d-b-h-2*gap)

    def settle(self,snap=False):
        x,y = self.place()
        for spring,v in ((self.x,x),(self.y,y)):
            spring.goal = float(v)
            if snap:
                spring.snap(v)

    def rect(self):
        """What it covers on the screen now."""
        p,(a,_,r,_) = self.home.px,self.home.area
        if self.side:
            return (a if self.side<0 else r-p(TAB),self.y.x,a+p(TAB) if self.side<0 else r,self.y.x+p(TAB+16))
        return self.x.x,self.y.x,self.x.x+p(WIDTH),self.y.x+p(self.tall.x)

    def covers(self,x,y,room=0):
        a,b,r,d = self.rect()
        return self.up and a-room<=x<=r+room and b-room<=y<=d+room

    def aside(self,x,y):
        """Out of the way of a click that is about to land here. It keeps its place for next time."""
        room = self.home.px(10)
        if not self.covers(x,y,room):
            return
        a,b,_,d = self.home.area
        if self.side:
            self.y.snap(self.y.x+self.home.px(110) if self.y.x+self.home.px(180)<d else b+self.home.px(20))
        else:
            for spot in ((1-round(self.spot[0]),self.spot[1]),(self.spot[0],1-round(self.spot[1]))):
                self.x.snap(self.place(spot)[0])
                self.y.snap(self.place(spot)[1])
                if not self.covers(x,y,room):
                    break
        self.frame(0)

    # ---- opening and closing ------------------------------------------------------------

    def appear(self,spot):
        self.spot,self.side = list(spot),0
        self.fold.snap(0)
        self.settle(True)
        self.up = True
        self.show.snap(0)
        self.show.goal = 1.
        self.drawn = None
        self.frame(0)
        u.SetWindowPos(self.hwnd,c.c_void_p(-1),0,0,0,0,0x13)
        self.run()

    def close(self):
        self.show.goal = 0.
        self.live = self.kept = False
        self.run()

    def dock(self,side):
        self.side,self.live,self.kept = side,False,True
        self.fold.goal = 1.
        self.home.docked()
        self.run()

    def undock(self):
        a,b,r,d = self.home.area
        h = d-b-self.home.px(self.tall.goal)-2*self.home.px(GAP)
        self.spot = [0. if self.side<0 else 1.,max(0.,min(1.,(self.y.x-b)/max(1,h)))]
        self.side = 0
        self.fold.goal = 0.
        self.settle()
        self.run()

    # ---- the mouse ------------------------------------------------------------------------

    def on_close(self,event):
        p = self.home.px
        return not self.side and event.x>p(PAD+WIDTH-34) and event.y<p(PAD+32)

    def down(self,event):
        self.drag = [event.x_root,event.y_root,self.x.x,self.y.x,False,self.on_close(event)]

    def move(self,event):
        if not self.drag or self.drag[5]:
            return
        x,y,left,top,moved,_ = self.drag
        if not moved and abs(event.x_root-x)+abs(event.y_root-y)<5:
            return
        if self.side:               # Pulling at a tab takes the box out again.
            self.side = 0
            self.fold.goal = 0.
            left = self.drag[2] = event.x_root-self.home.px(WIDTH/2)
            x = self.drag[0] = event.x_root
        self.drag[4] = True
        b,d = self.home.area[1],self.home.area[3]
        self.x.snap(left+event.x_root-x)
        self.y.snap(max(b,min(d-self.home.px(40),top+event.y_root-y)))
        self.run()

    def release(self,event):
        if not self.drag:
            return
        moved,closing = self.drag[4:]
        self.drag = None
        if closing:
            if self.on_close(event):
                self.home.dismiss(self)
            return
        if not moved:
            if self.side:
                self.undock()
            return
        a,b,r,d = self.home.area
        push,w = self.home.px(22),self.home.px(WIDTH)
        if self.x.x<a-push or self.x.x+w>r+push:
            self.dock(-1 if self.x.x<a-push else 1)
            return
        gap = self.home.px(GAP)
        h = self.home.px(self.tall.goal)
        self.spot = [max(0.,min(1.,(v-lo-gap)/max(1,hi-lo-size-2*gap))) for v,lo,hi,size in ((self.x.x,a,r,w),(self.y.x,b,d,h))]
        self.stay = float("inf")        # Somebody who puts it somewhere wants to keep it.
        if self.live:
            self.home.remember(self.spot)
        self.settle()
        self.run()

    def scroll(self,event):
        if not self.side:
            self.wheel = max(0.,(self.roll.goal if self.wheel is None else self.wheel)-event.delta/60)
            self.stay = max(self.stay,time.monotonic()+8)
            self.run()

    def enter(self,event):
        self.over = True
        self.win.configure(cursor="hand2" if self.side or self.on_close(event) else "fleur")
        self.run()

    def leave(self,_):
        self.over = False
        self.run()

    # ---- drawing ------------------------------------------------------------------------------

    def run(self):
        if not self.running and not self.home.dead:
            self.running = True
            self.last = time.perf_counter()
            self.win.after(1,self.loop)

    def loop(self):
        if self.home.dead:
            return
        now = time.perf_counter()
        dt,self.last = min(.05,now-self.last),now
        try:
            busy = self.frame(dt)
        except (OSError,ValueError,MemoryError) as exc:
            note(exc)
            busy = False
        if not self.up:
            self.running = False
            return
        self.win.after(max(1,round(15-(time.perf_counter()-now)*1000)) if busy or self.drag else 90,self.loop)

    def follow(self,dt):
        """Light up what has been said and keep it in view. True while that is going on."""
        now,n = time.monotonic(),len(self.text)
        if self.trail is not None:
            self.stay = now+4
            return True
        busy = self.live and self.loud and aloud.speaking.is_set()
        if busy:
            self.shine += (max(self.shine,min(n,aloud.spot() or 0.))-self.shine)*min(1,dt*11)
        elif self.home.lively:
            self.shine = min(n,self.shine+dt*max(110,n/1.3))
        else:
            self.shine = float(n)
        if busy or self.over or self.drag or self.live and self.home.writing():
            self.stay = max(self.stay,now+(3.5 if busy else 2.5))
        room = (self.size()-48)/self.step
        far = max(0.,len(self.lines)-room)
        if self.wheel is not None:
            self.wheel = min(self.wheel,far)
            self.roll.goal = float(self.wheel)
        elif busy:
            line = next((i for i in range(len(self.lines)-1,-1,-1) if self.lines[i][0]<=self.shine),0)
            self.roll.goal = float(min(far,max(0,line-room+3)))
        if now>self.stay and not self.kept and self.show.goal:
            self.close()
        return busy or self.shine<n-.5

    def frame(self,dt):
        telling = self.follow(dt)
        self.near.goal = float(self.over)
        if not self.side and not self.drag and self.tall.goal!=self.size():
            self.tall.goal = float(self.size())
        if not self.side and not self.drag:
            low = self.y.goal
            self.tall.goal = float(self.size())
            if self.stay!=float("inf") and abs(self.place()[1]-low)>.5 and self.tall.busy:
                self.y.goal = float(self.place()[1])
        springs = self.x,self.y,self.tall,self.show,self.fold,self.roll,self.near
        for spring in springs:
            if self.home.lively:
                spring.step(dt)
            else:
                spring.snap(spring.goal)
        if self.show.goal==0 and self.show.x<.02:
            self.up = False
            self.home.gone(self)
            self.away()
            return False
        p,(a,_,r,_) = self.home.px,self.home.area
        folded = self.fold.x>.5
        look = (folded,self.side,round(self.near.x,2),self.text,self.heading,round(self.shine,1),round(self.roll.x,2),p(self.tall.x),self.loud,
                self.trail and (tuple(self.trail[-3:]),round(time.monotonic()*20) if self.home.lively else 0))
        if look!=self.drawn:
            self.drawn = look
            self.surface.upload(self.tab() if folded else self.page())
        alpha = max(0,min(1,self.show.x))*min(1,abs(self.fold.x-.5)*2)
        if folded:
            x = a if self.side<0 else r-self.W
            self.surface.move(x,self.y.x-p(PAD),alpha)
        else:
            self.surface.move(self.x.x-p(PAD)+self.side*p(60)*self.fold.x,self.y.x-p(PAD)+(1-self.show.x)*p(14),alpha)
        return telling or any(s.busy for s in springs)

    def tab(self):
        """The box, put away in the side of the screen. It hangs on the edge the way the bar does."""
        p = self.home.px
        k = "tab",self.side,round(self.near.x*4)
        if k not in self.home.cache:
            wide,out,room = p(TAB+16),p(TAB-6+6*self.near.x),p(14)
            art = liquid(wide+2*room,p(TAB+PAD),(room,-p(16),room+wide,out),p(12),p(5),0,p(12))
            art = art.rotate(-90 if self.side>0 else 90,expand=True)
            sign = self.home.sign("\ue8bd","#a9f5d6" if self.near.x>.5 else "#c3cde0",p(17))
            x = out//2 if self.side<0 else art.width-out//2
            stamp(art,sign,x-sign.width/2,art.height/2-sign.height/2)
            self.home.cache[k] = art
        art = self.home.cache[k]
        im = Image.new("RGBA",(self.W,max(1,min(self.H,p(PAD)+art.height))))
        stamp(im,art,0 if self.side<0 else self.W-art.width,p(PAD)-p(14))
        return im

    def waiting(self,im,w,h,pad):
        """What is really being done, and the shape of the answer that is coming."""
        home,p,now = self.home,self.home.px,time.monotonic()
        beat = .5+.5*math.sin(now*5) if home.lively else 1.
        rows = self.trail[-3:]
        for i,text in enumerate(rows):
            y,last = p(34+22*i),i==len(rows)-1
            if y+p(24)>h:
                return
            if last:
                dot = home.sign("\uea3b","#86facc",p(8))
                stamp(im,dot,pad+p(23)-dot.width/2,pad+y+p(12)-dot.height/2,.35+.65*beat)
            else:
                stamp(im,home.sign("\ue73e","#86facc",p(11)),pad+p(18),pad+y+p(7),.8)
            stamp(im,home.words(home.fitting(text+("…" if last else ""),w-p(60)),home.little,"#e6ebf7" if last else "#8f9bb3"),pad+p(36),pad+y)
        top = 34+22*len(rows)+8
        for i,wide in enumerate((1.,.86,.55)):
            y = p(top+17*i)
            if y+p(10)>h-p(6):
                return
            n = round((w-p(36))*wide)
            key = "bar",n
            if key not in home.cache:
                mask = Image.new("L",(n*2,p(9)*2))
                ImageDraw.Draw(mask).rounded_rectangle((0,0,n*2-1,p(9)*2-1),p(9),fill=255)
                home.cache[key] = mask.resize((n,p(9)),Image.Resampling.LANCZOS)
            mask = home.cache[key]
            at = ((now*.8-i*.07)%1.5-.25)*(w-p(36)) if home.lively else -9e9
            ramp = Image.new("RGB",(24,1))
            ramp.putdata([tuple(round(a+(b-a)*max(0.,1-abs((x+.5)*n/24-at)/p(90))) for a,b in zip((36,42,54),(74,88,108))) for x in range(24)])
            bar = ramp.resize((n,p(9)),Image.Resampling.BILINEAR).convert("RGBA")
            bar.putalpha(mask)
            stamp(im,bar,pad+p(18),pad+y)

    def page(self):
        home,p = self.home,self.home.px
        w,h,pad = p(WIDTH),p(self.tall.x),p(PAD)
        im = nine(home.slab,pad+p(17),self.W,h+2*pad)
        im = im.copy() if im.height<=self.H else im.crop((0,0,self.W,self.H))
        stamp(im,home.words(home.fitting(self.heading,w-p(56)),home.little,"#8f9bb3"),pad+p(18),pad+p(6))
        cross = home.sign("\ue8bb","#c3cde0",p(10))
        stamp(im,cross,pad+w-p(18)-cross.width/2,pad+p(18)-cross.height/2,.45+.55*self.near.x)
        if self.trail is not None:
            self.waiting(im,w,h,pad)
            return im
        font,step = self.font,self.step
        view = Image.new("RGBA",(w,max(1,h-p(34)-p(10))))
        dim,edge = "#6f7b95" if self.loud else "#2c3342",p(30)
        for i,(first,line) in enumerate(self.lines):
            y = p(step*(i-self.roll.x))
            if y<-p(26) or y>view.height:
                continue
            lit = self.shine-first
            if lit<len(line):
                stamp(view,home.words(line,font,dim),p(18),y)
            if lit>0:
                bright = home.words(line,font,INK)
                if lit<len(line):
                    whole = int(lit)
                    at = font.getlength(line[:whole])+(lit-whole)*(font.getlength(line[:whole+1])-font.getlength(line[:whole]))
                    ramp = Image.new("L",(bright.width,1))
                    ramp.putdata([max(0,min(255,round(255*(at-x)/edge+128))) for x in range(bright.width)])
                    bright = bright.copy()
                    bright.putalpha(ImageChops.multiply(bright.getchannel("A"),ramp.resize(bright.size)))
                stamp(view,bright,p(18),y)
        room = (self.size()-48)/step
        if len(self.lines)>room+.05:
            # A long answer goes in and out softly at the edges.
            soft = min(p(20),view.height//2)
            fade,slope = Image.new("L",view.size,255),Image.linear_gradient("L").resize((view.width,soft))
            if self.roll.x>.05:
                fade.paste(slope,(0,0))
            if self.roll.x<len(self.lines)-room-.05:
                fade.paste(slope.transpose(Image.Transpose.FLIP_TOP_BOTTOM),(0,view.height-soft))
            view.putalpha(ImageChops.multiply(view.getchannel("A"),fade))
        stamp(im,view,pad,pad+p(34))
        return im


class Answers:
    def __init__(self,root,w,h,*,area=None,scale=None):
        self.root = root
        if area is None:
            rect = wt.RECT()
            area = (0,0,w,h)
            if u.SystemParametersInfoW(48,0,c.byref(rect),0):
                area = rect.left,rect.top,rect.right,rect.bottom
        self.area = area
        x,y,right,bottom = area
        self.scale = min(scale or root.winfo_fpixels("1i")/96,(right-x)/(WIDTH+2*GAP+8),(bottom-y)/(VIEW+2*GAP+8))
        p = self.px
        self.font = ImageFont.truetype("segoeui.ttf",p(14.5))
        self.large = ImageFont.truetype("seguisb.ttf",p(16.5))
        self.little = ImageFont.truetype("segoeui.ttf",p(12.5))
        self.icon_font = icons(p(16)*4)
        self.slab = slab(p(WIDTH),p(80),p(16),p(PAD),"#181c24","#12151b")
        self.cache = {}
        self.boxes = []
        self.unwanted = ""                      # an answer the user closed while it was still being written
        self.writing = lambda:False             # whether more of the answer is on its way
        moves = wt.BOOL(True)
        u.SystemParametersInfoW(0x1042,0,c.byref(moves),0)
        self.lively = bool(moves.value)
        self.dead = False
        if root is not None:
            root.bind("<Destroy>",self.end,add="+")

    def end(self,event):
        if event.widget is self.root:
            self.dead = True

    def px(self,n):
        return round(n*self.scale)

    def fit(self,area):
        """The screen changed. Every box finds its place on the new one."""
        if area[2]-area[0]>=self.px(WIDTH) and area[3]-area[1]>=self.px(120):
            self.area = area
            for box in self.boxes:
                if box.up:
                    if box.side:
                        box.y.snap(max(area[1],min(area[3]-self.px(80),box.y.x)))
                    else:
                        box.settle(True)
                    box.run()

    # ---- pictures of words, made once -------------------------------------------------------------

    def words(self,text,font,color):
        key = text,id(font),color
        if key not in self.cache:
            if len(self.cache)>240:
                self.cache.clear()
            mask = Image.new("L",(max(1,round(font.getlength(text)+2.5)),self.px(26)))
            ImageDraw.Draw(mask).text((0,mask.height/2),text,font=font,fill=255,anchor="lm")
            layer = Image.new("RGBA",mask.size,color)
            layer.putalpha(mask)
            self.cache[key] = layer
        return self.cache[key]

    def sign(self,glyph,color,size):
        key = "sign",glyph,color,size
        if key not in self.cache:
            n = self.px(16)*4
            mask = Image.new("L",(n,n))
            ImageDraw.Draw(mask).text((n/2,n/2),glyph,font=self.icon_font,fill=255,anchor="mm")
            layer = Image.new("RGBA",(size,size),color)
            layer.putalpha(mask.resize((size,size),Image.Resampling.LANCZOS))
            self.cache[key] = layer
        return self.cache[key]

    def fitting(self,text,limit):
        if self.little.getlength(text)<=limit:
            return text
        while text and self.little.getlength(text+"…")>limit:
            text = text[:-1]
        return text.rstrip()+"…"

    # ---- for the rest of the app ------------------------------------------------------------------

    @property
    def live(self):
        return next((b for b in self.boxes if b.live and b.up),None)

    @property
    def visible(self):
        return self.live is not None

    def show(self,text,heading="Zenglide",*,pinned=False):
        return self.put(text,heading,False,float("inf") if pinned else max(9,min(30,len(text)*.07)),True)

    def reply(self,text,heard="",loud=False):
        """An answer. The same one may come again, longer each time."""
        box = self.live
        fresh = not box or box.trail is not None or box.heading!=(heard or "Zenglide") or not text.startswith(box.text[:max(1,int(box.shine))])
        self.put(text,heard or "Zenglide",loud,max(9,min(45,len(text)*.07)),fresh)

    def work(self,heading,trail):
        """The answer's place, there at once, with what is being done to get it."""
        box = self.live
        if self.unwanted or box and box.trail is None:
            return
        if not box:
            self.put("",heading,False,60,True)
            box = self.live
        if box and trail!=box.trail:
            fresh = box.trail is None
            box.trail,box.heading = list(trail),heading
            box.tall.goal = float(box.size())
            if fresh:
                box.tall.snap(box.tall.goal)
                box.settle(True)
            box.run()

    def rest(self):
        """The work ended without an answer in words, so its place is not needed."""
        box = self.live
        if box and box.trail is not None:
            box.close()

    def put(self,text,heading,loud,stay,fresh):
        box = self.live
        if box is None:
            box = next((b for b in self.boxes if not b.up),None)
            if box is None:
                if len(self.boxes)>=MOST:
                    box = min(self.boxes,key=lambda b:b.stay if not b.side else -1)
                else:
                    box = Box(self)
                    self.boxes.append(box)
            box.up,box.live,box.kept = False,True,False
            box.say(text,heading,loud,stay,True)
            box.appear(self.free(box))
        else:
            box.say(text,heading,loud,stay if box.stay!=float("inf") else box.stay,fresh)
        return box

    def free(self,box):
        """The place the user likes, or next to a box that is already there."""
        home = notes.load()["box"]
        a,b,r,d = self.area
        others = [o.rect() for o in self.boxes if o is not box and o.up and o.show.goal]
        h,w = self.px(box.tall.goal),self.px(WIDTH)
        for fy in (home[1],*(i/8 for i in (range(8,-1,-1) if home[1]>.5 else range(9)))):
            x,y = box.place((home[0],fy))
            if not any(x<r2 and x+w>a2 and y<d2+self.px(8) and y+h+self.px(8)>b2 for a2,b2,r2,d2 in others):
                return home[0],fy
        return home

    def remember(self,spot):
        try:
            notes.save(box=[round(v,4) for v in spot])
        except OSError as exc:
            note(exc)

    def docked(self):
        """Two tabs never sit on top of each other."""
        for side in (-1,1):
            tabs = sorted((b for b in self.boxes if b.up and b.side==side),key=lambda b:b.y.goal)
            low = self.area[1]+self.px(GAP)
            for box in tabs:
                box.y.goal = max(low,min(box.y.goal,self.area[3]-self.px(TAB+30)))
                low = box.y.goal+self.px(TAB+24)
                box.run()

    def gone(self,box):
        box.live = box.kept = False
        box.side = 0

    def dismiss(self,box):
        """The user closed it."""
        if box.live:
            self.unwanted = box.text or "\0"        # closed while it was being worked out: the answer itself still comes
            aloud.hush()
        box.close()

    def waved(self,text):
        """True for more of an answer that the user has already closed."""
        return bool(self.unwanted) and text.startswith(self.unwanted[:max(12,len(self.unwanted)//2)])

    def avoid(self,x,y):
        for box in self.boxes:
            box.aside(x,y)

    def clear(self):
        """The current answer goes. The ones the user put away stay."""
        box = self.live
        if box:
            self.unwanted = box.text or "\0"
            box.close()
