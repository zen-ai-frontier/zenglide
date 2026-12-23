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


class Summon:
    """Watches the shortcuts, and a second launch, on its own threads."""
    def __init__(self,call,event=None):
        self.call,self.event = call,event
        self.id = 0
        self.done = False
        self.keys = threading.Thread(target=self.listen,daemon=True)
        self.keys.start()
        if event:
            threading.Thread(target=self.watch,daemon=True).start()

    def listen(self):
        u = c.WinDLL("user32")
        self.id = k.GetCurrentThreadId()
        mine = [n for n,(mods,key,_) in KEYS.items() if u.RegisterHotKey(None,n,mods,key)]
        for n in KEYS.keys()-set(mine):
            self.call("taken "+{1:"Ctrl+Shift+Space",2:TOGGLE}[n])
        msg = w.MSG()
        while not self.done and u.GetMessageW(c.byref(msg),None,0,0)>0:
            if msg.message==0x312 and msg.wParam in KEYS:
                self.call(KEYS[msg.wParam][2])
        for n in mine:
            u.UnregisterHotKey(None,n)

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
INSTANT = [(re.compile(p+"$",re.I),what,arg) for p,what,arg in (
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
    (r"(?:what(?:'s| is) the time|what time is it)","time",None),
    (r"(?:what(?:'s| is) (?:the|today's) date|what day is it(?: today)?)","date",None),
)]


def instant(text):
    """(what, detail) for a command that needs no thinking, or None."""
    plain = TAIL.sub("",LEAD.sub("",text.strip().replace("’","'")))
    return next(((what,arg) for rule,what,arg in INSTANT if rule.match(plain)),None)
