"""The X window system over plain ctypes: windows, their pictures, keys and the mouse. No packages needed."""
import ctypes as c
import ctypes.util
import os
import threading
import time
from PIL import Image

L = c.c_ulong
P = c.c_void_p


def lib(name):
    try:
        return c.CDLL(name)
    except OSError:
        found = ctypes.util.find_library(name.split(".")[0].removeprefix("lib"))
        return c.CDLL(found) if found else None


X,EXT,TST,XSS,COMP = lib("libX11.so.6"),lib("libXext.so.6"),lib("libXtst.so.6"),lib("libXss.so.1"),lib("libXcomposite.so.1")


class Attributes(c.Structure):
    _fields_ = [("x",c.c_int),("y",c.c_int),("width",c.c_int),("height",c.c_int),("border",c.c_int),("depth",c.c_int),("visual",P),("root",L),("kind",c.c_int),("bit",c.c_int),
                ("win",c.c_int),("store",c.c_int),("planes",L),("pixel",L),("under",c.c_int),("map",L),("installed",c.c_int),("state",c.c_int),("all",c.c_long),("your",c.c_long),
                ("not_",c.c_long),("override",c.c_int),("screen",P)]
class Setting(c.Structure):
    _fields_ = [("pixmap",L),("pixel",L),("border_pixmap",L),("border",L),("bit",c.c_int),("win",c.c_int),("store",c.c_int),("planes",L),("backing",L),("under",c.c_int),
                ("events",c.c_long),("not_",c.c_long),("override",c.c_int),("colormap",L),("cursor",L)]
class Visual(c.Structure):
    _fields_ = [("visual",P),("id",L),("screen",c.c_int),("depth",c.c_int),("kind",c.c_int),("r",L),("g",L),("b",L),("size",c.c_int),("bits",c.c_int)]
class Picture(c.Structure):
    _fields_ = [("width",c.c_int),("height",c.c_int),("offset",c.c_int),("format",c.c_int),("data",P),("order",c.c_int),("unit",c.c_int),("bits",c.c_int),("pad",c.c_int),
                ("depth",c.c_int),("line",c.c_int),("pixel",c.c_int),("r",L),("g",L),("b",L),("own",P),("create",P),("destroy",P),("get",P),("put",P),("sub",P),("add",P)]
class Message(c.Structure):
    _fields_ = [("type",c.c_int),("serial",L),("send",c.c_int),("display",P),("window",L),("message",L),("format",c.c_int),("data",c.c_long*5),("rest",c.c_long*12)]
class KeyEvent(c.Structure):
    _fields_ = [("type",c.c_int),("serial",L),("send",c.c_int),("display",P),("window",L),("root",L),("sub",L),("time",L),("x",c.c_int),("y",c.c_int),("rx",c.c_int),("ry",c.c_int),
                ("state",c.c_uint),("code",c.c_uint),("same",c.c_int),("rest",c.c_long*12)]
class Idle(c.Structure):
    _fields_ = [("window",L),("state",c.c_int),("kind",c.c_int),("since",L),("idle",L),("mask",L)]
class Rect(c.Structure):
    _fields_ = [("x",c.c_short),("y",c.c_short),("w",c.c_ushort),("h",c.c_ushort)]


Complaint = c.CFUNCTYPE(c.c_int,P,P)
complaints = []
quiet = Complaint(lambda *_:complaints.append(1) and 0 or 0)      # A window that closed a moment ago must not end the program.


def sign(where,name,back,*takes):
    if where is None:
        return
    f = getattr(where,name)
    f.restype,f.argtypes = back,takes


I,U,S,B = c.c_int,c.c_uint,c.c_char_p,c.POINTER
for row in (("XOpenDisplay",P,S),("XCloseDisplay",I,P),("XDefaultRootWindow",L,P),("XDefaultScreen",I,P),("XInternAtom",L,P,S,I),("XFree",I,P),("XFlush",I,P),("XSync",I,P,I),
            ("XGetWindowProperty",I,P,L,L,c.c_long,c.c_long,I,L,B(L),B(I),B(L),B(L),B(P)),("XGetWindowAttributes",I,P,L,B(Attributes)),("XQueryTree",I,P,L,B(L),B(L),B(P),B(U)),
            ("XTranslateCoordinates",I,P,L,L,I,I,B(I),B(I),B(L)),("XSendEvent",I,P,L,I,c.c_long,P),("XIconifyWindow",I,P,L,I),("XMapWindow",I,P,L),("XMapRaised",I,P,L),("XUnmapWindow",I,P,L),
            ("XRaiseWindow",I,P,L),("XMoveWindow",I,P,L,I,I),("XDestroyWindow",I,P,L),("XQueryPointer",I,P,L,B(L),B(L),B(I),B(I),B(I),B(I),B(U)),("XQueryKeymap",I,P,P),
            ("XKeysymToKeycode",c.c_ubyte,P,L),("XDisplayKeycodes",I,P,B(I),B(I)),("XGetKeyboardMapping",P,P,c.c_ubyte,I,B(I)),("XChangeKeyboardMapping",I,P,I,I,P,I),
            ("XStringToKeysym",L,S),("XGrabKey",I,P,I,U,L,I,I,I),("XUngrabKey",I,P,I,U,L),("XNextEvent",I,P,P),("XPending",I,P),("XGetImage",B(Picture),P,L,I,I,U,U,L,I),
            ("XCreateImage",P,P,P,U,I,I,P,U,U,I,I),("XPutImage",I,P,L,P,P,I,I,I,I,U,U),("XCreateGC",P,P,L,L,P),("XFreeGC",I,P,P),("XCreateColormap",L,P,L,P,I),
            ("XCreateWindow",L,P,L,I,I,U,U,U,I,U,P,L,P),("XGetVisualInfo",P,P,c.c_long,P,B(I)),("XChangeProperty",I,P,L,L,L,I,I,P,I),("XDeleteProperty",I,P,L,L),
            ("XGetSelectionOwner",L,P,L),("XClearWindow",I,P,L),("XCreateBitmapFromData",L,P,L,P,U,U),("XFreePixmap",I,P,L),("XSetErrorHandler",P,P),("XInitThreads",I),
            ("XConnectionNumber",I,P)):
    sign(X,*row)
