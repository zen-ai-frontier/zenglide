"""Windows UI Automation over plain ctypes. Reads real controls and presses them without the mouse.

Vtable slots come from UIAutomationClient.h in the Windows 11 SDK. Every object belongs to
the one thread that created it, which must call open() first.
"""
import ctypes as c
from ctypes import wintypes as w
import time

u = c.WinDLL("user32")

ole = c.OleDLL("ole32")
aut = c.WinDLL("oleaut32")
aut.SysFreeString.argtypes = [c.c_void_p]
aut.SysAllocString.argtypes = [w.LPCWSTR]
aut.SysAllocString.restype = c.c_void_p
aut.VariantClear.argtypes = [c.c_void_p]

TYPES = {50000:"button",50002:"checkbox",50003:"dropdown",50004:"textbox",50005:"link",50006:"image",
         50007:"item",50009:"menu",50011:"menuitem",50013:"radio",50014:"scrollbar",50015:"slider",50016:"spinner",
         50019:"tab",50020:"text",50024:"treeitem",50026:"group",50029:"row",50030:"document",
         50031:"button",50035:"header"}
RANGE = 10003
INVOKE,VALUE,EXPAND,SELECT,TOGGLE,SCROLLTO,LEGACY = 10000,10002,10005,10010,10015,10017,10018
SCROLL,TEXT = 10004,10014
HAS = {INVOKE:30031,VALUE:30043,EXPAND:30028,SELECT:30036,TOGGLE:30041,SCROLLTO:30035,LEGACY:30090,RANGE:30033}
NAME,TYPE,RECT,ENABLED,FOCUSED,PASSWORD,OFFSCREEN = 30005,30003,30001,30010,30008,30019,30022
TEXTVALUE,READONLY,SELECTED,CHECKED,EXPANDED,FOCUSABLE = 30045,30046,30079,30086,30070,30009


class GUID(c.Structure):
    _fields_ = [("a",w.DWORD),("b",w.WORD),("c",w.WORD),("d",c.c_ubyte*8)]
    def __init__(self,text):
        super().__init__()
        ole.CLSIDFromString(w.LPCWSTR("{"+text+"}"),c.byref(self))


class VARIANT(c.Structure):
    class U(c.Union):
        _fields_ = [("i",c.c_long),("b",c.c_short),("p",c.c_void_p),("d",c.c_double),("pad",c.c_byte*16)]
    _anonymous_ = ("u",)
    _fields_ = [("vt",w.WORD),("r1",w.WORD),("r2",w.WORD),("r3",w.WORD),("u",U)]


PROTOS = {}


class Com:
    """One owned interface pointer. Calls raise OSError on a failed HRESULT."""
    __slots__ = ("p",)
    def __init__(self,p):
        self.p = p

    def call(self,slot,types=(),*args):
        kind = PROTOS.get(types)
        if kind is None:
            kind = PROTOS[types] = c.WINFUNCTYPE(c.HRESULT,c.c_void_p,*types)
        table = c.cast(self.p,c.POINTER(c.POINTER(c.c_void_p)))[0]
        return kind(table[slot])(self.p,*args)

    def out(self,slot,types=(),*args):
        found = c.c_void_p()
        self.call(slot,(*types,c.POINTER(c.c_void_p)),*args,c.byref(found))
        return Com(found.value) if found.value else None

    def number(self,slot):
        value = c.c_int()
        self.call(slot,(c.POINTER(c.c_int),),c.byref(value))
        return value.value

    def __del__(self):
        if self.p:
            table = c.cast(self.p,c.POINTER(c.POINTER(c.c_void_p)))[0]
            c.WINFUNCTYPE(c.c_ulong,c.c_void_p)(table[2])(self.p)
            self.p = None


