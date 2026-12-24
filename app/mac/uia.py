"""Reads the real controls of other programs, and presses them without the mouse, through the Mac's accessibility: what VoiceOver uses.

The answers have the same shape as on Windows, and so do the few numbers that the shared code asks by."""
import re
import time
import ApplicationServices as A
import hands
import quartz

NONE = object()
FACTS = ("AXRole","AXSubrole","AXTitle","AXDescription","AXValue","AXPosition","AXSize","AXEnabled","AXFocused","AXSelected","AXChildren","AXExpanded","AXPlaceholderValue","AXHelp")
KINDS = {"AXButton":"button","AXMenuButton":"button","AXDisclosureTriangle":"button","AXCheckBox":"checkbox","AXSwitch":"checkbox","AXPopUpButton":"dropdown","AXComboBox":"textbox","AXTextField":"textbox",
         "AXTextArea":"textbox","AXSearchField":"textbox","AXLink":"link","AXImage":"image","AXMenu":"menu","AXMenuItem":"menuitem","AXMenuBarItem":"menuitem","AXRadioButton":"radio","AXScrollBar":"scrollbar",
         "AXSlider":"slider","AXIncrementor":"spinner","AXStaticText":"text","AXHeading":"text","AXGroup":"group","AXRow":"row","AXCell":"item","AXColumn":"header","AXWebArea":"document","AXDockItem":"button"}
NUMBERS = {50000:"button",50002:"checkbox",50005:"link",50019:"tab",50030:"document",50020:"text"}
CROWDS = {"AXTable","AXOutline","AXList","AXBrowser","AXCollection","AXGrid"}


def box(at,size):
    """(left, top, right, bottom) in dots."""
    ok,p = A.AXValueGetValue(at,A.kAXValueCGPointType,None) if at is not None else (False,None)
    fine,s = A.AXValueGetValue(size,A.kAXValueCGSizeType,None) if size is not None else (False,None)
    if not ok or not fine:
        return 0,0,0,0
    k = quartz.dots()
    return round(p.x*k),round(p.y*k),round((p.x+s.width)*k),round((p.y+s.height)*k)


def facts(thing,names=FACTS):
    """Many facts in one question. A fact it doesn't have is None."""
    wrong,got = A.AXUIElementCopyMultipleAttributeValues(thing,names,0,None)
    if wrong:
        if wrong==A.kAXErrorCannotComplete:
            raise TimeoutError("the other program does not answer")
        raise OSError(f"it is gone ({wrong})")
    return [None if v is None or type(v).__name__=="AXValueRef" and A.AXValueGetType(v)==A.kAXValueAXErrorType else v for v in got]


def said(v):
    return " ".join(str(v).split()) if isinstance(v,str) else ""


def away(box,clip):
    """Scrolled out of sight. Chrome squeezes what it doesn't show into a thin line at the edge of the page."""
    a,b,r,d = box
    if r<=a or d<=b:
        return True
    if not clip:
        return False
    thin = 1.5*quartz.dots()
    return r<=clip[0]+(thin if r-a<=thin else 0) or a>=clip[2]-(thin if r-a<=thin else 0) or d<=clip[1]+(thin if d-b<=thin else 0) or b>=clip[3]-(thin if d-b<=thin else 0)


