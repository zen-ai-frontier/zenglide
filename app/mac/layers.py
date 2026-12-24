"""Pictures that float over everything, with soft edges, each in a small window of the Mac's own. Only the main thread may touch them."""
import weakref
from AppKit import NSApp,NSBackingStoreBuffered,NSColor,NSMakeRect,NSPanel,NSView,NSWindowCollectionBehaviorCanJoinAllSpaces,NSWindowCollectionBehaviorFullScreenAuxiliary,NSWindowCollectionBehaviorStationary
from Quartz import CALayer,CATransaction
import quartz

LEVEL = 25                      # above ordinary windows and the menu bar, below what the system itself puts on top


def swap(layer,image,size):
    """Show a picture at once, without the soft change the Mac would add by itself."""
    k = quartz.dots()
    CATransaction.begin()
    CATransaction.setDisableActions_(True)
    layer.setContentsScale_(k)
    layer.setFrame_(((0,0),(size[0]/k,size[1]/k)))
    layer.setContents_(quartz.drawn(image) if image is not None else None)
    CATransaction.commit()


class Layer:
    """Clicks go straight through it."""
    def __init__(self,root,width,height):
        self.size = width,height
        self.image = None
        k = quartz.dots()
        win = self.ns = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0,0,width/k,height/k),1<<7,NSBackingStoreBuffered,False)
        win.setReleasedWhenClosed_(False)
        win.setOpaque_(False)
        win.setBackgroundColor_(NSColor.clearColor())
        win.setHasShadow_(False)
        win.setIgnoresMouseEvents_(True)
        win.setHidesOnDeactivate_(False)
        win.setLevel_(LEVEL)
        win.setAnimationBehavior_(2)
        win.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces|NSWindowCollectionBehaviorStationary|NSWindowCollectionBehaviorFullScreenAuxiliary)
        view = NSView.alloc().initWithFrame_(((0,0),(width/k,height/k)))
        view.setWantsLayer_(True)
        win.setContentView_(view)
        self.layer = CALayer.layer()
        view.layer().addSublayer_(self.layer)
        if root is not None:
            root.bind("<Destroy>",lambda e:self.close() if e.widget is root else None,add="+")

    @property
    def hwnd(self):
        return self.ns.windowNumber() if self.ns is not None else 0

    def upload(self,image):
        """A shorter image fills the top rows and leaves the rest clear."""
        if image.width!=self.size[0] or image.height>self.size[1]:
            raise ValueError("Layer dimensions changed")
        self.image = image if image.height==self.size[1] else image.convert("RGBA").crop((0,0,*self.size))
        swap(self.layer,self.image,self.size)

    def show(self,x,y,alpha=1.):
        self.place(x,y,alpha)
        self.reveal()

    def reveal(self):
        """Without taking the keyboard."""
        self.ns.orderFrontRegardless()

    def place(self,x,y,alpha=1.):
        if self.ns is None:
            raise OSError("Gone")
        k = quartz.dots()
        self.ns.setFrameOrigin_((x/k,quartz.height()-(y+self.size[1])/k))
        self.ns.setAlphaValue_(max(0.,min(1.,alpha)))

    def hide(self):
        if self.ns is not None:
            self.ns.orderOut_(None)

    def visible(self):
        return bool(self.ns is not None and self.ns.isVisible())

    def close(self):
        ns,self.ns = self.ns,None
        if ns is not None:
            ns.orderOut_(None)
            ns.close()


def behind(win):
    """The Mac's own window of a Tk toplevel. Its title is how to find it."""
    win.update_idletasks()
    title,mark = win.title(),f"zenglide {id(win)}"
    win.title(mark)
    win.update_idletasks()
    try:
        return next((n for n in NSApp().windows() if str(n.title())==mark),None)
    finally:
        win.title(title)


class Surface(Layer):
    """Draw a Tk toplevel with soft edges. Tk keeps its focus, mouse and key events."""
    all = weakref.WeakSet()             # the only windows of ours that take clicks
    def __init__(self,win,width,height):
        self.win,self.size = win,(width,height)
        self.image = self.spot = None
        win.configure(background="systemTransparent")
        win.attributes("-transparent",True)
        self.ns = behind(win)
        if self.ns is None:
            raise OSError("No window to draw on")
        self.ns.setOpaque_(False)
        self.ns.setBackgroundColor_(NSColor.clearColor())
        self.ns.setHasShadow_(False)
        self.ns.setLevel_(LEVEL)
        self.ns.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces|NSWindowCollectionBehaviorFullScreenAuxiliary)
        view = self.ns.contentView()
        view.setWantsLayer_(True)
        self.layer = CALayer.layer()
        self.layer.setZPosition_(10)
        view.layer().addSublayer_(self.layer)
        self.all.add(self)

    def upload(self,image):
        super().upload(image)
        if self.ns.contentView().layer().isGeometryFlipped() or self.ns.contentView().isFlipped():
            return
        # The picture hangs from the top, whatever height Tk has given the window by now.
        k,high = quartz.dots(),self.ns.contentView().frame().size.height
        self.layer.setFrame_(((0,high-self.size[1]/k),(self.size[0]/k,self.size[1]/k)))

    def move(self,x,y,alpha=1.):
        spot = round(x),round(y),round(alpha,2)
        if spot==self.spot:
            return
        if not self.spot or spot[:2]!=self.spot[:2]:
            self.win.geometry("%+d%+d"%spot[:2])
        if not self.spot or spot[2]!=self.spot[2]:
            self.ns.setAlphaValue_(max(0.,min(1.,alpha)))
        self.spot = spot

    def solid(self,px,py):
        """A click there would land on us."""
        px,py = round(px),round(py)
        return self.image is not None and 0<=px<self.image.width and 0<=py<self.image.height and self.image.getpixel((px,py))[3]>8

    def close(self):
        self.all.discard(self)          # Tk destroys its own window.
