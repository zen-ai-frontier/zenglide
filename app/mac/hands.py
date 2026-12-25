"""Windows, apps, keyboard and mouse on a Mac. Built to share the computer with its user."""
import functools
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
import AppKit
import ApplicationServices as A
import Quartz as Q
from PIL import Image
import quartz
import system
from apps import Halt,Known,plain
from grip import Grip,parts,spelling

# The app speaks of windows by the kinds that Windows has. These are the ones here that behave the same.
TERMINALS = {"com.apple.Terminal","com.googlecode.iterm2","dev.warp.Warp-Stable","net.kovidgoyal.kitty","com.mitchellh.ghostty","org.alacritty","com.github.wez.wezterm","co.zeit.hyper","org.tabby","dev.commandline.waveterm","com.raphaelamorim.rio","org.contourterminal.Contour","com.termius-dmg.mac","dev.warp.Warp-Preview","dev.warp.Warp"}
SHELL = {"progman","workerw","shell_traywnd"}
BROWSERS = {"com.google.Chrome":"chrome.exe","com.apple.Safari":"safari.exe","org.mozilla.firefox":"firefox.exe","com.microsoft.edgemac":"msedge.exe","com.brave.Browser":"brave.exe",
            "com.operasoftware.Opera":"opera.exe","com.vivaldi.Vivaldi":"vivaldi.exe","company.thebrowser.Browser":"arc.exe","app.zen-browser.zen":"zen.exe","org.chromium.Chromium":"chromium.exe",
            "io.gitlab.librewolf-community":"librewolf.exe","com.google.Chrome.for.testing":"chrome.exe"}
DOCK = -1                       # stands for the Dock, which has no window of its own
lock = threading.RLock()
known = {}                      # {window: (its accessibility object, when that was found)}
own = {}                        # {program: its accessibility object}


def number(h):
    """Shared code sometimes wraps a window's number."""
    return getattr(h,"value",h) or 0


def program_of(pid):
    with lock:
        if pid not in own:
            a = own[pid] = A.AXUIElementCreateApplication(pid)
            A.AXUIElementSetMessagingTimeout(a,1.2)     # A hung app must not hang Zenglide.
            bundle = quartz.app(pid)[0]
            if bundle in BROWSERS or bundle and os.path.isdir(quartz.app(pid)[2]+"/Contents/Frameworks/Electron Framework.framework"):
                # These only describe what is in them when asked to.
                A.AXUIElementSetAttributeValue(a,"AXManualAccessibility",True)
                if bundle!="com.apple.Safari":
                    A.AXUIElementSetAttributeValue(a,"AXEnhancedUserInterface",True)
        return own[pid]


def ask(thing,name):
    """One fact about something in another program, or None."""
    wrong,got = A.AXUIElementCopyAttributeValue(thing,name,None)
    return None if wrong else got


def listed(every_=False):
    """What the screen shows, front to back: {number: (program, box in dots, name, level)}."""
    rows = Q.CGWindowListCopyWindowInfo(quartz.Q_ALL if not every_ else Q.kCGWindowListOptionAll|Q.kCGWindowListExcludeDesktopElements,0) or []
    k,out = quartz.dots(),{}
    for r in rows:
        b = r.get("kCGWindowBounds") or {}
        x,y,w,h = (float(b.get(n,0)) for n in ("X","Y","Width","Height"))
        out[int(r["kCGWindowNumber"])] = int(r["kCGWindowOwnerPID"]),(round(x*k),round(y*k),round((x+w)*k),round((y+h)*k)),str(r.get("kCGWindowName") or ""),int(r.get("kCGWindowLayer",0)),float(r.get("kCGWindowAlpha",1))
    return out


def learn(pid):
    """Find the accessibility objects of a program's windows. {number: object}"""
    found = {}
    for thing in ask(program_of(pid),"AXWindows") or []:
        wrong,h = quartz.number_of(thing,None) if quartz.number_of else (1,0)
        if not wrong and h:
            found[int(h)] = thing
    with lock:
        for h,thing in found.items():
            known[h] = thing,time.monotonic(),pid
    return found


