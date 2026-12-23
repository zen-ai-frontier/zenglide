"""Small per-pixel-alpha, input-transparent Windows pointer."""
import ctypes as c
from ctypes import wintypes as w
from PIL import Image, ImageDraw, ImageFilter
from mark import COLORS, blend
import math
import threading
import time

u,g = c.windll.user32,c.windll.gdi32
P = c.c_void_p


def artwork(scale):
    """The pointer: a night-black glider with a thin edge of aurora. Its tip is the exact spot, at 6,5 of 36."""
    k = 8
    n = round(36*scale)
    m = n*k/36
    size = n*k,n*k
    def at(back,side):
        """Back from the tip, and out to one side."""
        return (7.8+(back-side)*.7071)*m,(6.8+(back+side)*.7071)*m
    # Straight edges and a sharp notch. Growing the shape rounds only its three outer corners.
    line = [at(0,0),at(21.4,8.6),at(15.6,0),at(21.4,-8.6)]
    def glider(grow):
        mask = Image.new("L",size)
        d = ImageDraw.Draw(mask)
        d.polygon(line,255)
        r = grow*m
        d.line(line+line[:2],255,width=round(2*r),joint="curve")
        for x,y in line:
            d.ellipse((x-r,y-r,x+r,y+r),255)
        return mask
    whole = glider(2.3)
    out = Image.new("RGBA",size)
    shadow = Image.new("RGBA",size,(14,8,34,0))
    shadow.putalpha(whole.filter(ImageFilter.GaussianBlur(m*1.7)).point(lambda x:x*.5))
    out.alpha_composite(shadow,(0,round(m*1.4)))
    def colors(stops):
        ramp = Image.new("RGB",(48,48))
        for y in range(48):
            for x in range(48):
                ramp.putpixel((x,y),blend(min(1,max(0,((x+y)*.75-13)/31)),stops))
        return ramp.resize(size,Image.Resampling.BICUBIC)
    out.paste(colors(COLORS),(0,0),whole)
    out.paste(colors(((44,40,66),(20,19,30),(10,10,16))),(0,0),glider(1.1))
    return out.resize((n,n),Image.Resampling.LANCZOS)


class Layer:
    def __init__(self,root,width,height):
        self.size = w.SIZE(width,height)
        self.hwnd = self.window(root)
        if not self.hwnd:
            raise c.WinError()
        self.dc = g.CreateCompatibleDC(0)
        header = (c.c_int*10)(40,width,-height,0x200001,0,width*height*4,0,0,0,0)
        bits = P()
        self.bmp = g.CreateDIBSection(self.dc,c.byref(header),0,c.byref(bits),0,0)
        if not self.bmp or not bits.value:
            raise c.WinError()
        self.old = g.SelectObject(self.dc,self.bmp)
        self.bits = bits
        self.filled = 0
        root.bind("<Destroy>",lambda e:self.close() if e.widget is root else None,add="+")

    def window(self,_):
        return u.CreateWindowExW(0x080800A8,"STATIC","",0x80000000,0,0,self.size.cx,self.size.cy,0,0,0,None)

    def upload(self,image):
        """Copy pixels in. A shorter image fills the top rows and leaves the rest clear."""
        if image.width!=self.size.cx or image.height>self.size.cy:
            raise ValueError("Layer dimensions changed")
        data = image.convert("RGBa").tobytes("raw","BGRa")
        c.memmove(self.bits,data,len(data))
        if self.filled>len(data):
            c.memset(self.bits.value+len(data),0,self.filled-len(data))
        self.filled = len(data)

    def show(self,x,y,alpha=1.):
        self.place(x,y,alpha)
        if not u.IsWindowVisible(self.hwnd):
            u.ShowWindow(self.hwnd,8)
        if not u.SetWindowPos(self.hwnd,c.c_void_p(-1),0,0,0,0,0x53):
            raise c.WinError()

    def place(self,x,y,alpha=1.):
        dst = w.POINT(round(x),round(y))
        blend = c.c_uint(0x01000000|round(255*max(0,min(1,alpha)))<<16)
        if not u.UpdateLayeredWindow(self.hwnd,0,c.byref(dst),c.byref(self.size),self.dc,
                                     c.byref(w.POINT()),0,c.byref(blend),2):
            raise c.WinError()

    def hide(self):
        u.ShowWindow(self.hwnd,0)

    def close(self):
        u.DestroyWindow(self.hwnd)
        g.SelectObject(self.dc,self.old)
        g.DeleteObject(self.bmp)
        g.DeleteDC(self.dc)



class Surface(Layer):
    """Draw a Tk toplevel with per-pixel alpha. Tk keeps its focus, mouse and key events."""
    def window(self,root):
        hwnd = u.GetAncestor(root.winfo_id(),2)
        style = u.GetWindowLongW(hwnd,-20)
        u.SetWindowLongW(hwnd,-20,style&~0x80000)
        u.SetWindowLongW(hwnd,-20,style|0x80088)
        return hwnd

    def move(self,x,y,alpha=1.):
        self.place(x,y,alpha)

    def close(self):
        # Tk destroys its own window.
        g.SelectObject(self.dc,self.old)
        g.DeleteObject(self.bmp)
        g.DeleteDC(self.dc)


