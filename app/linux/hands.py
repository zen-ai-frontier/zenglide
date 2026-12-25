"""Windows, apps, keyboard and mouse on Linux with X11. Built to share the computer with its user."""
import ctypes as c
import functools
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from PIL import Image,ImageGrab
import system
import x
from apps import Halt,Known,plain
from grip import Grip,spelling as spell
from x import D,X

# The app speaks of windows by the kinds that Windows has. These are the ones here that behave the same.
TERMINALS = re.compile(r"term|konsole|alacritty|kitty|ptyxis|kgx|console|tilix|terminator|guake|yakuake|ghostty|foot|rxvt|^st(?:$|[^a-z])|warp|^hyper|tabby|^rio$|contour|^wave|cool-retro|terminology|sakura|guake|tilda|^zutty",re.I)
FILERS = re.compile(r"nautilus|nemo|thunar|dolphin|pcmanfm|caja|org\.gnome\.files",re.I)
STARTERS = re.compile(r"krunner|rofi|dmenu|wofi|ulauncher|albert|appfinder|xfrun|synapse|gnome-do|kupfer",re.I)       # typed there, a command runs
SHELL = {"progman","workerw","shell_traywnd"}
BROWSERS = {"chrome.exe":("google-chrome","google-chrome-stable","chrome"),"chromium.exe":("chromium","chromium-browser"),"firefox.exe":("firefox","firefox-esr"),"msedge.exe":("microsoft-edge","microsoft-edge-stable","msedge"),
            "brave.exe":("brave-browser","brave"),"opera.exe":("opera",),"vivaldi.exe":("vivaldi","vivaldi-stable"),"librewolf.exe":("librewolf",),"zen.exe":("zen-browser","zen")}


def number(h):
    """Shared code sometimes wraps a window's number."""
    return getattr(h,"value",h) or 0


def title(h):
    return (x.prop(h,"_NET_WM_NAME",True) or x.prop(h,"WM_NAME",True)).decode("utf-8","replace")[:300]


def called(h):
    """The name an app gives its windows: 'google-chrome'."""
    return x.prop(h,"WM_CLASS",True).decode("utf-8","replace").strip("\0").split("\0")[-1].lower()


shells = {}


def shell(pid):
    """Commands run in this program: something it started has a terminal of its own. Names can't tell all of them."""
    if not pid:
        return False
    when,was = shells.get(pid,(0,False))
    if time.monotonic()-when<5:
        return was
    def tty(n):
        with open(f"/proc/{n}/stat",encoding="utf-8",errors="ignore") as f:
            return int(f.read().rsplit(")",1)[1].split()[4])
    found = False
    try:
        own = tty(pid)
        for task in os.listdir(f"/proc/{pid}/task"):
            with open(f"/proc/{pid}/task/{task}/children",encoding="utf-8") as f:
                for child in f.read().split():
                    try:
                        n = tty(child)
                    except (OSError,ValueError,IndexError):
                        continue
                    found = found or n!=own and 136<=(n>>8&0xfff)<=143
    except (OSError,ValueError,IndexError):
        pass
    if len(shells)>300:
        shells.clear()
    shells[pid] = time.monotonic(),found
    return found


def inner_shell(h):
    return not browser(h) and shell(owner(h))


def kind(h):
    kinds = x.prop(h,"_NET_WM_WINDOW_TYPE")
    if kinds and kinds[0]==x.atom("_NET_WM_WINDOW_TYPE_DOCK"):
        return "shell_traywnd"
    if kinds and kinds[0]==x.atom("_NET_WM_WINDOW_TYPE_DESKTOP"):
        return "progman"
    name = called(h)
    return "windows.ui.core.corewindow" if STARTERS.search(name) else "consolewindowclass" if TERMINALS.search(name) else "cabinetwclass" if FILERS.search(name) else name


def owner(h):
    return (x.prop(h,"_NET_WM_PID") or [0])[0]


