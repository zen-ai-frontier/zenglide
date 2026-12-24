"""Reads the real controls of other programs, and presses them without the mouse, through AT-SPI: what screen readers use on Linux.

The answers have the same shape as on Windows, and so do the few numbers that the shared code asks by."""
import os
import re
import time
import hands
from bus import Bus,Wrong
import x

A = "org.a11y.atspi."
KINDS = {**dict.fromkeys((43,62),"button"),7:"checkbox",**dict.fromkeys((11,),"dropdown"),**dict.fromkeys((40,52,61,76,77,79),"textbox"),88:"link",**dict.fromkeys((26,27),"image"),
         **dict.fromkeys((13,32,56),"item"),**dict.fromkeys((33,41),"menu"),**dict.fromkeys((8,35,45),"menuitem"),44:"radio",48:"scrollbar",51:"slider",37:"tab",
         **dict.fromkeys((29,73,81,83,102,116),"text"),91:"treeitem",**dict.fromkeys((39,99),"group"),90:"row",**dict.fromkeys((60,82,92,93,94,95,96),"document"),**dict.fromkeys((10,57),"header")}
PAGES = {82,92,93,94,95,96}
NUMBERS = {50000:"button",50002:"checkbox",50005:"link",50019:"tab",50030:"document",50020:"text"}
ACTIVE,CHECKED,EDITABLE,EXPANDABLE,EXPANDED,FOCUSABLE,FOCUSED,PRESSED,SELECTABLE,SELECTED,SENSITIVE,ENABLED,SHOWING,CROWD,READONLY = 1,4,7,9,10,11,12,20,22,23,24,8,25,31,43
PRESS = re.compile(r"press|click|activate|jump|open|toggle|select|do ?default",re.I)
HOLE = "\ufffc"


class Spot:
    """How an app counts places on the screen, against how the screen does. Some start at their own window, and some count in larger dots."""
    def __init__(self,h,box):
        self.dx = self.dy = 0
        self.k = 1
        if not h or not box or box[2]<=0:
            return
        a,b,r,d = x.place(h)
        c,e,f,g = hands.bounds(h)
        for k in (1,2,3):
            for left,top,wide,high in ((a,b,r-a,d-b),(c,e,f-c,g-e)):
                if abs(box[2]*k-wide)<=3*k and abs(box[3]*k-high)<=3*k:
                    self.k,self.dx,self.dy = k,left-box[0]*k,top-box[1]*k
                    return

    def __call__(self,box):
        left,top,wide,high = box
        return left*self.k+self.dx,top*self.k+self.dy,(left+wide)*self.k+self.dx,(top+high)*self.k+self.dy


class Node:
    """One thing in another program."""
    __slots__ = ("bus","ref","spot","role","kids")
    def __init__(self,bus,ref,spot,role=0):
        self.bus,self.ref,self.spot,self.role,self.kids = bus,ref,spot,role,[]

    def ask(self,face,method,sign="",*values):
        return self.bus.ask(*self.ref,A+face,method,sign,*values)

    def get(self,face,what):
        return self.bus.get(*self.ref,A+face,what)