class Element:
    __slots__ = ("com","name","kind","box","enabled","focused","password","value","can","state","focusable","off")
    def __init__(self,com):
        self.com = com
        self.kind = TYPES.get(com.number(53),"other")
        r = w.RECT()
        com.call(75,(c.POINTER(w.RECT),),c.byref(r))
        self.box = r.left,r.top,r.right,r.bottom
        self.name = " ".join((self.prop(NAME) or "").split())
        self.enabled = bool(self.prop(ENABLED))
        self.focused = bool(self.prop(FOCUSED))
        self.password = bool(self.prop(PASSWORD))
        self.off = bool(self.prop(OFFSCREEN))      # further along the page, not on screen yet
        self.focusable = bool(self.prop(FOCUSABLE))
        self.can = {p for p,flag in HAS.items() if self.prop(flag)}
        self.value = None if self.password or VALUE not in self.can else self.prop(TEXTVALUE)
        self.state = []
        if TOGGLE in self.can and self.prop(CHECKED)==1:
            self.state.append("on")
        if SELECT in self.can and self.prop(SELECTED):
            self.state.append("selected")
        if EXPAND in self.can and self.prop(EXPANDED)==1:
            self.state.append("open")

    def prop(self,number,live=False):
        v = VARIANT()
        try:
            self.com.call(10 if live else 12,(c.c_int,c.POINTER(VARIANT)),number,c.byref(v))
            if v.vt==8:
                return c.wstring_at(v.p) if v.p else ""
            return {3:v.i,11:bool(v.b)}.get(v.vt)
        except OSError:
            return None
        finally:
            aut.VariantClear(c.byref(v))

    def same(self):
        """Still on screen, unmoved, with the same name."""
        try:
            r = w.RECT()
            self.com.call(43,(c.POINTER(w.RECT),),c.byref(r))
            name = " ".join((self.prop(NAME,True) or "").split())
            return ((r.left,r.top,r.right,r.bottom)==self.box and name==self.name
                    and not self.prop(OFFSCREEN,True))
        except OSError:
            return False

    @property
    def center(self):
        a,b,r,d = self.box
        return (a+r)//2,(b+d)//2

    @property
    def writable(self):
        return VALUE in self.can and not self.prop(READONLY)

    def pattern(self,number):
        return self.com.out(16,(c.c_int,),number)

    def focus(self):
        self.com.call(3)

    def press(self):
        """Do what a click does, through the app itself. False when it offers no such action."""
        # A text box is focused, never 'invoked'.
        if self.kind in ("textbox","document"):
            return False
        order = [(INVOKE,3),(TOGGLE,3),(SELECT,3),(EXPAND,4 if "open" in self.state else 3)]
        if self.kind in ("dropdown","treeitem"):
            order.insert(0,order.pop())
        for number,slot in order:
            if number in self.can:
                target = self.pattern(number)
                if target:
                    target.call(slot)
                    return True
        return False

    def choose(self):
        """Select it without opening it."""
        target = SELECT in self.can and self.pattern(SELECT)
        if target:
            target.call(3)
        return bool(target)

    def write(self,text):
        target = self.pattern(VALUE)
        if not target:
            return False
        memory = aut.SysAllocString(text)
        try:
            target.call(3,(c.c_void_p,),memory)
        finally:
            aut.SysFreeString(memory)
        return True

    def join(self):
        """Select it as well as whatever is selected already."""
        target = SELECT in self.can and self.pattern(SELECT)
        if target:
            target.call(4)
        return bool(target)

    def live(self):
        """What it is called right now. Lists reuse their rows, so this can change under us."""
        return " ".join((self.prop(NAME,True) or "").split())

    def reveal(self):
        """Scroll it into view."""
        target = SCROLLTO in self.can and self.pattern(SCROLLTO)
        if target:
            target.call(3)
        return bool(target)

    def arrive(self):
        """Read the new place after reveal(). True once it is on screen."""
        r = w.RECT()
        self.com.call(43,(c.POINTER(w.RECT),),c.byref(r))
        self.box = r.left,r.top,r.right,r.bottom
        self.off = bool(self.prop(OFFSCREEN,True))
        return not self.off and r.right>r.left

    def slide(self,value):
        """Set a slider to a number on its own scale."""
        target = RANGE in self.can and self.pattern(RANGE)
        if target:
            target.call(3,(c.c_double,),float(value))
        return bool(target)


class Scroller:
    def __init__(self,pattern):
        self.pattern = pattern

    @property
    def place(self):
        """How far down it is, 0 to 100."""
        value = c.c_double()
        self.pattern.call(6,(c.POINTER(c.c_double),),c.byref(value))
        return value.value

    def to(self,percent):
        self.pattern.call(4,(c.c_double,c.c_double),-1.,float(percent))

    def next(self):
        """One screenful down."""
        self.pattern.call(3,(c.c_int,c.c_int),2,3)


