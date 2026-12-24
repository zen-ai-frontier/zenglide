"""Bringing Zenglide up from anywhere, and the few commands that need no AI."""
import ctypes as c
from ctypes import wintypes as w
import re
import threading

EVENT = "Local\\Zenglide.Summon"
k = c.WinDLL("kernel32",use_last_error=True)
k.CreateEventW.restype = w.HANDLE
k.CreateEventW.argtypes = [c.c_void_p,w.BOOL,w.BOOL,w.LPCWSTR]
k.SetEvent.argtypes = [w.HANDLE]
k.WaitForSingleObject.argtypes = [w.HANDLE,w.DWORD]
k.CloseHandle.argtypes = [w.HANDLE]
KEYS = {1:(0x4006,0x20,"talk"),2:(0x4003,ord("Z"),"toggle")}     # Ctrl+Shift+Space, Ctrl+Alt+Z


def altgr(key=ord("Z")):
    """On many keyboards Ctrl+Alt is the AltGr key, and with Z it types a letter such as the Polish ż."""
    u = c.WinDLL("user32")
    state = (c.c_ubyte*256)()
    state[17] = state[18] = 0x80
    out = c.create_unicode_buffer(8)
    # 4: leave the keyboard's own memory of accents alone
    return u.ToUnicodeEx(key,u.MapVirtualKeyW(key,0),state,out,8,4,c.c_void_p(u.GetKeyboardLayout(0)))!=0


TOGGLE = "Ctrl+Alt+Z"
if altgr():
    KEYS[2] = (0x4009,ord("Z"),"toggle")
    TOGGLE = "Win+Alt+Z"


def claim(name=EVENT):
    """An event for this copy, or None when Zenglide is already open. The open one is then called up."""
    handle = k.CreateEventW(None,False,False,name)
    if handle and c.get_last_error()==183:
        k.SetEvent(handle)
        k.CloseHandle(handle)
        return None
    return handle


NAMED = {0x20:"space",0x2d:"insert",0x24:"home",0x23:"end",0x21:"pageup",0x22:"pagedown",0x26:"up",0x28:"down",0x25:"left",0x27:"right",0xc0:"`"}
MODS = ("ctrl",2),("alt",1),("shift",4),("win",8)
BUSY = {"ctrl+"+x for x in "acvxzyswnotpflr"}|{"alt+space","ctrl+space","win+space","ctrl+shift+n","ctrl+shift+t","ctrl+shift+v"}


def spelled(vk,held):
    """'ctrl+shift+space' for a key and the ones held with it, or None when that cannot be a shortcut."""
    name = NAMED.get(vk) or (chr(vk).lower() if 48<=vk<=57 or 65<=vk<=90 else f"f{vk-111}" if 0x70<=vk<=0x87 else None)
    if not name or not held&{"ctrl","alt","win"}:
        return None
    return "+".join([m for m,_ in MODS if m in held]+[name])


def chord(text):
    """(modifiers, key) for Windows, or None."""
    *mods,name = str(text).lower().split("+")
    vk = next((k for k,v in NAMED.items() if v==name),None) or (ord(name.upper()) if re.fullmatch(r"[a-z0-9]",name) else None) or (
        111+int(name[1:]) if re.fullmatch(r"f(?:[1-9]|1\d|2[0-4])",name) else None)
    if not vk or not mods or any(m not in dict(MODS) for m in mods) or set(mods)=={"shift"}:
        return None
    return 0x4000|sum(dict(MODS)[m] for m in set(mods)),vk


def pretty(text):
    """The way it is printed on the keys: Ctrl+Shift+Space."""
    return "+".join({"pageup":"Page Up","pagedown":"Page Down"}.get(x,x.capitalize()) for x in text.split("+"))


def held():
    """Which of Ctrl, Alt, Shift and Windows are down right now."""
    u = c.windll.user32
    down = {name for name,vk in (("ctrl",17),("alt",18),("shift",16)) if u.GetAsyncKeyState(vk)&0x8000}
    return down|({"win"} if (u.GetAsyncKeyState(0x5b)|u.GetAsyncKeyState(0x5c))&0x8000 else set())