def thing(h):
    """The accessibility object of a window, or None."""
    h = number(h)
    if h==DOCK:
        dock = next((a.processIdentifier() for a in AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.dock")),0)
        return program_of(dock) if dock else None
    if h in known:
        return known[h][0]
    pid = owner(h)
    return learn(pid).get(h) if pid else None


@functools.lru_cache(512)
def born(h):
    """A window never changes its program."""
    got = listed().get(h) or listed(True).get(h)
    if not got:
        raise LookupError
    return got[0]


def owner(h):
    h = number(h)
    if h in known:
        return known[h][2]
    try:
        return born(h) if h>0 else 0
    except LookupError:
        return 0


def title(h):
    if number(h)==DOCK:
        return "Dock"
    t = thing(h)
    name = str(ask(t,"AXTitle") or "") if t is not None else ""
    return (name or quartz.app(owner(h))[1])[:300]


def document(h):
    """The file or folder a window is about, as a path."""
    from Foundation import NSURL
    t = thing(h)
    got = ask(t,"AXDocument") if t is not None else None
    url = NSURL.URLWithString_(str(got)) if got else None
    return str(url.path()) if url and url.isFileURL() else ""


def kind(h):
    h = number(h)
    if h==DOCK:
        return "shell_traywnd"
    bundle = quartz.app(owner(h))[0]
    if bundle in TERMINALS:
        return "consolewindowclass"
    if bundle=="com.apple.finder":
        return "cabinetwclass" if thing(h) is not None else "progman"
    if bundle in ("com.apple.Spotlight","com.raycast.macos","com.runningwithcrayons.Alfred"):       # where programs are found and started, as from the Start menu
        return "windows.ui.core.corewindow"
    return "shell_traywnd" if bundle=="com.apple.dock" else bundle.lower() or "unknown"


def bounds(h):
    h = number(h)
    got = listed().get(h)
    if got:
        return got[1]
    t = thing(h)
    if t is None:
        return 0,0,0,0
    from uia import box
    return box(ask(t,"AXPosition"),ask(t,"AXSize"))


def everywhere():
    return 0,0,*system.screen()


def hidden(h):
    t = thing(h)
    return bool(t is not None and ask(t,"AXMinimized"))


def windows():
    """Normal app windows, front to back, never Zenglide or the desktop."""
    mine,shown = os.getpid(),listed()
    front_ = [h for h,(pid,(a,b,r,d),_,level,alpha) in shown.items() if level==0 and pid!=mine and alpha>0 and r-a>60 and d-b>40]
    out,seen = [],{}
    for pid in dict.fromkeys(shown[h][0] for h in front_):
        seen[pid] = learn(pid) if quartz.trusted() else {}
    for h in front_:
        # A program's helper windows (shadows, bars) are on the screen too, but it does not call them windows.
        if h in seen[shown[h][0]] or not seen[shown[h][0]] and shown[h][2]:
            out.append(h)
    if quartz.trusted():
        for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications():
            pid = a.processIdentifier()
            if a.activationPolicy()==0 and pid!=mine:
                out += [h for h,t in (seen[pid] if pid in seen else learn(pid)).items() if h not in out and ask(t,"AXMinimized")]
    return [h for h in out if kind(h) not in SHELL]


def front():
    """The window the keyboard belongs to. Ours, when that is one of ours."""
    wrong,app = A.AXUIElementCopyAttributeValue(A.AXUIElementCreateSystemWide(),"AXFocusedApplication",None)
    if not wrong and app is not None:
        _,pid = A.AXUIElementGetPid(app,None)
        for name in ("AXFocusedWindow","AXMainWindow"):
            t = ask(program_of(pid),name)
            if t is not None and quartz.number_of:
                bad,h = quartz.number_of(t,None)
                if not bad and h:
                    known[int(h)] = t,time.monotonic(),pid
                    return int(h)
    return next((h for h,(pid,_,_,level,alpha) in listed().items() if level==0 and alpha>0),0)


def front_window():
    h = front()
    return h if h and owner(h)!=os.getpid() and kind(h) not in SHELL else None


def under(px,py):
    """The window at a spot."""
    mine = os.getpid()
    for h,(pid,(a,b,r,d),_,level,alpha) in listed().items():
        if pid!=mine and alpha>0 and a<=px<r and b<=py<d and (level==0 or level in (8,101)):
            return h
        if pid!=mine and level==20 and a<=px<r and b<=py<d and quartz.app(pid)[0]=="com.apple.dock" and d-b<system.screen()[1]/3:
            return DOCK
    return 0


class Desk:
    """Answers the few questions the shared code asks of a desktop, under the names Windows gives them."""
    GetForegroundWindow = staticmethod(front)

    @staticmethod
    def IsWindow(h):
        h = number(h)
        return h==DOCK or h>0 and (h in listed() or h in listed(True) and thing(h) is not None)

    @staticmethod
    def IsWindowVisible(h):
        ours = AppKit.NSApp() and threading.current_thread() is threading.main_thread() and AppKit.NSApp().windowWithWindowNumber_(number(h))
        return bool(ours.isVisible()) if ours else number(h) in listed()

    @staticmethod
    def IsIconic(h):
        return hidden(h)

    @staticmethod
    def GetWindow(h,_):
        return 0

    @staticmethod
    def GetAncestor(h,_):
        return number(h)

    @staticmethod
    def WindowFromPoint(p):
        return under(p.x,p.y)

    @staticmethod
    def GetDlgItem(h,_):
        return 0

    @staticmethod
    def ShowWindow(h,how):
        t = thing(h)
        if t is None:
            return
        if how==6:
            minimize(h)
        elif how==3:
            a,b,r,d = (v/quartz.dots() for v in system.desk())
            A.AXUIElementSetAttributeValue(t,"AXPosition",A.AXValueCreate(A.kAXValueCGPointType,Q.CGPointMake(a,b)))
            A.AXUIElementSetAttributeValue(t,"AXSize",A.AXValueCreate(A.kAXValueCGSizeType,Q.CGSizeMake(r-a,d-b)))
        else:
            A.AXUIElementSetAttributeValue(t,"AXMinimized",False)


u = Desk


def snap(box,options,h):
    """A picture of a part of the screen. The Mac's own quick way first, then the program that comes with it."""
    a,b,r,d = box
    k = quartz.dots()
    area = Q.CGRectMake(a/k,b/k,(r-a)/k,(d-b)/k)
    try:
        got = Q.CGWindowListCreateImage(area,options,h,Q.kCGWindowImageBoundsIgnoreFraming)
        im = got and quartz.picture(got)
        if im:
            return im
    except AttributeError:
        pass
    with tempfile.TemporaryDirectory() as room:
        file = os.path.join(room,"a.png")
        one = options==Q.kCGWindowListOptionIncludingWindow
        subprocess.run(["screencapture","-x","-o",*(["-l",str(h)] if one else ["-R",f"{a/k},{b/k},{(r-a)/k},{(d-b)/k}"]),file],capture_output=True,timeout=10)
        try:
            with Image.open(file) as im:
                im = im.convert("RGB")
        except OSError:
            raise RuntimeError("Your Mac doesn't let me see the screen yet. In System Settings, Privacy & Security, Screen Recording, switch Zenglide on and open it again.") from None
    if one:
        x,y,*_ = bounds(h)
        return im.crop((a-x,b-y,r-x,d-y))
    return im


def grab(box):
    """What a part of the screen looks like now, without Zenglide's own windows."""
    from layers import Surface
    mine = next((h for h,(pid,*_) in reversed(listed().items()) if pid==os.getpid()),0)
    below = mine and Q.kCGWindowListOptionOnScreenBelowWindow
    return snap(box,below or Q.kCGWindowListOptionOnScreenOnly,mine)


def behind(h,box):
    """Picture a window that other windows cover, so the user can keep working on top."""
    return snap(box,Q.kCGWindowListOptionIncludingWindow,number(h))


def taskbar():
    return DOCK


def shut(h):
    """Ask a window to close, as its own red button does."""
    t = thing(h)
    button = ask(t,"AXCloseButton") if t is not None else None
    if button is None or A.AXUIElementPerformAction(button,"AXPress"):
        raise RuntimeError(f"{title(h)} has no close button")


def minimize(h):
    t = thing(h)
    if t is not None:
        A.AXUIElementSetAttributeValue(t,"AXMinimized",True)


def popups(h):
    """Open menus and dialogs that belong to a window. Sheets are part of their window here, so only loose ones count."""
    pid,out = owner(h),[]
    for o,(p,_,_,level,alpha) in listed().items():
        if p==pid and o!=number(h) and level in (3,8) and alpha>0 and (o in known or o in learn(pid)):
            out.append(o)
    return out[:4]


# ---- keys ----------------------------------------------------------------------------

CODES = {"enter":36,"tab":48,"space":49,"backspace":51,"esc":53,"delete":117,"home":115,"end":119,"pageup":116,"pagedown":121,"left":123,"right":124,"down":125,"up":126,"insert":114,"menu":110,
         "capslock":57,"f1":122,"f2":120,"f3":99,"f4":118,"f5":96,"f6":97,"f7":98,"f8":100,"f9":101,"f10":109,"f11":103,"f12":111,"f13":105,"f14":107,"f15":113,"f16":106,"f17":64,"f18":79,"f19":80,"f20":90}
MEDIA = {"volumeup":0,"volumedown":1,"mute":7,"playpause":16,"nexttrack":17,"prevtrack":18}
US = dict(zip("asdfhgzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.",range(48)))
MODS = {"win":(55,Q.kCGEventFlagMaskCommand),"ctrl":(59,Q.kCGEventFlagMaskControl),"alt":(58,Q.kCGEventFlagMaskAlternate),"shift":(56,Q.kCGEventFlagMaskShift)}


@functools.cache
def letters_():
    """Which key gives which letter on the user's own keyboard."""
    found = {}
    for code in range(51):
        e = Q.CGEventCreateKeyboardEvent(None,code,True)
        Q.CGEventSetFlags(e,0)
        got = Q.CGEventKeyboardGetUnicodeString(e,4,None,None)
        text = got[1] if isinstance(got,tuple) else got
        if text and len(str(text))==1 and str(text).isprintable():
            found.setdefault(str(text).lower(),code)
    return {**{ch:code for ch,code in US.items() if ch!="\0"},**found}


def translate(held,name,where=""):
    """A Windows shortcut as this Mac wants it: (modifiers, key)."""
    held,terminal,finder = set(held),where=="consolewindowclass",where=="cabinetwclass"
    simple = {(frozenset({"alt"}),"f4"):({"win"},"q"),(frozenset({"alt"}),"left"):({"win"},"["),(frozenset({"alt"}),"right"):({"win"},"]"),(frozenset(),"f5"):({"win"},"r"),
              (frozenset({"ctrl"}),"f5"):({"win","shift"},"r"),(frozenset({"ctrl"}),"y"):({"win","shift"},"z"),(frozenset({"ctrl"}),"home"):({"win"},"up"),(frozenset({"ctrl"}),"end"):({"win"},"down"),
              (frozenset({"ctrl","shift"}),"home"):({"win","shift"},"up"),(frozenset({"ctrl","shift"}),"end"):({"win","shift"},"down"),(frozenset(),"printscreen"):({"win","shift"},"3"),
              (frozenset({"win"}),"i"):({"win"},"i"),(frozenset({"alt"}),"tab"):({"win"},"tab"),(frozenset({"win"}),None):({"win"},"space"),(frozenset({"ctrl"}),"j"):({"win","alt"},"l")}
    if finder and not held and name in ("delete","enter","f2"):
        return {"delete":({"win"},"backspace"),"enter":({"win"},"down"),"f2":(set(),"enter")}[name]
    if finder and held=={"alt"} and name=="up":
        return {"win"},"up"
    if terminal:
        if held=={"ctrl","shift"} and name in ("c","v","t","n","w","f"):
            return {"win"},name
        return held,name
    hit = simple.get((frozenset(held),name))
    if hit:
        return hit
    if name in ("home","end") and held<={"shift"}:
        return {"win",*held},"left" if name=="home" else "right"
    if "ctrl" in held and name in ("left","right","backspace","delete"):
        return held-{"ctrl"}|{"alt"},name
    if "ctrl" in held and name!="tab":
        return held-{"ctrl"}|{"win"},name
    return held,name


def spell(keys,where=""):
    """One way of writing a shortcut, in Windows' words, so that every check on what is pressed sees through the Mac's own ones.

    It goes by what translate() really presses, with every combination that does the same."""
    text = spelling(keys)
    *held,name = text.split("+")
    if held and name:
        real,key = translate(set(held),name,where)
        if name in ("backspace","delete") and ("win" in held or "win" in real):
            return "shift+delete" if {"alt","shift"}&set(held) else "delete"       # Command+Option+Delete skips the Trash.
        if key=="enter" and {"win","ctrl"}&real:
            return "ctrl+enter"
        if where=="cabinetwclass" and "win" in real and key in ("down","o"):
            return "enter"                  # Both open what is selected in the Finder.
    text = {"win+backspace":"delete","win+down":"enter","win+o":"enter","win+q":"alt+f4"}.get(text,text)
    return re.sub(r"^win\+(?=(?:shift\+)?[a-z]$)","ctrl+",text)


class Hands(Grip):
    active = staticmethod(front)
    cursor = staticmethod(system.cursor)

    @staticmethod
    def idle():
        return Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState,0xffffffff)

    def busy(self):
        flags = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateHIDSystemState)
        return bool(flags&(Q.kCGEventFlagMaskCommand|Q.kCGEventFlagMaskControl|Q.kCGEventFlagMaskAlternate|Q.kCGEventFlagMaskShift)
                    or any(Q.CGEventSourceButtonState(Q.kCGEventSourceStateHIDSystemState,b) for b in (0,1)))

    def covered(self,px,py):
        from layers import Surface
        shown = listed()
        for s in list(Surface.all):
            got = shown.get(s.hwnd)
            if got and got[4]>0 and s.solid(px-got[1][0],py-got[1][1]):
                return True
        return False

    def front(self,h):
        t = thing(h)
        if t is None:
            return False
        for i in range(6):
            if front()==number(h):
                return True
            app = program_of(owner(h))
            if ask(t,"AXMinimized"):
                A.AXUIElementSetAttributeValue(t,"AXMinimized",False)
            A.AXUIElementSetAttributeValue(app,"AXFrontmost",True)
            A.AXUIElementSetAttributeValue(t,"AXMain",True)
            A.AXUIElementPerformAction(t,"AXRaise")
            if i==3:
                system.run("open","-a",quartz.app(owner(h))[2])
            self.pause(.09)
        return front()==number(h)

    @staticmethod
    def allowed():
        if not quartz.trusted():
            raise RuntimeError("Your Mac doesn't let me use the keyboard and mouse yet. In System Settings, Privacy & Security, Accessibility, switch Zenglide on and open it again.")

    def press(self,held,name):
        self.allowed()
        if name in MEDIA and not held:
            for down in (True,False):
                e = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                    14,(0,0),0xa00 if down else 0xb00,0,0,None,8,MEDIA[name]<<16|(0xa if down else 0xb)<<8,-1)
                Q.CGEventPost(Q.kCGHIDEventTap,e.CGEvent())
            return
        h = front()
        held,name = translate(held,name,kind(h) if h else "")
        board = letters_()
        name = {"plus":"=","minus":"-"}.get(name,name)
        code = CODES.get(name,board.get(name)) if name else None
        if name and code is None:
            raise RuntimeError(f"This keyboard has no key for {name}")
        flags = 0
        order = [MODS[m] for m in MODS if m in held]
        for key,bit in order:
            flags |= bit
            self.post(key,True,flags)
        if name:
            more = Q.kCGEventFlagMaskNumericPad|Q.kCGEventFlagMaskSecondaryFn if name in ("left","right","up","down") else Q.kCGEventFlagMaskSecondaryFn if name in ("home","end","pageup","pagedown","delete") or re.fullmatch(r"f\d+",name) else 0
            self.post(code,True,flags|more)
            self.post(code,False,flags|more)
        for key,bit in reversed(order):
            flags &= ~bit
            self.post(key,False,flags)

    @staticmethod
    def post(code,down,flags,text=None):
        e = Q.CGEventCreateKeyboardEvent(None,code,down)
        Q.CGEventSetFlags(e,flags)
        if text is not None:
            Q.CGEventKeyboardSetUnicodeString(e,len(text.encode("utf-16-le"))//2,text)
        Q.CGEventPost(Q.kCGSessionEventTap,e)
        time.sleep(.002)

    def letters(self,text):
        self.allowed()
        for part in re.findall(r"[\n\t]|[^\n\t]{1,12}",text):
            code = {"\n":36,"\t":48}.get(part,0)
            for down in (True,False):
                self.post(code,down,0,None if code else part)
            time.sleep(.004)

    def point(self,px,py,dragging=False):
        self.allowed()
        k = quartz.dots()
        e = Q.CGEventCreateMouseEvent(None,Q.kCGEventLeftMouseDragged if dragging else Q.kCGEventMouseMoved,(px/k,py/k),Q.kCGMouseButtonLeft)
        Q.CGEventPost(Q.kCGHIDEventTap,e)

    def button(self,px,py,which,down,count):
        k = quartz.dots()
        kinds = {"left":(Q.kCGEventLeftMouseDown,Q.kCGEventLeftMouseUp,0),"right":(Q.kCGEventRightMouseDown,Q.kCGEventRightMouseUp,1),"middle":(Q.kCGEventOtherMouseDown,Q.kCGEventOtherMouseUp,2)}[which]
        e = Q.CGEventCreateMouseEvent(None,kinds[0 if down else 1],(px/k,py/k),kinds[2])
        Q.CGEventSetIntegerValueField(e,Q.kCGMouseEventClickState,count)
        Q.CGEventPost(Q.kCGHIDEventTap,e)
        time.sleep(.012)

    def turn(self,amount):
        for _ in range(abs(amount)):
            Q.CGEventPost(Q.kCGHIDEventTap,Q.CGEventCreateScrollWheelEvent(None,Q.kCGScrollEventUnitLine,1,-4 if amount>0 else 4))
            time.sleep(.008)


# ---- apps ----------------------------------------------------------------------------

class Apps(Known):
    """Everything in the Applications folders."""
    def load(self):
        try:
            for home in ("/Applications","/System/Applications","/System/Applications/Utilities",str(Path.home()/"Applications"),"/System/Cryptexes/App/System/Applications","/System/Library/CoreServices"):
                for file in sorted([*Path(home).glob("*.app"),*Path(home).glob("*/*.app")]) if os.path.isdir(home) else ():
                    if "CoreServices" in home and file.stem!="Finder":
                        continue
                    said = AppKit.NSFileManager.defaultManager().displayNameAtPath_(str(file))      # its name in the user's language
                    for name in {file.stem,str(said).removesuffix(".app")}:
                        self.names.setdefault(plain(name),(name,str(file)))
        finally:
            self.ready.set()

    @staticmethod
    def launch(app):
        if subprocess.run(["open","-a",app[1]],capture_output=True,timeout=20).returncode:
            raise RuntimeError(f"The Mac could not open {app[0]}")


def show_folder(name):
    import store
    place = {"RecycleBinFolder":Path.home()/".Trash","MyComputerFolder":Path("/")}.get(name) or store.known({"Personal":"Documents","My Pictures":"Pictures","My Music":"Music","My Video":"Videos"}.get(name,name))
    if not system.start(place):
        raise RuntimeError("The Mac could not open that folder")


def program(h):
    return quartz.app(owner(h))[2]


def installed(name):
    """Where a browser that is not open yet lives, or nothing."""
    space = AppKit.NSWorkspace.sharedWorkspace()
    for bundle in (b for b,n in BROWSERS.items() if n==name):
        url = space.URLForApplicationWithBundleIdentifier_(bundle)
        if url:
            return str(url.path())
    return ""


def browsers(only=""):
    """[(window, program)] of the open browser windows, the one in use first."""
    names = [(h,BROWSERS.get(quartz.app(owner(h))[0],"")) for h in windows()]
    return [(h,program(h)) for h,name in names if name and (not only or name==only)]


def tabs(path,urls):
    """Several pages at once, each in its own tab."""
    urls = [v for v in urls if re.match(r"https?://[^\s]+$",v,re.I)]
    if urls:
        system.run("open","-a",path,*urls)


def browse(url,path="",fresh=False,person=""):
    """Open a web address, in the browser at path or else in the user's usual one. Only http and https."""
    if not re.match(r"https?://[^\s]+$",url,re.I):
        raise ValueError("Only web addresses can be opened")
    if path and not (fresh and os.path.basename(path).startswith("Safari")):
        args = ["open","-n","-a",path,"--args",*([f"--profile-directory={person}"] if person else []),*(["--new-window"] if fresh else []),url] if fresh or person else ["open","-a",path,url]
        if subprocess.run(args,capture_output=True,timeout=20).returncode==0:
            return
    if not system.start(url):
        raise RuntimeError("The Mac could not open that address")