def bounds(h):
    """The visible frame, without the shadow that some apps draw around themselves."""
    a,b,r,d = x.place(h)
    out = x.prop(h,"_NET_FRAME_EXTENTS")
    own = x.prop(h,"_GTK_FRAME_EXTENTS")
    if len(own)==4:
        return a+own[0],b+own[2],r-own[1],d-own[3]
    return (a-out[0],b-out[2],r+out[1],d+out[3]) if len(out)==4 else (a,b,r,d)


def everywhere():
    a = x.attributes(x.ROOT)
    return 0,0,a.width,a.height


def every():
    """All windows the desktop manages, front to back."""
    return list(reversed(x.prop(x.ROOT,"_NET_CLIENT_LIST_STACKING") or x.prop(x.ROOT,"_NET_CLIENT_LIST")))


def windows():
    """Normal app windows, front to back, never Zenglide or the desktop."""
    return [h for h in every() if owner(h)!=os.getpid() and x.atom("_NET_WM_STATE_SKIP_TASKBAR") not in x.prop(h,"_NET_WM_STATE") and kind(h) not in SHELL and title(h)]


def front():
    return (x.prop(x.ROOT,"_NET_ACTIVE_WINDOW") or [0])[0]


def front_window():
    h = front()
    return h if h and owner(h)!=os.getpid() and kind(h) not in SHELL and title(h) else None


def hidden(h):
    return x.atom("_NET_WM_STATE_HIDDEN") in x.prop(h,"_NET_WM_STATE")


def under(px,py):
    """The window at a spot, ours too."""
    with x.lock:
        root,parent,kids,n = x.L(),x.L(),x.P(),c.c_uint()
        X.XQueryTree(D,x.ROOT,c.byref(root),c.byref(parent),c.byref(kids),c.byref(n))
        found = list(c.cast(kids,c.POINTER(x.L))[:n.value]) if kids else []
        if kids:
            X.XFree(kids)
        clients = {top(h):h for h in every()}
        for h in reversed(found):
            a = x.attributes(h)
            if a and a.state==2 and a.kind==1 and a.x<=px<a.x+a.width and a.y<=py<a.y+a.height and h in clients:
                return clients[h]
    return 0


def top(h):
    """The frame the window manager put around a window."""
    root,parent,kids,n = x.L(),x.L(),x.P(),c.c_uint()
    while X.XQueryTree(D,h,c.byref(root),c.byref(parent),c.byref(kids),c.byref(n)):
        if kids:
            X.XFree(kids)
        if parent.value in (0,root.value):
            return h
        h = parent.value
    return h


class Desk:
    """Answers the few questions the shared code asks of a desktop, under the names Windows gives them."""
    GetForegroundWindow = staticmethod(front)

    @staticmethod
    def IsWindow(h):
        return number(h) in every()

    @staticmethod
    def IsWindowVisible(h):
        a = x.attributes(number(h))
        return bool(a and a.state==2)

    @staticmethod
    def IsIconic(h):
        return hidden(number(h))

    @staticmethod
    def GetWindow(h,_):
        return (x.prop(number(h),"WM_TRANSIENT_FOR") or [0])[0]

    @staticmethod
    def GetAncestor(h,what):
        h = number(h)
        while what==3 and h and Desk.GetWindow(h,4) not in (0,h,x.ROOT):
            h = Desk.GetWindow(h,4)
        return h

    @staticmethod
    def WindowFromPoint(p):
        return under(p.x,p.y)

    @staticmethod
    def GetDlgItem(h,_):
        return 0

    @staticmethod
    def ShowWindow(h,how):
        h = number(h)
        if how==6:
            minimize(h)
        elif how==3:
            x.tell(h,"_NET_WM_STATE",1,x.atom("_NET_WM_STATE_MAXIMIZED_VERT"),x.atom("_NET_WM_STATE_MAXIMIZED_HORZ"),2)
        else:
            x.tell(h,"_NET_ACTIVE_WINDOW",2,0,0)


u = Desk


def grab(box):
    """What a part of the screen looks like now."""
    return ImageGrab.grab(bbox=tuple(box),xdisplay="").convert("RGB")