class Summon:
    """Watches the shortcuts, and a second launch, on its own threads."""
    def __init__(self,call,event=None,talk=None):
        self.call,self.event = call,event
        self.map = dict(KEYS)
        found = chord(talk) if talk else None
        if found and 1 in self.map:
            self.map[1] = (*found,"talk")
        self.talk = talk if found else "ctrl+shift+space"
        self.want,self.done_with,self.worked = None,threading.Event(),False
        self.id = 0
        self.done = False
        self.keys = threading.Thread(target=self.listen,daemon=True)
        self.keys.start()
        if event:
            threading.Thread(target=self.watch,daemon=True).start()

    def listen(self):
        u = c.WinDLL("user32")
        self.id = k.GetCurrentThreadId()
        mine = {n for n,(mods,key,_) in self.map.items() if u.RegisterHotKey(None,n,mods,key)}
        for n in self.map.keys()-mine:
            self.call("taken "+{1:pretty(self.talk),2:TOGGLE}[n])
        msg = w.MSG()
        while not self.done and u.GetMessageW(c.byref(msg),None,0,0)>0:
            if msg.message==0x312 and msg.wParam in self.map:
                self.call(self.map[msg.wParam][2])
            elif msg.message==0x8001:           # rest: let the keys through, so they can be typed as a new shortcut
                if 1 in mine:
                    u.UnregisterHotKey(None,1)
                    mine.discard(1)
                self.done_with.set()
            elif msg.message==0x8002:
                if 1 in mine:
                    u.UnregisterHotKey(None,1)
                mods,key = self.want
                self.worked = bool(u.RegisterHotKey(None,1,mods,key))
                if self.worked:
                    self.map[1] = mods,key,"talk"
                    mine.add(1)
                elif 1 in self.map and u.RegisterHotKey(None,1,*self.map[1][:2]):
                    mine.add(1)
                else:
                    mine.discard(1)
                self.done_with.set()
        for n in mine:
            u.UnregisterHotKey(None,n)

    def tell(self,what):
        self.done_with.clear()
        return bool(self.id and c.windll.user32.PostThreadMessageW(self.id,what,0,0) and self.done_with.wait(1.5))

    def rest(self):
        """Stop taking the talk shortcut for a moment."""
        self.tell(0x8001)

    def use(self,text):
        """Take a new talk shortcut. False when another app has it, and then the old one stays."""
        self.want = chord(text)
        if not self.want or not self.tell(0x8002) or not self.worked:
            return False
        self.talk = text
        return True

    def watch(self):
        while not self.done:
            if k.WaitForSingleObject(self.event,500)==0 and not self.done:
                self.call("show")
        k.CloseHandle(self.event)           # Now a new copy can open, even while this one is still tidying up.

    def close(self):
        self.done = True
        if self.event:
            k.SetEvent(self.event)
        if self.id:
            c.windll.user32.PostThreadMessageW(self.id,0x12,0,0)


LEAD = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|please|(?:[zsx][ea]nd?|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|slide|guide|lied)\b|can you|could you|now|just)\W+)*",re.I)
TAIL = re.compile(r"(?:\W+(?:please|now|for me|thanks|thank you))*\W*$",re.I)
INSTANT = [(re.compile("(?:"+p+")$",re.I),what,arg) for p,what,arg in (
    (r"(?:turn (?:it|the (?:volume|sound)|the music) up|(?:turn up|raise) the (?:volume|sound|music)|volume up|louder)","keys",("volumeup",5)),
    (r"(?:turn (?:it|the (?:volume|sound)|the music) down|(?:turn down|lower) the (?:volume|sound|music)|volume down|quieter)","keys",("volumedown",5)),
    (r"(?:un)?mute(?: (?:it|the (?:sound|volume)|my (?:pc|laptop|computer)))?","keys",("mute",1)),
    (r"(?:pause|play|resume|unpause)(?: the)? (?:music|song|video)","keys",("playpause",1)),
    (r"(?:next|skip(?: this)?|skip the)(?: (?:song|track))","keys",("nexttrack",1)),
    (r"(?:previous|last) (?:song|track)","keys",("prevtrack",1)),
    (r"(?:show (?:me )?(?:the |my )?desktop|minimi[sz]e (?:everything|all(?: windows)?))","keys",("win+d",1)),
    (r"(?:take|grab) a screen ?shot","keys",("win+printscreen",1)),
    (r"lock (?:my |the )?(?:pc|laptop|computer|screen)","lock",None),
    (r"(?:hide|go away|disappear|hide yourself)","hide",None),
    (r"(?:come here|come to me|bring (?:me )?(?:the|your) pointer(?: here| in| out)?|pointer come here)","come",None),
    (r"(?:go (?:back )?(?:home|to (?:the|your) dock)|dock(?: the pointer)?)","dock",None),
    # In the window that was in use. Tabs and going back only count in a browser.
    (r"(?:open )?(?:a )?new (?:browser )?tab|open (?:a |another )(?:new )?tab","browser",("ctrl+t",1)),
    (r"(?:close|shut) (?:this|the|that|my) (?:current )?tab","browser",("ctrl+w",1)),
    (r"(?:re-?open|bring back|undo close|restore) (?:the |my |that )?(?:last |closed |last closed )?tab","browser",("ctrl+shift+t",1)),
    (r"(?:go to (?:the )?)?next tab","browser",("ctrl+tab",1)),(r"(?:go to (?:the )?)?(?:previous|last) tab","browser",("ctrl+shift+tab",1)),
    (r"go back(?: a page| one page)?","browser",("alt+left",1)),(r"go forward(?: a page| one page)?","browser",("alt+right",1)),
    (r"(?:refresh|reload)(?: (?:this|the)? ?(?:page|tab|site))?","browser",("f5",1)),
    (r"zoom in","browser",("ctrl+plus",2)),(r"zoom out","browser",("ctrl+minus",2)),
    (r"(?:scroll|page) down(?: a (?:bit|little))?|keep scrolling","scroll",5),(r"(?:scroll|page) up(?: a (?:bit|little))?","scroll",-5),
    (r"(?:scroll|go) (?:all the way |right )?(?:down )?to the (?:bottom|end)(?: of (?:the|this) page)?","scroll",100),
    (r"(?:scroll|go) (?:all the way |right )?(?:back )?(?:up )?to the (?:top|start)(?: of (?:the|this) page)?","scroll",-100),
    (r"minimi[sz]e (?:this|it|the window|this window)","window","small"),(r"maximi[sz]e (?:this|it|the window|this window)","window","big"),
    (r"(?:what(?:'s| is) the time|what time is it)","time",None),
    (r"(?:what(?:'s| is) (?:the|today's) date|what day is it(?: today)?)","date",None),
)]


