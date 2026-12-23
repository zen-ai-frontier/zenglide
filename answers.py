"""Click-through, work-area-bounded answer card. The log retains full replies."""
import ctypes as c
import time
from ctypes import wintypes as wt
from PIL import Image, ImageDraw, ImageFont
from pointer import Layer


class Answers:
    def __init__(self,root,w,h,*,area=None,scale=None):
        self.root = root
        if area is None:
            rect = wt.RECT()
            area = (0,0,w,h)
            if c.windll.user32.SystemParametersInfoW(48,0,c.byref(rect),0):
                area = rect.left,rect.top,rect.right,rect.bottom
        self.area = area
        x,y,right,bottom = area
        self.scale = min(scale or root.winfo_fpixels("1i")/96,(right-x)/260,(bottom-y)/355)
        p = self.px
        self.layer = self.timer = None
        self.serial = 0
        self.visible = False
        self.width = min(right-x-p(24),p(400))
        self.height = p(320)
        self.limit = self.width-p(44)
        self.font = ImageFont.truetype("seguisb.ttf",p(17))
        self.small = ImageFont.truetype("segoeui.ttf",p(15))
        self.title = ImageFont.truetype("segoeui.ttf",p(12.5))

    def fit(self,area):
        if area[2]-area[0]>=self.width and area[3]-area[1]>=self.height:
            self.area = area

    def px(self,n):
        return round(n*self.scale)

    def lines(self,text,font=None,most=5):
        font = font or self.font
        pending = " ".join(text[:1200].split())
        lines = []
        while pending and len(lines)<most:
            lo,hi = 1,min(100,len(pending))
            while lo<hi:
                guess = (lo+hi+1)//2
                if font.getlength(pending[:guess])<=self.limit:
                    lo = guess
                else:
                    hi = guess-1
            if lo<len(pending) and pending[lo]!=" ":
                space = pending.rfind(" ",0,lo+1)
                if space>0:
                    lo = space
            lines.append(pending[:lo].rstrip())
            pending = pending[lo:].lstrip()
        if lines and (pending or len(text)>1200):
            last = lines[-1]
            while last and font.getlength(last+"…")>self.limit:
                last = last[:-1]
            lines[-1] = last.rstrip()+"…"
        return lines

    def render(self,text,heading):
        p = self.px
        # Short replies are big and bold. Longer ones step down a size instead of being cut.
        font,step = self.font,25
        lines = self.lines(text)
        if lines and lines[-1].endswith("…") and not text.rstrip().endswith("…"):
            font,step = self.small,23
            lines = self.lines(text,font,11)
        top = self.height-p(55+step*len(lines))
        im = Image.new("RGBA",(self.width,self.height))
        # Drawn four times larger, then reduced, so the corners and the hairline stay smooth.
        k,w,h = 4,self.width,self.height-top
        sheet = Image.new("RGBA",(w*k,h*k))
        ImageDraw.Draw(sheet).rounded_rectangle((k,k,(w-2)*k-1,(h-1)*k),p(16)*k,fill="#12151b",outline="#2b313d",width=k)
        im.alpha_composite(sheet.resize((w,h),Image.Resampling.BOX),(0,top))
        d = ImageDraw.Draw(im)
        d.text((p(20),top+p(12)),heading,font=self.title,fill="#7c879e")
        for i,line in enumerate(lines):
            d.text((p(20),top+p(36+step*i)),line,font=font,fill="#eef2fb")
        return im

    def position(self):
        _,_,right,bottom = self.area
        return right-self.width-self.px(12),bottom-self.height-self.px(16)

    def show(self,text,heading="Zenglide",*,pinned=False):
        self.clear()
        if self.layer is None:
            self.layer = Layer(self.root,self.width,self.height)
        im = self.render(text,heading)
        self.layer.upload(im)
        x,y = self.position()
        self.serial += 1
        self.visible = True
        self.slide(self.serial,time.perf_counter(),x,y,True)
        if not pinned:
            self.timer = self.root.after(max(12000,min(30000,len(text)*70)),self.clear)
        return im

    def clear(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.visible:
            self.visible = False
            self.serial += 1
            x,y = self.position()
            self.slide(self.serial,time.perf_counter(),x,y,False)

    def slide(self,serial,start,x,y,entering):
        """Rise and fade in, sink and fade out. A newer card always wins."""
        if serial!=self.serial:
            return
        t = min(1,(time.perf_counter()-start)/(.26 if entering else .16))
        k = 1-(1-t)**3 if entering else 1-t*t
        self.layer.show(x,y+self.px(22)*(1-k),k)
        if t<1:
            self.root.after(10,lambda:self.slide(serial,start,x,y,entering))
        elif not entering:
            self.layer.hide()