def taskbar():
    return None


def shut(h):
    """Ask a window to close, as its own x does."""
    x.tell(h,"_NET_CLOSE_WINDOW",0,2)


def minimize(h):
    with x.lock:
        X.XIconifyWindow(D,h,X.XDefaultScreen(D))
        X.XFlush(D)


def behind(h,box):
    """Picture a window that other windows cover, so the user can keep working on top."""
    if x.COMP is not None and x.clear():
        with x.lock:
            frame = top(h)
            a = x.attributes(frame)
            pixmap = x.COMP.XCompositeNameWindowPixmap(D,frame)
            try:
                got = pixmap and x.image(pixmap,0,0,a.width,a.height)
            finally:
                if pixmap:
                    X.XFreePixmap(D,pixmap)
            if got:
                return got.crop((box[0]-a.x,box[1]-a.y,box[2]-a.x,box[3]-a.y))
    return grab(box)


def popups(h):
    """Open dialogs that belong to a window."""
    return [o for o in every() if o!=h and Desk.GetWindow(o,4)==h and Desk.IsWindowVisible(o)][:4]


# ---- keys ----------------------------------------------------------------------------

SYMS = {"enter":0xff0d,"tab":0xff09,"esc":0xff1b,"space":0x20,"backspace":0xff08,"delete":0xffff,"insert":0xff63,"home":0xff50,"end":0xff57,"pageup":0xff55,"pagedown":0xff56,
        "left":0xff51,"up":0xff52,"right":0xff53,"down":0xff54,"menu":0xff67,"capslock":0xffe5,"printscreen":0xff61,"plus":0x2b,"minus":0x2d,
        "volumeup":0x1008ff13,"volumedown":0x1008ff11,"mute":0x1008ff12,"playpause":0x1008ff14,"nexttrack":0x1008ff17,"prevtrack":0x1008ff16,
        "ctrl":0xffe3,"shift":0xffe1,"alt":0xffe9,"win":0xffeb,**{f"f{i}":0xffbd+i for i in range(1,25)}}


def sym(name):
    if name in SYMS:
        return SYMS[name]
    n = ord(name)
    return n if n<256 else 0x1000000|n


class Board:
    """Which key gives which letter. Letters the keyboard lacks borrow a key that has none."""
    def __init__(self):
        lo,hi,per = c.c_int(),c.c_int(),c.c_int()
        with x.lock:
            X.XDisplayKeycodes(D,c.byref(lo),c.byref(hi))
            n = hi.value-lo.value+1
            got = X.XGetKeyboardMapping(D,lo.value,n,c.byref(per))
            all_ = list(c.cast(got,c.POINTER(x.L))[:n*per.value])
            X.XFree(got)
        self.keys,self.spare,self.per = {},[],per.value
        for i in range(n):
            row = all_[i*per.value:(i+1)*per.value]
            if not any(row):
                self.spare.append(lo.value+i)
            for level,s in enumerate(row[:2]):
                if s:
                    self.keys.setdefault(s,(lo.value+i,level))
            if row[0] and not row[1] and 97<=row[0]<=122:       # one name for a letter key means both sizes
                self.keys.setdefault(row[0]-32,(lo.value+i,1))
        self.lent = {}

    def lend(self,syms):
        """Give a few letters a key for now. Apps need a moment to hear of it."""
        new = [s for s in dict.fromkeys(syms) if s not in self.keys and s not in self.lent]
        if not new:
            return
        room = self.spare[-12:]
        if len(self.lent)+len(new)>len(room):
            self.lent = {}
            new = [s for s in dict.fromkeys(syms) if s not in self.keys]
        for s in new[:len(room)]:
            code = room[len(self.lent)]
            row = (x.L*self.per)(*[s]*self.per)
            X.XChangeKeyboardMapping(D,code,self.per,row,1)
            self.lent[s] = code
        X.XSync(D,0)
        time.sleep(.12)

    def give_back(self):
        if self.lent:
            for code in self.lent.values():
                X.XChangeKeyboardMapping(D,code,self.per,(x.L*self.per)(),1)
            X.XSync(D,0)
            self.lent = {}