SMALL = {x:i for i,x in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split())}|{
    "a":1,"an":1,"twenty":20,"twenty five":25,"thirty":30,"forty":40,"forty five":45,"fifty":50,"sixty":60,"ninety":90,"half an":.5}
SPAN = r"(?P<n>\d+(?:\.\d+)?|"+"|".join(sorted(SMALL,key=len,reverse=True))+r")[ -](?P<unit>second|sec|minute|min|hour|hr)s?"
TIMERS = (re.compile(rf"(?:set |start )?(?:a |an )?(?:timer|alarm) (?:for |of )?{SPAN}(?: (?:for|to|called) (?P<text>.+))?$",re.I),
          re.compile(rf"(?:set |start )?(?:a |an )?{SPAN} timer$",re.I),
          re.compile(rf"remind me in {SPAN} (?:to|about|that) (?P<text>.+)$",re.I),re.compile(rf"remind me (?:to|about|that) (?P<text>.+?) in {SPAN}$",re.I))
SUM = re.compile(r"(?:what(?:'s| is)|how much is|calculate|work out)?\s*(?P<sum>[-(]*\d[\d,.]*(?:\s*(?:[-+*/x×÷^()%]|plus|minus|times|multiplied by|divided by|over|percent of|per cent of|of|\d[\d,.]*))+)\s*=?$",re.I)


def total(text):
    """The answer to a sum somebody typed or said, or None when it is not plainly one."""
    said = text.lower()
    for a,b in (("percent of","%of"),("per cent of","%of"),("multiplied by","*"),("divided by","/"),("times","*"),("plus","+"),("minus","-"),("over","/"),("×","*"),("x","*"),("÷","/"),("^","**")):
        said = said.replace(a,b)
    said = re.sub(r"(?<=\d),(?=\d{3}\b)","",said)
    said = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*",r"\1/100*",said)
    if not re.fullmatch(r"[\d.\s+\-*/()]+",said) or not re.search(r"\d\s*[-+*/]",said) or re.search(r"\d\s+\d|\d{13}|\*\*\s*\d{3}|\*\*.*\*\*",said) or re.fullmatch(r"\d+(?:[-/]\d+)+",said.strip()):
        return None                     # Dates, phone numbers and huge powers are not sums.
    try:
        got = eval(compile(said.strip(),"sum","eval"),{"__builtins__":{}})      # Only digits, dots, brackets and + - * / get this far.
        if isinstance(got,complex) or abs(got)>1e15:
            return None
    except (SyntaxError,ArithmeticError,ValueError,TypeError,MemoryError):
        return None
    got = round(got,6)
    return f"{int(got) if got==int(got) else got:,}"


def instant(text):
    """(what, detail) for a command that needs no thinking, or None."""
    plain = TAIL.sub("",LEAD.sub("",text.strip().replace("’","'")))
    for rule in TIMERS:
        found = rule.match(plain)
        if found:
            n = SMALL.get(found["n"].lower()) if found["n"].lower() in SMALL else float(found["n"])
            minutes = n*{"s":1/60,"m":1,"h":60}[found["unit"][0].lower()]
            what = found.groupdict().get("text")
            return ("timer",(minutes,f"{n:g} {found['unit'].lower()}{'s'*(n!=1)}",what)) if .05<=minutes<=1440 else None
    found = SUM.match(text.strip().rstrip("?= ")) or SUM.match(plain)       # an opening bracket is part of the sum
    answer = found and total(found["sum"])
    if answer:
        return "sum",f"{' '.join(found['sum'].split())} = {answer}"
    return next(((what,arg) for rule,what,arg in INSTANT if rule.match(plain)),None)
