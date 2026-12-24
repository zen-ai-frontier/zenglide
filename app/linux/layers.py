"""Pictures that float over everything, with soft edges, drawn by X itself."""
import ctypes as c
import weakref
import x
from x import D,L,P,X,EXT,I


def scan(image):
    return image.convert("RGBa").tobytes("raw","BGRa")


def put(win,depth,visual,image,gc):
    """Copy pixels straight into a window."""
    data = scan(image)
    keep = c.create_string_buffer(data,len(data))
    p = x.Picture(width=image.width,height=image.height,offset=0,format=2,data=c.addressof(keep),order=0,unit=32,bits=0,pad=32,depth=depth,line=image.width*4,pixel=32,
                  r=0xff0000,g=0xff00,b=0xff)
    X.XInitImage(c.byref(p))
    X.XPutImage(D,win,gc,c.byref(p),0,0,0,0,image.width,image.height)


x.sign(X,"XInitImage",I,P)


def outline(win,image,kind,least):
    """The part of a window that is there (0) or takes clicks (2): wherever the picture is not see-through."""
    mask = image.getchannel("A").point(lambda v:255*(v>least)).convert("1")
    bits = mask.tobytes("raw","1;R")
    m = X.XCreateBitmapFromData(D,win,bits,*mask.size)
    EXT.XShapeCombineMask(D,win,kind,0,0,m,0)
    X.XFreePixmap(D,m)


class Layer:
    """Clicks go straight through it."""
    def __init__(self,root,width,height):
        self.size = width,height
        self.image = None
        self.shown = False
        with x.lock:
            if not D:
                raise OSError("No screen")
            deep = x.deep()
            self.visual,self.depth = (deep,32) if deep else (None,24)
            s = x.Setting(override=1,border=0,pixel=0,events=0)
            mask = 1<<9|1<<3|1<<1|1<<11
            if deep:
                s.colormap = X.XCreateColormap(D,x.ROOT,deep,0)
                mask |= 1<<13
            self.hwnd = X.XCreateWindow(D,x.ROOT,0,0,width,height,0,self.depth,1,self.visual,mask,c.byref(s))
            EXT.XShapeCombineRectangles(D,self.hwnd,2,0,0,None,0,0,0)
            self.gc = X.XCreateGC(D,self.hwnd,0,None)
            self.at = None
        if root is not None:
            root.bind("<Destroy>",lambda e:self.close() if e.widget is root else None,add="+")

    def upload(self,image):
        """Copy pixels in. A shorter image fills the top rows and leaves the rest clear."""
        if image.width!=self.size[0] or image.height>self.size[1]:
            raise ValueError("Layer dimensions changed")
        if image.height<self.size[1]:
            whole = image.convert("RGBA").crop((0,0,*self.size))        # what lies outside comes out clear
        else:
            whole = image
        self.image = whole
        self.paint()

    def paint(self):
        if self.image is None or not self.hwnd:
            return
        with x.lock:
            if not x.clear():
                outline(self.hwnd,self.image,0,110)     # A desktop without see-through windows shows hard edges instead of black boxes.
            put(self.hwnd,self.depth,self.visual,self.image,self.gc)
            X.XFlush(D)

    def show(self,a,b,alpha=1.):
        self.place(a,b,alpha)
        self.reveal()

    def reveal(self):
        with x.lock:
            if not self.shown:
                self.shown = True
                X.XMapRaised(D,self.hwnd)
                self.paint()
            else:
                X.XRaiseWindow(D,self.hwnd)
            X.XFlush(D)

    def place(self,a,b,alpha=1.):
        with x.lock:
            if not self.hwnd:
                raise OSError("Gone")
            X.XMoveWindow(D,self.hwnd,round(a),round(b))
            v = L(round(0xffffffff*max(0,min(1,alpha))))
            if self.at!=v.value:
                self.at = v.value
                X.XChangeProperty(D,self.hwnd,x.atom("_NET_WM_WINDOW_OPACITY"),6,32,0,c.byref(v),1)
            X.XFlush(D)

    def hide(self):
        with x.lock:
            self.shown = False
            X.XUnmapWindow(D,self.hwnd)
            X.XFlush(D)

    def visible(self):
        a = x.attributes(self.hwnd)
        return bool(a and a.state==2)

    def close(self):
        with x.lock:
            if self.hwnd:
                X.XDestroyWindow(D,self.hwnd)
                X.XFreeGC(D,self.gc)
                X.XFlush(D)
                self.hwnd = 0


class Surface(Layer):
    """Draw a Tk toplevel with soft edges. Tk keeps its focus, mouse and key events."""
    all = weakref.WeakSet()             # the only windows of ours that take clicks
    def __init__(self,win,width,height):
        self.win,self.size = win,(width,height)
        self.image = self.spot = self.drawn = None
        self.shown = True
        win.configure(background="")
        win.update_idletasks()
        with x.lock:
            self.hwnd = win.winfo_id()
            X.XSync(D,0)
            a = x.attributes(self.hwnd)
            self.depth,self.visual = (a.depth,a.visual) if a else (24,None)
            self.gc = X.XCreateGC(D,self.hwnd,0,None)
        self.frame = int(win.wm_frame(),16) or self.hwnd
        self.all.add(self)
        win.bind("<Expose>",lambda _:self.paint(),add="+")

    def upload(self,image):
        super().upload(image)
        small = self.image.getchannel("A").reduce(4).tobytes()
        if small!=self.drawn:                   # Clicks next to the shape belong to the app below.
            self.drawn = small
            with x.lock:
                outline(self.frame,self.image,2,8)
                X.XFlush(D)

    def paint(self):
        if self.image is None:
            return
        with x.lock:
            if not x.clear() or self.depth!=32:
                outline(self.frame,self.image,0,110)
            put(self.hwnd,self.depth,self.visual,self.image,self.gc)
            X.XFlush(D)

    def move(self,a,b,alpha=1.):
        spot = round(a),round(b),round(alpha,2)
        if spot==self.spot:
            return
        if not self.spot or spot[:2]!=self.spot[:2]:
            self.win.geometry("%+d%+d"%spot[:2])
        if not self.spot or spot[2]!=self.spot[2]:
            self.win.attributes("-alpha",max(0,min(1,alpha)))
        self.spot = spot

    def solid(self,px,py):
        """A click there would land on us."""
        px,py = round(px),round(py)
        return self.image is not None and 0<=px<self.image.width and 0<=py<self.image.height and self.image.getpixel((px,py))[3]>8

    def close(self):
        pass                                    # Tk destroys its own window.