class Automation:
    def __init__(self):
        c.windll.ole32.CoInitializeEx(None,0)
        found = c.c_void_p()
        clsid,iid = GUID("e22ad333-b25f-460c-83d0-0581107395c9"),GUID("34723aff-0c9d-49d0-9896-7ab52df8cd8a")
        ole.CoCreateInstance(c.byref(clsid),None,1,c.byref(iid),c.byref(found))
        self.com = Com(found.value)
        # A hung app must not hang Zenglide.
        self.com.call(61,(w.DWORD,),1200)
        self.com.call(63,(w.DWORD,),1800)
        self.com.call(59,(w.BOOL,),0)
        self.cache = self.com.out(20)
        for number in (NAME,TYPE,RECT,ENABLED,FOCUSED,PASSWORD,OFFSCREEN,TEXTVALUE,READONLY,SELECTED,CHECKED,
                       EXPANDED,FOCUSABLE,*HAS.values()):
            self.cache.call(3,(c.c_int,),number)
        shown = VARIANT(vt=11)
        shown.b = 0
        visible = self.com.out(23,(c.c_int,VARIANT),OFFSCREEN,shown)
        kind = VARIANT(vt=3)
        kind.i = 50030
        document = self.com.out(23,(c.c_int,VARIANT),TYPE,kind)      # held by name, or it is gone before it is used
        self.pages = self.com.out(25,(c.c_void_p,c.c_void_p),document.p,visible.p)
        self.slow = set()
        self.strips = {}
        everything = self.com.out(18)
        self.wanted = self.com.out(25,(c.c_void_p,c.c_void_p),everything.p,visible.p)

    def window(self,hwnd):
        return self.com.out(10,(c.c_void_p,c.c_void_p),hwnd,self.cache.p)

    def tree(self,hwnd,most=1500,whole=False):
        """The visible controls of one window, in reading order. whole adds what is scrolled out of view."""
        root = self.window(hwnd)
        found = None
        if root and whole and hwnd not in self.slow:
            start = time.monotonic()
            try:
                found = root.out(8,(c.c_int,c.c_void_p,c.c_void_p),4,self.com.out(18).p,self.cache.p)
            except OSError:
                pass
            if time.monotonic()-start>.5:
                self.slow.add(hwnd)       # A huge page. Next time read only what shows.
        if root and not found:
            found = root.out(8,(c.c_int,c.c_void_p,c.c_void_p),4,self.wanted.p,self.cache.p)
        if not found:
            return []
        items = []
        for i in range(min(most,found.number(3))):
            try:
                items.append(Element(found.out(4,(c.c_int,),i)))
            except OSError:
                continue
        return items

    def kinds(self,root,number,most=600):
        """Every control of one type below an element, wherever it is scrolled to."""
        v = VARIANT(vt=3)
        v.i = number
        only = self.com.out(23,(c.c_int,VARIANT),TYPE,v)
        found = root.out(8,(c.c_int,c.c_void_p,c.c_void_p),4,only.p,self.cache.p)
        items = []
        for i in range(min(most,found.number(3)) if found else 0):
            try:
                items.append(Element(found.out(4,(c.c_int,),i)))
            except OSError:
                continue
        return items

    def page(self,hwnd):
        """The web page or document a window is showing, or None."""
        # Going through a whole page only to find the page itself takes long, and nearly always the first one is it.
        root = self.window(hwnd)
        first = root and root.out(7,(c.c_int,c.c_void_p,c.c_void_p),4,self.pages.p,self.cache.p)
        if first:
            e,r = Element(first),w.RECT()
            u.GetWindowRect(w.HWND(hwnd),c.byref(r))
            if (e.box[2]-e.box[0])*(e.box[3]-e.box[1])>.5*(r.right-r.left)*(r.bottom-r.top)>0:
                return e
        pages = [e for e in self.kinds(self.window(hwnd),50030,40) if not e.off and e.box[2]>e.box[0]]
        return max(pages,key=lambda e:(e.box[2]-e.box[0])*(e.box[3]-e.box[1]),default=None)

    def around(self,root,page,number):
        """Every control of one type in the window around a page. The page itself can hold thousands of things, so it is left out."""
        everything,found,look = self.com.out(18),[],[root]
        a,b,r,d = page.box
        for _ in range(120):
            if not look:
                return found
            part = look.pop(0).out(8,(c.c_int,c.c_void_p,c.c_void_p),2,everything.p,self.cache.p)
            for i in range(part.number(3) if part else 0):
                e = Element(part.out(4,(c.c_int,),i))
                if e.com.number(53)==number:
                    if not e.off:
                        found.append(e)
                elif e.kind!="document" and e.box[2]>e.box[0] and not (a<=e.box[0] and b<=e.box[1] and e.box[2]<=r and e.box[3]<=d):
                    look.append(e.com)
        return []                       # Something unusual. The slow way finds it.

    def tabs(self,hwnd):
        """The tabs along a window, never the ones drawn inside a page."""
        strips = self.strips.get(hwnd)
        if not strips:
            root = self.window(hwnd)
            if not root:
                return []
            page = self.page(hwnd)
            a,b,r,d = page.box if page else (0,0,0,0)
            try:
                strips = page and self.around(root,page,50018)
            except OSError:
                strips = []
            strips = strips or [t for t in self.kinds(root,50018,60) if not t.off and not (a<=t.center[0]<r and b<=t.center[1]<d)]
        found,row = {},[]
        for strip in strips:
            for t in self.kinds(strip.com,50019):
                # One row can sit inside another, so a tab may come by twice, even in two places while the tabs are moving.
                alike = found.setdefault(t.name,[])
                if t.name and not any(self.one(t,o) for o in alike):
                    alike.append(t)
                    row.append(t)
        if row:
            self.strips[hwnd] = strips          # The row of tabs stays put, so next time only that is read.
        else:
            self.strips.pop(hwnd,None)
        return row

    def one(self,a,b):
        """Are these two the very same thing on screen?"""
        same = w.BOOL()
        try:
            self.com.call(3,(c.c_void_p,c.c_void_p,c.POINTER(w.BOOL)),a.com.p,b.com.p,c.byref(same))
        except OSError:
            return a.box==b.box
        return bool(same.value)

    def words(self,e,most=60000):
        """All the text of a page in one go, or None when it does not offer that."""
        try:
            pattern = e.pattern(TEXT)
            whole = pattern and pattern.out(7)
            if not whole:
                return None
            memory = c.c_void_p()
            whole.call(12,(c.c_int,c.POINTER(c.c_void_p)),most,c.byref(memory))
            try:
                return c.wstring_at(memory.value) if memory.value else ""
            finally:
                aut.SysFreeString(memory.value)
        except OSError:
            return None

    def console(self,hwnd,most=60000):
        """Everything a command window says, also what has scrolled away. The newest part when it is long.

        Windows Terminal calls it text and the old window a document, so this is not found the way a page is."""
        root = self.window(hwnd)
        boxes = [e for number in (50020,50030) for e in (self.kinds(root,number,40) if root else ()) if e.box[2]>e.box[0]]
        for e in sorted(boxes,key=lambda e:(e.box[0]-e.box[2])*(e.box[3]-e.box[1])):
            text = self.words(e,2_000_000)
            if text and text.strip():
                return "\n".join(line.rstrip() for line in text.rstrip()[-3*most:].replace("\r","").split("\n"))[-most:]
        return ""

    @staticmethod
    def at_top(e):
        """True when the cursor stands before the first letter of a box, with nothing selected."""
        try:
            pattern = e.pattern(TEXT)
            chosen = pattern and pattern.out(5)
            if not chosen or not chosen.number(3):
                return False
            spot,whole = chosen.out(4,(c.c_int,),0),pattern.out(7)
            gap = []
            for a,other,b in ((0,spot,1),(0,whole,0)):      # its start against its own end, then against the start of everything
                value = c.c_int()
                spot.call(5,(c.c_int,c.c_void_p,c.c_int,c.POINTER(c.c_int)),a,other.p,b,c.byref(value))
                gap.append(value.value)
            return gap==[0,0]
        except (OSError,AttributeError):
            return False

    def scroller(self,hwnd):
        """The largest thing in the window that scrolls up and down."""
        shown = VARIANT(vt=11)
        shown.b = -1
        only = self.com.out(23,(c.c_int,VARIANT),30034,shown)
        root = self.window(hwnd)
        found = root and root.out(8,(c.c_int,c.c_void_p,c.c_void_p),4,only.p,self.cache.p)
        best = None
        for i in range(min(60,found.number(3)) if found else 0):
            try:
                e = Element(found.out(4,(c.c_int,),i))
                pattern = e.pattern(SCROLL)
                if pattern and pattern.number(10) and not e.off:
                    size = (e.box[2]-e.box[0])*(e.box[3]-e.box[1])
                    if not best or size>best[0]:
                        best = size,pattern
            except OSError:
                continue
        return best and Scroller(best[1])

    def at(self,x,y):
        found = self.com.out(11,(w.POINT,c.c_void_p),w.POINT(int(x),int(y)),self.cache.p)
        return Element(found) if found else None

    def focused(self):
        found = self.com.out(12,(c.c_void_p,),self.cache.p)
        return Element(found) if found else None