class Element:
    __slots__ = ("com","name","kind","box","enabled","focused","password","value","can","state","focusable","off","faces","states")
    def __init__(self,node,role,states,faces,name,extents,shown=True):
        self.com,self.faces,self.states = node,faces,states
        on = self.on
        self.kind = KINDS.get(role,"other")
        if role==61 and not on(EDITABLE):
            self.kind = "text"
        self.box = node.spot(extents) if extents else (0,0,0,0)
        self.name = " ".join((name or "").split())
        self.enabled = on(SENSITIVE) or on(ENABLED)
        self.focused = on(FOCUSED)
        self.password = role==40
        self.focusable = on(FOCUSABLE)
        self.off = not on(SHOWING) or not extents or extents[2]<=0 or extents[3]<=0
        self.can = {"press"} if "Action" in faces else set()
        self.value = None
        self.state = [word for bits,word in (((CHECKED,PRESSED),"on"),((SELECTED,),"selected"),((EXPANDED,),"open")) if any(map(on,bits))]

    def on(self,bit):
        return bool(self.states[bit//32]>>(bit%32)&1) if len(self.states)>bit//32 else False

    def text(self):
        return self.com.ask("Text","GetText","ii",0,-1) if "Text" in self.faces else None

    def prop(self,number,live=False):
        """The three things the shared code asks by number: what is written in it, whether it is chosen, what it is called."""
        if live and number in (30079,30045):
            self.states = self.com.ask("Accessible","GetState") or self.states
        if number==30079:
            return self.on(SELECTED)
        if number==30045:
            if self.password:
                return None
            if self.kind=="document":
                return self.address()
            got = self.text()
            return got if got is not None else str(self.com.get("Value","CurrentValue")) if "Value" in self.faces else None
        if number==30005:
            return self.com.get("Accessible","Name") if live else self.name
        return None

    def address(self):
        return self.com.ask("Document","GetAttributeValue","s","DocURL") or self.com.ask("Document","GetAttributeValue","s","URI") or None if "Document" in self.faces else self.value

    def place(self):
        got = self.com.ask("Component","GetExtents","u",0) if "Component" in self.faces else None
        return self.com.spot(got) if got else (0,0,0,0)

    def same(self):
        """Still on screen, unmoved, with the same name."""
        try:
            self.states = self.com.ask("Accessible","GetState") or [0,0]
            return self.on(SHOWING) and self.place()==self.box and self.live()==self.name
        except OSError:
            return False

    @property
    def center(self):
        a,b,r,d = self.box
        return (a+r)//2,(b+d)//2

    @property
    def writable(self):
        return "EditableText" in self.faces and self.on(EDITABLE) and not self.on(READONLY)

    def focus(self):
        if not self.com.ask("Component","GrabFocus"):
            raise Wrong("it did not take the keyboard")

    def among(self,how):
        """Tell the list it is in."""
        parent = self.com.get("Accessible","Parent")
        at = self.com.ask("Accessible","GetIndexInParent")
        return bool(parent and at is not None and at>=0 and self.com.bus.ask(*parent,A+"Selection",how,"i",at))

    def press(self):
        """Do what a click does, through the app itself. False when it offers no such action."""
        if self.kind in ("textbox","document"):
            return False
        if "Action" in self.faces:
            names = [a[0] for a in self.com.ask("Action","GetActions") or []]
            hit = next((i for i,n in enumerate(names) if PRESS.search(n)),None)
            if hit is None and self.on(EXPANDABLE):
                hit = next((i for i,n in enumerate(names) if "expand" in n.lower()),None)
            if hit is None and names and not names[0]:
                hit = 0
            if hit is not None:
                return bool(self.com.ask("Action","DoAction","i",hit))
        return self.choose() if self.on(SELECTABLE) else False

    def choose(self):
        """Select it without opening it."""
        if self.among("SelectChild"):
            return True
        return False

    join = choose

    def write(self,text):
        return self.writable and bool(self.com.ask("EditableText","SetTextContents","s",text))

    def live(self):
        """What it is called right now. Lists reuse their rows, so this can change under us."""
        return " ".join((self.prop(30005,True) or "").split())

    def reveal(self):
        """Scroll it into view."""
        return "Component" in self.faces and bool(self.com.ask("Component","ScrollTo","u",6))

    def arrive(self):
        """Read the new place after reveal(). True once it is on screen."""
        self.states = self.com.ask("Accessible","GetState") or [0,0]
        self.box = self.place()
        self.off = not self.on(SHOWING)
        return not self.off and self.box[2]>self.box[0]

    def slide(self,value):
        """Set a slider to a number on its own scale."""
        return "Value" in self.faces and bool(self.com.bus.put(*self.com.ref,A+"Value","CurrentValue","d",float(value)))


class Scroller:
    def __init__(self,bar):
        self.bar = bar

    def ends(self):
        low,high,page = (self.bar.com.get("Value",w) or 0. for w in ("MinimumValue","MaximumValue","MinimumIncrement"))
        return low,high,page

    @property
    def place(self):
        """How far down it is, 0 to 100."""
        low,high,_ = self.ends()
        return 100*((self.bar.com.get("Value","CurrentValue") or 0.)-low)/(high-low) if high>low else 0.

    def to(self,percent):
        low,high,_ = self.ends()
        self.bar.slide(low+(high-low)*percent/100)

    def next(self):
        """One screenful down."""
        low,high,page = self.ends()
        a,b,r,d = self.bar.box
        now = self.bar.com.get("Value","CurrentValue") or 0.
        # What the whole length stands for is not always known. The bar's own height is close to one screenful.
        self.bar.slide(min(high,now+max(page,(d-b)*.85/self.bar.com.spot.k)))


class Automation:
    def __init__(self):
        main = Bus()
        try:
            if main.get("org.a11y.Bus","/org/a11y/bus","org.a11y.Status","IsEnabled") is False:
                main.put("org.a11y.Bus","/org/a11y/bus","org.a11y.Status","IsEnabled","b",True)      # Programs only describe themselves when asked to.
            where = os.environ.get("AT_SPI_BUS_ADDRESS") or main.ask("org.a11y.Bus","/org/a11y/bus","org.a11y.Bus","GetAddress")
        finally:
            main.close()
        if not where:
            raise Wrong("This desktop can't tell Zenglide what is in its windows. Install at-spi2-core and sign in again.")
        self.bus = Bus(where)
        self.pids,self.frames = {},{}

    def window(self,h):
        """The window's own node, or None."""
        h = hands.number(h)
        title,pid = hands.title(h),hands.owner(h)
        kept = self.frames.get(h)
        if kept and self.bus.ask(*kept[0].ref,A+"Accessible","GetRole") and time.monotonic()-kept[1]<20:
            kept[0].spot = Spot(h,self.bus.ask(*kept[0].ref,A+"Component","GetExtents","u",0))
            return kept[0]
        apps = self.bus.ask(A+"Registry","/org/a11y/atspi/accessible/root",A+"Accessible","GetChildren") or []
        new = [a[0] for a in apps if a[0] not in self.pids]
        self.pids.update(zip(new,self.bus.many([("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","GetConnectionUnixProcessID","s",(n,)) for n in new])))
        mine = [a for a in apps if self.pids.get(a[0])==pid] or [a for a in apps if self.pids.get(a[0])!=os.getpid()]
        frames = [f for some in self.bus.many([(*a,A+"Accessible","GetChildren","",()) for a in mine]) for f in some or []]
        names = self.bus.many([(*f,"org.freedesktop.DBus.Properties","Get","ss",(A+"Accessible","Name")) for f in frames])
        boxes = self.bus.many([(*f,A+"Component","GetExtents","u",(0,)) for f in frames])
        a,b,r,d = hands.bounds(h)
        def fit(i):
            box,name = boxes[i] or (0,0,0,0),(names[i] or ("",""))[1]
            return name==title,name and (name in title or title in name),-min(abs(box[2]*k-(r-a))+abs(box[3]*k-(d-b)) for k in (1,2))
        best = max(range(len(frames)),key=fit,default=None)
        if best is None or not any(fit(best)[:2]) and self.pids.get(frames[best][0])!=pid:
            return None
        node = Node(self.bus,frames[best],Spot(h,boxes[best]))
        self.frames[h] = node,time.monotonic()
        return node

    def walk(self,root,most=1500,whole=False,into=lambda e:True,seconds=1.6):
        """Everything below a node, level by level, then put in reading order. Things that don't show are left out, and so is what is in them, unless whole."""
        until,found = time.monotonic()+seconds,{}
        level,made = [root],0
        get = "org.freedesktop.DBus.Properties"
        while level and made<most*3:
            asks = []
            for n in level:
                acc = A+"Accessible"
                asks += [(*n.ref,acc,"GetRole","",()),(*n.ref,acc,"GetState","",()),(*n.ref,acc,"GetInterfaces","",()),(*n.ref,get,"Get","ss",(acc,"Name")),
                         (*n.ref,A+"Component","GetExtents","u",(0,)),(*n.ref,get,"Get","ss",(acc,"ChildCount"))]
            try:
                got = self.bus.many(asks,until)
            except Wrong:
                if not found:
                    raise
                break
            parents = []
            for i,n in enumerate(level):
                role,states,faces,name,box,count = got[i*6:i*6+6]
                if role is None or states is None:
                    continue
                faces = {f.rsplit(".",1)[-1] for f in faces or ()}
                e = Element(n,role,states,faces,name and name[1],box)
                n.role = role
                made += 1
                if n is not root:
                    if not whole and not e.on(SHOWING):
                        continue
                    found[id(n)] = e
                count = count[1] if count else 0
                # A sheet can claim a billion cells. Those programs show what matters in other ways.
                if 0<count<=(4000 if whole else 1500) and (n is root or into(e)) and not (e.on(CROWD) and count>1500):
                    parents.append(n)
            try:
                below = self.bus.many([(*n.ref,A+"Accessible","GetChildren","",()) for n in parents],until)
            except Wrong:
                break
            level = []
            for n,kids in zip(parents,below):
                n.kids = [Node(self.bus,tuple(k),n.spot) for k in kids or [] if k[1]!="/org/a11y/atspi/null"]
                level += n.kids
            if time.monotonic()>until:
                break
        out,stack = [],[root]
        while stack:
            n = stack.pop()
            if id(n) in found:
                out.append(found[id(n)])
            stack += reversed(n.kids)
        return out

    def fill(self,items):
        """What is written in the boxes."""
        boxes = [e for e in items if not e.password and (e.kind=="textbox" and "Text" in e.faces or not e.name and "Text" in e.faces and e.kind in ("text","other","item"))][:400]
        for e,text in zip(boxes,self.bus.many([(*e.com.ref,A+"Text","GetText","ii",(0,-1)) for e in boxes])):
            if e.kind=="textbox":
                e.value = text
            elif text:
                e.name = " ".join(text.replace(HOLE," ").split())[:2000]
                if e.name and e.kind=="other":
                    e.kind = "text"
        for e in items:
            if e.kind=="document" and "Document" in e.faces:
                e.value = e.address()
        return items

    def tree(self,h,most=1500,whole=False):
        """The visible controls of one window, in reading order. whole adds what is scrolled out of view."""
        root = self.window(h)
        return self.fill([e for e in self.walk(root,most,whole) if whole or not e.off][:most]) if root else []

    def kinds(self,root,number,most=600):
        """Every control of one type below an element, wherever it is scrolled to."""
        kind = NUMBERS.get(number)
        return self.fill([e for e in self.walk(root,2500,True) if e.kind==kind][:most]) if root else []

    def page(self,h):
        """The web page or document a window is showing, or None."""
        root = self.window(h)
        pages = [e for e in self.walk(root,1500,False,lambda e:e.com.role not in PAGES) if e.com.role in PAGES and not e.off] if root else []
        best = max(pages,key=lambda e:(e.box[2]-e.box[0])*(e.box[3]-e.box[1]),default=None)
        return best and self.fill([best])[0]

    def tabs(self,h):
        """The tabs along a window, never the ones drawn inside a page."""
        root = self.window(h)
        return [e for e in self.walk(root,1500,True,lambda e:e.com.role not in PAGES and e.kind!="tab") if e.kind=="tab" and e.name] if root else []

    def one(self,a,b):
        """Are these two the very same thing on screen?"""
        return a.com.ref==b.com.ref

    def words(self,e,most=60000):
        """All the text of a page in one go, or None when it does not offer that."""
        try:
            if e.com.role==60:
                return (e.text() or "")[-most:]
            items = self.walk(e.com,4000,True,seconds=3)
            texts = dict(zip([id(i.com) for i in items],self.bus.many([(*i.com.ref,A+"Text","GetText","ii",(0,-1)) if "Text" in i.faces else (*i.com.ref,A+"Accessible","GetRole","",()) for i in items])))
        except OSError:
            return None
        by = {id(i.com):i for i in items}
        def read(n,deep=0):
            own = texts.get(id(n))
            own = own if isinstance(own,str) else ""
            kids = [read(k,deep+1) for k in n.kids] if deep<200 else []
            if HOLE in own:                     # Each hole stands for one thing inside.
                parts = own.split(HOLE)
                own = "".join(p+(k or "") for p,k in zip(parts,kids+[""]*len(parts)))
                kids = kids[len(parts)-1:]
            block = n.role in (29,32,56,61,73,81,83,85,90,97,109,110) or not own
            text = own or by[id(n)].name if not kids and id(n) in by and not own else own
            return "\n".join(t for t in [text,*kids] if t.strip())+("\n" if block and (text or kids) else "")
        own = e.text() if "Text" in e.faces else None
        if own and HOLE not in own:
            return own[:most]
        return re.sub(r"\n{3,}","\n\n","\n".join(read(k,1) for k in e.com.kids))[:most]

    def console(self,h,most=60000):
        """Everything a command window says, also what has scrolled away. The newest part when it is long."""
        root = self.window(h)
        boxes = [e for e in (self.walk(root,800) if root else ()) if e.com.role==60 or e.kind=="textbox" and "Text" in e.faces]
        for e in sorted(boxes,key=lambda e:(e.com.role!=60,(e.box[0]-e.box[2])*(e.box[3]-e.box[1]))):
            text = e.text()
            if text and text.strip():
                return "\n".join(line.rstrip() for line in text.rstrip()[-3*most:].split("\n"))[-most:]
        return ""

    @staticmethod
    def at_top(e):
        """True when the cursor stands before the first letter of a box, with nothing selected."""
        return "Text" in e.faces and e.com.get("Text","CaretOffset")==0 and not e.com.ask("Text","GetNSelections")

    def scroller(self,h):
        """The largest thing in the window that scrolls up and down."""
        root = self.window(h)
        bars = [e for e in (self.walk(root,1500) if root else ()) if e.kind=="scrollbar" and not e.off and "Value" in e.faces and e.box[3]-e.box[1]>e.box[2]-e.box[0]]
        best = max(bars,key=lambda e:e.box[3]-e.box[1],default=None)
        return best and Scroller(best)

    def at(self,px,py):
        h = hands.under(px,py)
        over = [e for e in (self.tree(h) if h else ()) if e.box[0]<=px<e.box[2] and e.box[1]<=py<e.box[3]]
        return min(reversed(over),key=lambda e:(e.box[2]-e.box[0])*(e.box[3]-e.box[1]),default=None)

    def focused(self):
        h = hands.front()
        root = self.window(h) if h else None
        hits = [e for e in (self.walk(root,2500) if root else ()) if e.focused]
        return self.fill(hits[-1:])[0] if hits else None