class Element:
    __slots__ = ("com","name","kind","box","enabled","focused","password","value","can","state","focusable","off","role","kids","clip")
    def __init__(self,thing,got=None,parent=None,clip=None):
        role,sub,title,about,value,at,size,enabled,focused,selected,kids,open_,hint,help_ = got or facts(thing)
        self.com,self.role,self.kids,self.clip = thing,str(role or ""),list(kids or ()),clip
        self.kind = KINDS.get(self.role,"other")
        if self.role=="AXRadioButton" and parent=="AXTabGroup" or sub=="AXTabButton":
            self.kind = "tab"
        elif sub=="AXOutlineRow":
            self.kind = "treeitem"
        self.password = sub=="AXSecureTextField"
        self.box = box(at,size)
        writes = self.kind=="textbox"
        self.name = said(title) or said(about) or ("" if writes else said(value) if self.role in ("AXStaticText","AXHeading","AXPopUpButton","AXMenuButton","AXCell") else "") or said(hint) or said(help_)
        self.enabled = enabled is not False
        self.focused = bool(focused)
        self.focusable = writes or focused is not None
        self.off = away(self.box,clip)
        self.can = set()
        self.value = None if self.password or not (writes or self.role in ("AXSlider","AXIncrementor")) else str(value if value is not None else "")
        self.state = []
        if self.kind in ("checkbox","radio","tab") and value in (1,True,"1") or self.role=="AXSwitch" and value in (1,True):
            self.state.append("selected" if self.kind=="tab" else "on")
        if selected and "selected" not in self.state:
            self.state.append("selected")
        if open_:
            self.state.append("open")

    def ask(self,name):
        return hands.ask(self.com,name)

    def prop(self,number,live=False):
        """The three things the shared code asks by number: what is written in it, whether it is chosen, what it is called."""
        if number==30079:
            return bool(self.ask("AXValue") if self.kind=="tab" else self.ask("AXSelected")) if live else "selected" in self.state
        if number==30045:
            if self.password:
                return None
            if self.kind=="document":
                return self.value
            got = self.ask("AXValue")
            return None if got is None else str(got)
        if number==30005:
            return self.live() if live else self.name
        return None

    def same(self):
        """Still on screen, unmoved, with the same name."""
        try:
            now = Element(self.com,None,"AXTabGroup" if self.kind=="tab" else None)
            return now.box==self.box and (now.name==self.name or not now.name)
        except OSError:
            return False

    @property
    def center(self):
        a,b,r,d = self.box
        if self.clip:                       # only the part that shows
            a,b,r,d = max(a,self.clip[0]),max(b,self.clip[1]),min(r,self.clip[2]),min(d,self.clip[3])
        return (a+r)//2,(b+d)//2

    @property
    def writable(self):
        wrong,can = A.AXUIElementIsAttributeSettable(self.com,"AXValue",None)
        return self.kind=="textbox" and not wrong and bool(can)

    def put(self,name,value):
        return A.AXUIElementSetAttributeValue(self.com,name,value)==0

    def act(self,name):
        return A.AXUIElementPerformAction(self.com,name)==0

    def focus(self):
        if not self.put("AXFocused",True):
            raise OSError("it did not take the keyboard")

    def press(self):
        """Do what a click does, through the app itself. False when it offers no such action."""
        if self.kind in ("textbox","document"):
            return False
        if self.kind in ("row","treeitem","item"):
            return self.choose()
        wrong,names = A.AXUIElementCopyActionNames(self.com,None)
        for name in ("AXPress","AXPick","AXOpen","AXConfirm"):
            if not wrong and names and name in names:
                # Some apps answer only when the menu or box they opened is closed again, which is no failure.
                return A.AXUIElementPerformAction(self.com,name) in (0,A.kAXErrorCannotComplete)
        return False

    def choose(self):
        """Select it without opening it."""
        return self.put("AXSelected",True)

    def join(self):
        """Select it as well as whatever is selected already."""
        parent = self.ask("AXParent")
        rows = list(hands.ask(parent,"AXSelectedRows") or ()) if parent is not None else []
        if parent is not None and A.AXUIElementSetAttributeValue(parent,"AXSelectedRows",[*rows,self.com])==0:
            return True
        return self.choose()

    def write(self,text):
        return self.put("AXValue",text)

    def live(self):
        """What it is called right now. Lists reuse their rows, so this can change under us."""
        now = Element(self.com)
        return now.name or under(now)

    def reveal(self):
        """Scroll it into view."""
        return self.act("AXScrollToVisible")

    def arrive(self):
        """Read the new place after reveal(). True once it is on screen."""
        self.box = box(self.ask("AXPosition"),self.ask("AXSize"))
        self.off = away(self.box,self.clip or hands.everywhere())
        return not self.off

    def slide(self,value):
        """Set a slider to a number on its own scale."""
        return self.put("AXValue",float(value))


def under(e,deep=4):
    """A row has no name of its own. The first words in it are its name."""
    out = []
    def go(thing,left):
        if len(out)>=3 or not left:
            return
        try:
            role,title,value,about,kids = facts(thing,("AXRole","AXTitle","AXValue","AXDescription","AXChildren"))
        except OSError:
            return
        text = said(value) if role in ("AXStaticText","AXTextField") else said(title) or said(about)
        if text and text not in out:
            out.append(text)
        for kid in (kids or ())[:12]:
            go(kid,left-1)
    for kid in e.kids[:8]:
        go(kid,deep)
    return " · ".join(out)[:200]