class Hands(Grip):
    idle = staticmethod(x.idle)
    active = staticmethod(front)
    cursor = staticmethod(system.cursor)

    def busy(self):
        return bool(x.pointer()[2]&(1|4|8|64|0x700))

    def covered(self,px,py):
        from layers import Surface
        for s in list(Surface.all):
            a = x.attributes(s.frame)
            if a and a.state==2 and s.solid(px-a.x,py-a.y):
                return True
        return False

    def front(self,h):
        for _ in range(5):
            if front()==h:
                return True
            x.tell(h,"_NET_ACTIVE_WINDOW",2,0,0)
            self.pause(.08)
        return front()==h

    @staticmethod
    def tap(code,down):
        if not x.TST:
            raise RuntimeError("Zenglide needs libXtst to press keys here.")
        x.TST.XTestFakeKeyEvent(D,code,int(down),0)

    def press(self,held,name):
        with x.lock:
            board = Board()
            codes = [X.XKeysymToKeycode(D,sym(m)) for m in held]
            if name:
                code,level = board.keys.get(sym(name),(0,0))
                if not code:
                    raise RuntimeError(f"This keyboard has no key for {name}")
                shift = X.XKeysymToKeycode(D,SYMS["shift"])
                codes += ([shift] if level and shift not in codes else [])+[code]
            for code in codes:
                self.tap(code,True)
            for code in reversed(codes):
                self.tap(code,False)
            X.XSync(D,0)

    def letters(self,text):
        with x.lock:
            board = Board()
            shift = X.XKeysymToKeycode(D,SYMS["shift"])
            caps = bool(x.pointer()[2]&2)
            try:
                rare = 0
                for ch in text:
                    s = {"\n":0xff0d,"\t":0xff09}.get(ch) or sym(ch)
                    if s not in board.keys:
                        i = text.index(ch,rare) if ch in text[rare:] else 0
                        board.lend([sym(o) for o in list(dict.fromkeys(o for o in text[i:] if sym(o) not in board.keys and o not in "\n\t"))[:10]])
                    code,level = board.keys.get(s) or (board.lent[s],0)
                    if caps and ch.isalpha() and s in board.keys and ch.upper()!=ch.lower():
                        level = 1-level
                    if level:
                        self.tap(shift,True)
                    self.tap(code,True)
                    self.tap(code,False)
                    if level:
                        self.tap(shift,False)
                X.XSync(D,0)
            finally:
                if board.lent:
                    time.sleep(.15)             # The app still has to read the last ones.
                    board.give_back()

    def point(self,px,py,dragging=False):
        with x.lock:
            x.TST.XTestFakeMotionEvent(D,-1,round(px),round(py),0)
            X.XSync(D,0)

    def button(self,px,py,which,down,count):
        with x.lock:
            x.TST.XTestFakeButtonEvent(D,{"left":1,"middle":2,"right":3}[which],int(down),0)
            X.XSync(D,0)

    def turn(self,amount):
        with x.lock:
            for _ in range(abs(amount)):
                for down in (1,0):
                    x.TST.XTestFakeButtonEvent(D,5 if amount>0 else 4,down,0)
            X.XSync(D,0)


# ---- apps ----------------------------------------------------------------------------