sign(EXT,"XShapeCombineRectangles",None,P,L,I,I,I,P,I,I,I)
sign(EXT,"XShapeCombineMask",None,P,L,I,I,I,L,I)
sign(TST,"XTestFakeKeyEvent",I,P,U,I,L)
sign(TST,"XTestFakeButtonEvent",I,P,U,I,L)
sign(TST,"XTestFakeMotionEvent",I,P,I,I,I,L)
sign(XSS,"XScreenSaverQueryInfo",I,P,L,P)
sign(COMP,"XCompositeNameWindowPixmap",L,P,L)
sign(COMP,"XCompositeRedirectWindow",None,P,L,I)

lock = threading.RLock()
D = None
if X is not None:
    X.XInitThreads()
    X.XSetErrorHandler(c.cast(quiet,P))
    D = X.XOpenDisplay(None)
ROOT = X.XDefaultRootWindow(D) if D else 0
atoms = {}


def atom(name):
    if name not in atoms:
        atoms[name] = X.XInternAtom(D,name.encode(),0)
    return atoms[name]


def prop(win,name,text=False):
    """A window's property: a list of numbers, or its bytes when text."""
    with lock:
        kind,form,n,left,data = L(),I(),L(),L(),P()
        if not D or X.XGetWindowProperty(D,win,atom(name),0,65536,0,0,c.byref(kind),c.byref(form),c.byref(n),c.byref(left),c.byref(data)) or not data.value:
            return b"" if text else []
        try:
            if text:
                return c.string_at(data,n.value*max(1,form.value//8)) if form.value==8 else b""
            return list(c.cast(data,B(L))[:n.value]) if form.value==32 else []
        finally:
            X.XFree(data)


def attributes(win):
    with lock:
        a = Attributes()
        return a if D and X.XGetWindowAttributes(D,win,c.byref(a)) else None


def place(win):
    """(left, top, right, bottom) of a window's own area on the screen."""
    with lock:
        a,x,y,_ = attributes(win),I(),I(),L()
        if not a:
            return 0,0,0,0
        X.XTranslateCoordinates(D,win,ROOT,0,0,c.byref(x),c.byref(y),c.byref(_))
        return x.value,y.value,x.value+a.width,y.value+a.height


def tell(win,name,*data):
    """Ask the window manager for something."""
    with lock:
        e = Message(type=33,display=D,window=win,message=atom(name),format=32)
        for i,v in enumerate(data):
            e.data[i] = v
        X.XSendEvent(D,ROOT,0,0x180000,c.byref(e))
        X.XFlush(D)


def clear():
    """A desktop that can draw see-through windows is running."""
    return bool(D and X.XGetSelectionOwner(D,atom(f"_NET_WM_CM_S{X.XDefaultScreen(D)}")))


def image(what,x,y,w,h):
    with lock:
        got = X.XGetImage(D,what,x,y,w,h,0xffffffff,2)
        if not got:
            return None
        try:
            i = got[0]
            if i.pixel!=32:
                return None
            return Image.frombuffer("RGB",(w,h),c.string_at(i.data,i.line*h),"raw","BGRX",i.line,1).copy()
        finally:
            c.CFUNCTYPE(I,P)(got[0].destroy)(c.cast(got,P))


def pointer():
    with lock:
        r,ch,x,y,wx,wy,m = L(),L(),I(),I(),I(),I(),U()
        X.XQueryPointer(D,ROOT,c.byref(r),c.byref(ch),c.byref(x),c.byref(y),c.byref(wx),c.byref(wy),c.byref(m))
        return x.value,y.value,m.value


def deep():
    """The visual with room for transparency, or None."""
    with lock:
        want,n = Visual(screen=X.XDefaultScreen(D),depth=32,kind=4),I()
        got = X.XGetVisualInfo(D,2|4|8,c.byref(want),c.byref(n))
        if not got:
            return None
        try:
            return c.cast(got,B(Visual))[0].visual
        finally:
            X.XFree(got)


def idle():
    """Seconds since the keyboard or the mouse was last used."""
    global last
    if XSS is not None:
        with lock:
            i = Idle()
            if XSS.XScreenSaverQueryInfo(D,ROOT,c.byref(i)):
                return i.idle/1000
    now = pointer()
    if now!=last[0]:
        last = now,time.monotonic()
    return time.monotonic()-last[1]


last = (0,0,0),0.
WAYLAND = bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE")=="wayland"