class Spark(Layer):
    """One soft point of the light behind a flying pointer."""
    def __init__(self,root,n):
        self.n,self.on = n,False
        super().__init__(root,n,n)
        glow = Image.new("RGBA",(n,n),(176,232,226,0))
        glow.putalpha(Image.radial_gradient("L").resize((n,n)).point(lambda v:round(255*max(0,1-v/180)**1.5)))
        self.upload(glow)

    def ready(self,x,y):
        """Main thread only, like hide. Showing a window from the flying thread can lock both threads up."""
        self.on = True
        self.place(x-self.n/2,y-self.n/2,0)
        u.ShowWindow(self.hwnd,8)

    def glide(self,x,y,alpha):
        self.place(x-self.n/2,y-self.n/2,alpha)

    def hide(self):
        if self.on:
            self.on = False
            super().hide()


class Pointer(Layer):
    def __init__(self,root):
        self.scale = root.winfo_fpixels("1i")/96
        image = artwork(self.scale)
        super().__init__(root,*image.size)
        self.upload(image)

        self.trail = [Spark(root,round((15-1.6*i)*self.scale)) for i in range(5)]
        self.flight = None
        self.wake = threading.Event()
        self.thread = None
        self.dead = False
        self.lock = threading.Lock()

    def show(self,x,y):
        with self.lock:
            self.flight = None
            self.fade()
            super().show(x-6*self.scale,y-5*self.scale)

    def hide(self):
        with self.lock:
            self.flight = None
            self.fade()
            super().hide()

    def fade(self):
        for spark in self.trail:
            spark.hide()

    @staticmethod
    def seconds(a,b,x,y):
        """Quick for short hops, never slow for long ones."""
        return min(.36,.13+math.hypot(x-a,y-b)/5200)

    def fly(self,a,b,x,y,lift=0.):
        """Move along a soft arc on its own thread, in step with the display's refresh."""
        self.show(a,b)
        far = math.hypot(x-a,y-b)>60*self.scale
        if far:
            for spark in self.trail:
                spark.ready(a,b)
        self.flight = a,b,x,y,lift,time.perf_counter(),self.seconds(a,b,x,y)
        if self.thread is None:
            self.thread = threading.Thread(target=self.run,daemon=True)
            self.thread.start()
        self.wake.set()

    def run(self):
        flush = c.windll.dwmapi.DwmFlush
        while not self.dead:
            self.wake.wait()
            self.wake.clear()
            while not self.dead:
                if flush():
                    time.sleep(.008)
                with self.lock:
                    path = self.flight
                    if not path or self.dead:
                        break
                    a,b,x,y,lift,start,length = path
                    t = min(1,(time.perf_counter()-start)/length)
                    # Fast start, long soft landing.
                    def spot(t):
                        k = 1-(1-t)**3.2 if t<1 else 1
                        k = k*(1-.35*(1-t)**2)
                        return a+(x-a)*k,b+(y-b)*k-lift*math.sin(math.pi*k)
                    px,py = spot(t)
                    try:
                        for i,spark in enumerate(self.trail):
                            if spark.on:
                                back = t-(.035+.045*i)*min(1,.2/length)
                                sx,sy = spot(max(0,back))
                                # Behind the middle of the pointer. It fades as the pointer slows.
                                spark.glide(sx+8*self.scale,sy+8*self.scale,(.75-.13*i)*(1-t)**.5 if back>0 else 0)
                        self.place(px-6*self.scale,py-5*self.scale)
                    except OSError:
                        self.flight = None      # Locked screen. The next flight tries again.
                        break
                    if t>=1:
                        self.flight = None
                        break

    def close(self):
        with self.lock:
            self.dead = True
            self.flight = None
            self.wake.set()
            super().close()             # Each spark closes itself with the main window.


class Ripple(Layer):
    """A ring that blooms where the agent clicks."""
    FRAMES = 14
    def __init__(self,root):
        scale = root.winfo_fpixels("1i")/96
        self.n = n = round(64*scale)
        self.root = root
        super().__init__(root,n,n)
        self.art = []
        for i in range(self.FRAMES):
            t = i/(self.FRAMES-1)
            r = n*4*(.1+.36*(1-(1-t)**2))
            im = Image.new("RGBA",(n*4,n*4),(158,140,255,0))
            d = ImageDraw.Draw(im)
            alpha = round(255*(1-t)**1.4)
            box = (n*2-r,n*2-r,n*2+r,n*2+r)
            d.ellipse(box,fill=(158,140,255,alpha//4),outline=(176,160,255,alpha),width=round(10*scale*(1-t*.6)))
            self.art.append(im.resize((n,n),Image.Resampling.LANCZOS))
        self.serial = 0

    def play(self,x,y):
        self.serial += 1
        mine,start = self.serial,time.perf_counter()
        def step():
            if mine!=self.serial:
                return
            i = int((time.perf_counter()-start)/.36*self.FRAMES)
            if i>=self.FRAMES:
                self.hide()
                return
            self.upload(self.art[i])
            self.show(x-self.n/2,y-self.n/2)
            self.root.after(12,step)
        step()