def homes():
    data = [os.environ.get("XDG_DATA_HOME") or str(Path.home()/".local/share"),*(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"),
            "/var/lib/flatpak/exports/share",str(Path.home()/".local/share/flatpak/exports/share"),"/var/lib/snapd/desktop"]
    return [Path(d)/"applications" for d in dict.fromkeys(data)]


def entry(file):
    """What a .desktop file says about its app."""
    got,inside = {},False
    for line in file.read_text(encoding="utf-8",errors="replace").splitlines():
        if line.startswith("["):
            inside = line.strip()=="[Desktop Entry]"
        elif inside and "=" in line:
            k,v = line.split("=",1)
            got.setdefault(k.strip(),v.strip())
    return got


class Apps(Known):
    """Everything in the applications menu."""
    def load(self):
        try:
            language = system.language()
            for home in homes():
                for file in sorted(home.rglob("*.desktop")) if home.is_dir() else ():
                    try:
                        got = entry(file)
                    except OSError:
                        continue
                    if got.get("Type")!="Application" or got.get("NoDisplay")=="true" or got.get("Hidden")=="true" or not got.get("Exec"):
                        continue
                    for key in ("Name",f"Name[{language}]",f"Name[{language.split('_')[0]}]"):
                        if got.get(key):
                            self.names.setdefault(plain(got[key]),(got[key],str(file)))
        finally:
            self.ready.set()

    @staticmethod
    def launch(app):
        file = Path(app[1])
        import shlex
        got = entry(file)
        args = [a for a in shlex.split(got["Exec"]) if not re.fullmatch(r"%[a-zA-Z]",a)]
        if args and len(speaking(args[0]))>1 and system.run(*speaking(args[0]),*args[1:]):
            return
        if system.run("gio","launch",str(file)) or system.run("gtk-launch",file.stem):
            return
        if got.get("Terminal")=="true" or not args or not system.run(*args):
            raise RuntimeError(f"Linux could not open {app[0]}")


def show_folder(name):
    import store
    place = store.known({"Personal":"Documents","My Pictures":"Pictures","My Music":"Music","My Video":"Videos"}.get(name,name)) if name not in ("RecycleBinFolder",) else "trash:///"
    if not system.start(place):
        raise RuntimeError("Linux could not open that folder")


@functools.lru_cache(64)
def exe(pid):
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return ""


def browser(h):
    """'chrome.exe' and the like for a browser's window, or nothing."""
    name = called(h)
    return next((k for k,names in BROWSERS.items() if any(name==n or name.startswith(n) for n in names) or name.replace(" ","-") in names or "firefox" in name and k=="firefox.exe"),"")


def speaking(path):
    """Chrome and its relatives only describe their pages to other programs when they are started this way. An open one ignores it."""
    name = os.path.basename(path)
    return [path,"--force-renderer-accessibility"] if any(name.startswith(n) for k,names in BROWSERS.items() if k not in ("firefox.exe","librewolf.exe","zen.exe") for n in names) else [path]


def installed(name):
    return next((p for p in map(shutil.which,BROWSERS.get(name,())) if p),"")


def program(h):
    return installed(browser(h)) or exe(owner(h))


def browsers(only=""):
    """[(window, program)] of the open browser windows, the one in use first."""
    return [(h,program(h)) for h in windows() if browser(h) and (not only or browser(h)==only)]


def tabs(path,urls):
    """Several pages at once, each in its own tab."""
    urls = [v for v in urls if re.match(r"https?://[^\s]+$",v,re.I)]
    if urls:
        subprocess.Popen([*speaking(path),*urls],env=system.outside(),start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def usual():
    """The user's usual browser, when it is one that has to be started in a special way."""
    try:
        name = subprocess.run(["xdg-settings","get","default-web-browser"],env=system.outside(),capture_output=True,text=True,timeout=4).stdout.strip().removesuffix(".desktop")
    except (OSError,subprocess.SubprocessError):
        return ""
    path = shutil.which(name) if name else None
    return path if path and len(speaking(path))>1 else ""


def browse(url,path="",fresh=False,person=""):
    """Open a web address, in the browser at path or else in the user's usual one. Only http and https."""
    if not re.match(r"https?://[^\s]+$",url,re.I):
        raise ValueError("Only web addresses can be opened")
    path = path or usual()
    if path:
        try:
            subprocess.Popen([*speaking(path),*([f"--profile-directory={person}"] if person else []),*(["--new-window"] if fresh else []),url],env=system.outside(),start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    if not system.start(url):
        raise RuntimeError("Linux could not open that address")