class Scroller:
    def __init__(self,bar,area,inside):
        self.bar,self.part = bar,min(1.,(area[3]-area[1])/max(1,inside-(area[3]-area[1])))

    @property
    def place(self):
        """How far down it is, 0 to 100."""
        return 100*float(hands.ask(self.bar,"AXValue") or 0.)

    def to(self,percent):
        A.AXUIElementSetAttributeValue(self.bar,"AXValue",percent/100)

    def next(self):
        """One screenful down."""
        self.to(min(100,self.place+90*self.part))


class Automation:
    def __init__(self):
        if not quartz.trusted():
            raise OSError("In System Settings, Privacy & Security, Accessibility, switch Zenglide on. Then open it again.")
        self.all = A.AXUIElementCreateSystemWide()
        A.AXUIElementSetMessagingTimeout(self.all,1.2)

    def window(self,h):
        return hands.thing(h)

    def walk(self,root,most=1500,whole=False,into=lambda e:True,seconds=1.8,clip=None):
        """Everything below something, in reading order. What is scrolled away is left out, and so is what is in it, unless whole."""
        until,out = time.monotonic()+seconds,[]
        def go(thing,parent,clip,deep):
            if len(out)>=most or time.monotonic()>until or deep>90:
                return None
            try:
                e = Element(thing,None,parent,clip)
            except TimeoutError:
                if not out:
                    raise
                return None
            except OSError:
                return None
            if thing is not root:
                out.append(e)
                if e.off and not whole and e.box[2]>e.box[0]:
                    out.pop()
                    return None
            if e.role in ("AXScrollArea","AXWebArea") and e.box[2]>e.box[0]:
                a,b,r,d = e.box
                clip = (max(a,clip[0]),max(b,clip[1]),min(r,clip[2]),min(d,clip[3])) if clip else e.box
            if not into(e) and thing is not root:
                return e
            kids = e.kids
            if e.role in CROWDS and not whole:      # Only the rows that show. A long list has thousands.
                kids = list(e.ask("AXVisibleRows") or e.ask("AXVisibleChildren") or kids[:400])
            elif len(kids)>4000:
                kids = kids[:4000]
            at = len(out)
            for kid in kids:
                go(kid,e.role,clip,deep+1)
            if e.kind in ("row","treeitem","item") and not e.name:
                e.name = " · ".join(dict.fromkeys(i.name or (i.value or "") for i in out[at:] if (i.kind in ("text","textbox")) and (i.name or i.value)))[:200] or under(e) if len(out)>at or kids else ""
            return e
        go(root,None,clip,0)
        return out

    def menus(self,h):
        """An app's menus are at the top of the screen, and its open one is a list of its own."""
        app = hands.program_of(hands.owner(h))
        bar = hands.ask(app,"AXMenuBar")
        out = []
        for item in (hands.ask(bar,"AXChildren") or ())[1:] if bar is not None else ():      # the first is the Apple menu
            try:
                e = Element(item)
            except OSError:
                continue
            out.append(e)
            if e.state and e.kids:
                out += [i for i in self.walk(e.kids[0],200) if i.name]
        return out

    def tree(self,h,most=1500,whole=False):
        """The visible controls of one window, in reading order. whole adds what is scrolled out of view."""
        h = hands.number(h)
        root = self.window(h)
        if root is None:
            return []
        items = self.walk(root,most,whole,clip=None if h==hands.DOCK else hands.bounds(h))
        if h!=hands.DOCK and h==hands.front():
            items += self.menus(h)
        return self.fill(items)

    @staticmethod
    def fill(items):
        for e in items:
            if e.kind=="document":
                url = e.ask("AXURL")
                e.value = str(url.absoluteString()) if hasattr(url,"absoluteString") else str(url or "") or None
        return items

    def kinds(self,root,number,most=600):
        """Every control of one type below an element, wherever it is scrolled to."""
        kind = NUMBERS.get(number)
        return self.fill([e for e in self.walk(root,2500,True) if e.kind==kind][:most]) if root is not None else []

    def page(self,h):
        """The web page or document a window is showing, or None."""
        root = self.window(h)
        pages = [e for e in self.walk(root,1500,False,lambda e:e.kind!="document",clip=hands.bounds(h)) if e.kind=="document"] if root is not None else []
        best = max(pages,key=lambda e:(e.box[2]-e.box[0])*(e.box[3]-e.box[1]),default=None)
        return best and self.fill([best])[0]

    def tabs(self,h):
        """The tabs along a window, never the ones drawn inside a page."""
        root = self.window(h)
        return [e for e in self.walk(root,1500,True,lambda e:e.kind not in ("document","tab")) if e.kind=="tab" and e.name] if root is not None else []

    def one(self,a,b):
        """Are these two the very same thing on screen?"""
        return a.com==b.com

    def words(self,e,most=60000):
        """All the text of a page in one go, or None when it does not offer that."""
        try:
            wrong,whole = A.AXUIElementCopyParameterizedAttributeValue(e.com,"AXTextMarkerRangeForUIElement",e.com,None)
            if not wrong and whole is not None:
                wrong,text = A.AXUIElementCopyParameterizedAttributeValue(e.com,"AXStringForTextMarkerRange",whole,None)
                text = "" if wrong else str(text or "")
                # Chrome leaves out where its lines end, which glues words together. Then it is put together here.
                if text and (len(text)<200 or text.count("\n")>len(text)/2000):
                    return text[:most]
                if text:
                    return self.lines(e.com,most) or text[:most]
            if e.role in ("AXTextArea","AXTextField"):
                return str(e.ask("AXValue") or "")[:most]
            out = [i.name for i in self.walk(e.com,4000,True,seconds=3) if i.kind in ("text","link","button") and i.name]
            return "\n".join(v for v,before in zip(out,[None,*out]) if v!=before)[:most] or None
        except OSError:
            return None

    def lines(self,root,most):
        """The text of a page, with a new line for every block in it."""
        out,size,until = [],0,time.monotonic()+4
        inline = {"AXLink","AXButton","AXCheckBox","AXRadioButton","AXImage","AXPopUpButton"}
        def go(thing,deep):
            nonlocal size
            if size>most or deep>120 or time.monotonic()>until:
                return
            try:
                role,value,title,kids = facts(thing,("AXRole","AXValue","AXTitle","AXChildren"))
            except OSError:
                return
            if role=="AXStaticText":
                out.append(str(value or ""))
                size += len(out[-1])
                return
            if role not in inline:
                out.append("\n")
            for kid in kids or ():
                go(kid,deep+1)
            if not kids and title:
                out.append(str(title))
            out.append(" " if role in inline else "\n")
        go(root,0)
        return re.sub(r"\s*\n\s*","\n","".join(out)).strip()[:most]

    def console(self,h,most=60000):
        """Everything a command window says, also what has scrolled away. The newest part when it is long."""
        root = self.window(h)
        boxes = [e for e in (self.walk(root,800) if root is not None else ()) if e.role=="AXTextArea"]
        for e in sorted(boxes,key=lambda e:(e.box[0]-e.box[2])*(e.box[3]-e.box[1])):
            text = str(e.ask("AXValue") or "")
            if text.strip():
                return "\n".join(line.rstrip() for line in text.rstrip()[-3*most:].split("\n"))[-most:]
        return ""

    @staticmethod
    def at_top(e):
        """True when the cursor stands before the first letter of a box, with nothing selected."""
        got = e.ask("AXSelectedTextRange")
        ok,part = A.AXValueGetValue(got,A.kAXValueCFRangeType,None) if got is not None else (False,None)
        return bool(ok) and tuple(part)==(0,0)

    def scroller(self,h):
        """The largest thing in the window that scrolls up and down."""
        root,best = self.window(h),None
        for e in self.walk(root,1500,clip=hands.bounds(h)) if root is not None else ():
            if e.role=="AXScrollArea" and not e.off:
                bar = e.ask("AXVerticalScrollBar")
                size = (e.box[2]-e.box[0])*(e.box[3]-e.box[1])
                if bar is not None and (not best or size>best[0]):
                    best = size,bar,e
        if not best:
            return None
        inside = 0
        for kid in best[2].kids:
            a,b,r,d = box(hands.ask(kid,"AXPosition"),hands.ask(kid,"AXSize"))
            inside = max(inside,d-b)
        return Scroller(best[1],best[2].box,inside)

    def at(self,px,py):
        k = quartz.dots()
        wrong,got = A.AXUIElementCopyElementAtPosition(self.all,px/k,py/k,None)
        if wrong or got is None:
            return None
        e = Element(got)
        if not e.name and e.kind in ("other","group","item","row"):
            e.name = under(e)
        return self.fill([e])[0]

    def focused(self):
        wrong,got = A.AXUIElementCopyAttributeValue(self.all,"AXFocusedUIElement",None)
        return None if wrong or got is None else self.fill([Element(got)])[0]
