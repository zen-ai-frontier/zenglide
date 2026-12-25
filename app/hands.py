"""Windows, apps, keyboard and mouse for the agent. Built to share the PC with its user.

The mouse is borrowed for a few milliseconds and put back. Each burst goes through one
SendInput call, which Windows never interleaves with the user's own keys.
"""
import ctypes as c
from ctypes import wintypes as w
import json
import os
import re
import subprocess
import time
import winreg
from PIL import Image,ImageGrab
import system
from apps import Halt,Known,plain
from sense import KNOWN

u,k = c.WinDLL("user32"),c.WinDLL("kernel32")
k.GetTickCount.restype = w.DWORD      # Signed, it goes negative after 25 days without a restart.
u.GetForegroundWindow.restype = u.GetAncestor.restype = u.WindowFromPoint.restype = w.HWND
u.GetAncestor.argtypes = [w.HWND,w.UINT]
u.WindowFromPoint.argtypes = [w.POINT]
k.OpenProcess.restype = w.HANDLE
u.GetWindow.argtypes,u.GetWindow.restype = [w.HWND,w.UINT],w.HWND
for name in ("IsIconic","IsWindow","IsWindowVisible","IsWindowEnabled","SetForegroundWindow","GetWindowTextLengthW"):
    getattr(u,name).argtypes = [w.HWND]
u.ShowWindow.argtypes = [w.HWND,c.c_int]
u.GetWindowTextW.argtypes = u.GetClassNameW.argtypes = [w.HWND,w.LPWSTR,c.c_int]
u.GetWindowThreadProcessId.argtypes = [w.HWND,c.POINTER(w.DWORD)]
SHELL = {"progman","workerw","shell_traywnd","shell_secondarytraywnd","windows.ui.core.corewindow",
         "xamlexplorerhostislandwindow","topleveltiledwindowforislands"}
MARK = 0x5A44  # tags our own input


class Mouse(c.Structure):
    _fields_ = [("x",c.c_long),("y",c.c_long),("data",c.c_long),("flags",w.DWORD),("time",w.DWORD),("extra",c.c_size_t)]
class Key(c.Structure):
    _fields_ = [("vk",w.WORD),("scan",w.WORD),("flags",w.DWORD),("time",w.DWORD),("extra",c.c_size_t)]
class Input(c.Structure):
    class U(c.Union):
        _fields_ = [("mouse",Mouse),("key",Key)]
    _anonymous_ = ("u",)
    _fields_ = [("type",w.DWORD),("u",U)]
class LastInput(c.Structure):
    _fields_ = [("size",w.UINT),("time",w.DWORD)]


VK = {"enter":13,"return":13,"tab":9,"esc":27,"escape":27,"space":32,"backspace":8,"delete":46,"del":46,
      "insert":45,"home":36,"end":35,"pageup":33,"pagedown":34,"left":37,"up":38,"right":39,"down":40,
      "ctrl":17,"control":17,"shift":16,"alt":18,"win":91,"windows":91,"cmd":91,"menu":93,"apps":93,
      "capslock":20,"printscreen":44,"prtsc":44,"volumeup":175,"volumedown":174,"mute":173,"volumemute":173,
      "playpause":179,"nexttrack":176,"prevtrack":177,"plus":187,"=":187,"-":189,"minus":189,",":188,".":190,
      "/":191,";":186,"'":222,"[":219,"]":221,"\\":220,"`":192}
VK.update({f"f{i}":111+i for i in range(1,25)})
VK.update({ch:ord(ch.upper()) for ch in "abcdefghijklmnopqrstuvwxyz0123456789"})
EXTENDED = {33,34,35,36,37,38,39,40,44,45,46,91,93,173,174,175,176,177,179}
MODIFIERS = {16,17,18,91}


def key(vk,up=False):
    return Input(type=1,key=Key(vk,u.MapVirtualKeyW(vk,0),(2 if up else 0)|(1 if vk in EXTENDED else 0),0,MARK))


def chord(keys):
    """'ctrl+shift+t' to events. Raises ValueError on a key it does not know."""
    parts = [p.strip().lower() for p in re.split(r"\+(?!$)",keys) if p.strip()]
    if not parts or any(p not in VK and p!="+" for p in parts):
        raise ValueError(f"Unknown key {keys!r}")
    codes = [187 if p=="+" else VK[p] for p in parts]
    return [key(v) for v in codes]+[key(v,True) for v in reversed(codes)]


NAMES = {}
for _name,_vk in VK.items():
    NAMES.setdefault(_vk,_name)


def spell(keys,where=""):
    """One way to write each shortcut, read exactly as chord() presses it, so a check never sees something else.

    Modifiers come first (win, ctrl, alt, shift), then one key. Raises ValueError for anything that is not that."""
    parts = [p.strip().lower() for p in re.split(r"\+(?!$)",keys) if p.strip()]
    if not parts or any(p not in VK and p!="+" for p in parts):
        raise ValueError(f"Unknown key {keys!r}")
    codes = [187 if p=="+" else VK[p] for p in parts]
    if any(v not in MODIFIERS for v in codes[:-1]):
        raise ValueError("Press one key or shortcut at a time, with ctrl, alt, shift or win before the key")
    held = [name for name,vk in (("win",91),("ctrl",17),("alt",18),("shift",16)) if vk in codes]
    return "+".join(held+([] if codes[-1] in MODIFIERS else [NAMES[codes[-1]]]))


def letters(text):
    events = []
    for ch in text.replace("\r\n","\n"):
        if ch in "\n\t":
            events += [key(13 if ch=="\n" else 9),key(13 if ch=="\n" else 9,True)]
            continue
        raw = ch.encode("utf-16-le")
        units = [int.from_bytes(raw[i:i+2],"little") for i in range(0,len(raw),2)]
        events += [Input(type=1,key=Key(0,x,4,0,MARK)) for x in units]
        events += [Input(type=1,key=Key(0,x,6,0,MARK)) for x in units]
    return events


def title(hwnd):
    buf = c.create_unicode_buffer(300)
    u.GetWindowTextW(hwnd,buf,300)
    return buf.value


def kind(hwnd):
    buf = c.create_unicode_buffer(128)
    u.GetClassNameW(hwnd,buf,128)
    return buf.value.lower()


def owner(hwnd):
    pid = w.DWORD()
    u.GetWindowThreadProcessId(hwnd,c.byref(pid))
    return pid.value


def bounds(hwnd):
    """The visible frame, without the invisible resize border."""
    r = w.RECT()
    if c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(hwnd),9,c.byref(r),c.sizeof(r)):
        u.GetWindowRect(w.HWND(hwnd),c.byref(r))
    return r.left,r.top,r.right,r.bottom


def cloaked(hwnd):
    flag = w.DWORD()
    c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(hwnd),14,c.byref(flag),4)
    return bool(flag.value)


def windows():
    """Normal app windows, front to back, never Zenglide or the desktop."""
    found = []
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        if (u.IsWindowVisible(h) and title(h) and owner(h)!=os.getpid() and not cloaked(h)
                and not u.GetWindowLongW(h,-20)&0x80 and kind(h) not in SHELL):
            found.append(h)
        return True
    u.EnumWindows(visit,0)
    return found


def front_window():
    h = u.GetForegroundWindow()
    return h if h and owner(h)!=os.getpid() and kind(h) not in SHELL and title(h) else None


def everywhere():
    """(left, top, width, height) of all monitors together."""
    return tuple(u.GetSystemMetrics(n) for n in (76,77,78,79))


def grab(box):
    """What a part of the screen looks like now."""
    return ImageGrab.grab(bbox=box,all_screens=True).convert("RGB")


def taskbar():
    return u.FindWindowW("Shell_TrayWnd",None)


def shut(hwnd):
    """Ask a window to close, as its own x does."""
    u.PostMessageW(w.HWND(hwnd),0x112,0xF060,0)


def minimize(hwnd):
    u.PostMessageW(w.HWND(hwnd),0x112,0xF020,0)


def behind(hwnd,box):
    """Picture a window that other windows cover, so the user can keep working on top."""
    r = w.RECT()
    u.GetWindowRect(w.HWND(hwnd),c.byref(r))
    width,height = r.right-r.left,r.bottom-r.top
    g = c.WinDLL("gdi32")       # Private copy, so these return types stay out of other modules.
    g.CreateCompatibleDC.restype = g.CreateDIBSection.restype = c.c_void_p
    dc = g.CreateCompatibleDC(None)
    header = (c.c_int*10)(40,width,-height,0x200001,0,0,0,0,0,0)
    bits = c.c_void_p()
    bmp = g.CreateDIBSection(c.c_void_p(dc),c.byref(header),0,c.byref(bits),None,0)
    try:
        g.SelectObject.restype = c.c_void_p
        old = g.SelectObject(c.c_void_p(dc),c.c_void_p(bmp))
        u.PrintWindow(w.HWND(hwnd),c.c_void_p(dc),2)
        image = Image.frombuffer("RGB",(width,height),c.string_at(bits,width*height*4),"raw","BGRX",0,1)
        g.SelectObject(c.c_void_p(dc),c.c_void_p(old))
    finally:
        g.DeleteObject(c.c_void_p(bmp))
        g.DeleteDC(c.c_void_p(dc))
    return image.crop((box[0]-r.left,box[1]-r.top,box[2]-r.left,box[3]-r.top))


def popups(hwnd):
    """Open menus and dialogs that belong to the same app."""
    found = []
    pid = owner(hwnd) if hwnd else 0
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        if h==hwnd:
            return False
        if (u.IsWindowVisible(h) and not cloaked(h) and (kind(h)=="#32768"
                or owner(h)==pid and (u.GetWindow(h,4) or not title(h)))
                and kind(h) not in SHELL):
            a,b,r,d = bounds(h)
            if r-a>8 and d-b>8:
                found.append(h)
        return True
    u.EnumWindows(visit,0)
    return found[:4]


class Hands:
    def __init__(self,stopped=lambda:False,clear_way=lambda x,y:None):
        self.stopped,self.clear_way = stopped,clear_way
        self.sent = self.user = 0
        self.esc = 0.

    # ---- sharing the PC ---------------------------------------------------------

    def send(self,events):
        if self.stopped():
            raise Halt()
        if any(e.type==1 and e.key.vk==27 for e in events):
            self.esc = time.monotonic()
        self.quiet()  # Remember real activity before our own input hides it.
        batch = (Input*len(events))(*events)
        if u.SendInput(len(events),batch,c.sizeof(Input))!=len(events):
            raise RuntimeError("Windows blocked the input. That window may run as administrator.")
        self.sent = k.GetTickCount()

    def quiet(self):
        """Milliseconds since the user last touched anything, ignoring our own input."""
        info = LastInput(c.sizeof(LastInput))
        u.GetLastInputInfo(c.byref(info))
        if info.time>self.sent+40:
            self.user = info.time
        return (k.GetTickCount()-self.user)&0xffffffff if self.user else 60000

    def sharing(self):
        return self.quiet()<1500

    def pause(self,seconds):
        until = time.monotonic()+seconds
        while time.monotonic()<until:
            if self.stopped():
                raise Halt()
            time.sleep(min(.02,max(0,until-time.monotonic())))

    def gap(self,typing=False):
        """Wait briefly for a natural gap, so nothing lands in the middle of the user's own work."""
        until = time.monotonic()+2.5
        while time.monotonic()<until:
            held = [v for v in (1,2,16,17,18,91,92) if u.GetAsyncKeyState(v)&0x8000]
            if not held and (not typing or self.quiet()>350):
                return
            self.pause(.02)

    # ---- windows and apps -------------------------------------------------------

    def front(self,hwnd):
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd,9)
        for attempt in range(4):
            if u.GetForegroundWindow()==hwnd:
                return True
            if attempt:
                # Windows lets the last process that sent input change the foreground.
                self.send([Input(type=0,mouse=Mouse(0,0,0,1,0,MARK))])
            u.SetForegroundWindow(hwnd)
            self.pause(.03+.04*attempt)
        return u.GetForegroundWindow()==hwnd

    def keys(self,text):
        self.gap()
        self.send(chord(text))

    def type(self,text,window=None,slow=False):
        """Quick bursts, only ever into the given window. slow sends one letter at a time,
        for editors that lose or repeat letters in a burst."""
        self.gap(typing=True)
        held = [v for v in (16,17,18,91,92) if u.GetAsyncKeyState(v)&0x8000]
        if held:
            self.send([key(v,True) for v in held])      # Or the text would run as shortcuts.
        size = 1 if slow else 60
        for i in range(0,len(text),size):
            if window and u.GetForegroundWindow()!=window and not self.front(window):
                raise RuntimeError("another window came to the front while typing")
            self.send(letters(text[i:i+size]))
            self.pause(.02 if slow else .012)

    def mouse(self,x,y,flags=(),data=0,settle=.018,hold=None):
        """Go there, act, and give the pointer back where the user had it."""
        self.gap()
        under = u.WindowFromPoint(w.POINT(int(x),int(y)))
        if under and owner(under)==os.getpid():
            self.clear_way(x,y)
            self.pause(.09)
        was = w.POINT()
        u.GetCursorPos(c.byref(was))
        sx,sy = u.GetSystemMetrics(76),u.GetSystemMetrics(77)
        sw,sh = u.GetSystemMetrics(78),u.GetSystemMetrics(79)
        def go(px,py):
            return Input(type=0,mouse=Mouse(int((px-sx+.5)*65536/sw),int((py-sy+.5)*65536/sh),0,0xC001,0,MARK))
        self.send([go(x,y)])
        try:
            time.sleep(settle)
            if hold:
                hold(go)
            elif flags:
                self.send([Input(type=0,mouse=Mouse(0,0,data,f,0,MARK)) for f in flags])
            time.sleep(settle)
        finally:
            u.SetCursorPos(was.x,was.y)
            self.sent = k.GetTickCount()

    def click(self,x,y,button="left",count=1):
        down,up = {"left":(2,4),"right":(8,16),"middle":(32,64)}[button]
        self.mouse(x,y,(down,up)*count)

    def wheel(self,x,y,amount):
        """Positive scrolls down."""
        for _ in range(abs(amount)):
            self.mouse(x,y,(0x800,),-120 if amount>0 else 120,settle=.006)

    def drag(self,x,y,x2,y2):
        def path(go):
            self.send([Input(type=0,mouse=Mouse(0,0,0,2,0,MARK))])
            try:
                for i in range(1,19):
                    t = i/18
                    t = t*t*(3-2*t)
                    self.send([go(x+(x2-x)*t,y+(y2-y)*t)])
                    time.sleep(.012)
                time.sleep(.05)
            finally:
                batch = (Input*1)(Input(type=0,mouse=Mouse(0,0,0,4,0,MARK)))
                u.SendInput(1,batch,c.sizeof(Input))
        self.mouse(x,y,hold=path)


class Apps(Known):
    """The Start menu list."""
    def load(self):
        try:
            out = subprocess.run(["powershell","-NoProfile","-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Get-StartApps|ConvertTo-Json -Compress"],
                capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW).stdout
            for app in json.loads(out.decode("utf-8")):
                self.names.setdefault(plain(app["Name"]),(app["Name"],app["AppID"]))
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            pass  # The agent can still use the Start menu itself.
        finally:
            self.ready.set()

    @staticmethod
    def launch(app):
        result = c.windll.shell32.ShellExecuteW(None,"open","shell:AppsFolder\\"+app[1],None,None,1)
        if result<=32:
            raise RuntimeError(f"Windows could not open {app[0]}")


def show_folder(name):
    if c.windll.shell32.ShellExecuteW(None,"open","explorer.exe","shell:"+name,None,1)<=32:
        raise RuntimeError("Windows could not open that folder")


def program(hwnd):
    """The file a window's program was started from."""
    handle = k.OpenProcess(0x1000,False,owner(hwnd))
    if not handle:
        return ""
    try:
        buf,size = c.create_unicode_buffer(1024),w.DWORD(1024)
        return buf.value if k.QueryFullProcessImageNameW(w.HANDLE(handle),0,buf,c.byref(size)) else ""
    finally:
        k.CloseHandle(w.HANDLE(handle))


def installed(exe):
    """Where a browser that is not open yet lives, or nothing."""
    for root in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:
            found = winreg.QueryValue(root,"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\"+exe).strip('"')
            if os.path.isfile(found):
                return found
        except OSError:
            continue
    return ""


def browsers(only=""):
    """[(window, program)] of the open browser windows, the one in use first."""
    found = []
    for h in windows():
        if kind(h).startswith(("chrome_widgetwin","mozillawindowclass")):
            path = program(h)
            name = os.path.basename(path).lower()
            if name==only or not only and name in KNOWN:
                found.append((h,path))
    return found


def tabs(path,urls):
    """Several pages at once, each in its own tab."""
    urls = [x for x in urls if re.match(r"https?://[^\s]+$",x,re.I)]
    if urls:
        subprocess.Popen([path,*urls],close_fds=True)


def browse(url,path="",fresh=False,person=""):
    """Open a web address, in the browser at path or else in the user's usual one. Only http and https."""
    if not re.match(r"https?://[^\s]+$",url,re.I):
        raise ValueError("Only web addresses can be opened")
    if path:
        try:
            subprocess.Popen([path,*([f"--profile-directory={person}"] if person else []),*(["--new-window"] if fresh else []),url],close_fds=True)
            return
        except OSError:
            pass                    # Moved or not allowed. Windows knows another way.
    if c.windll.shell32.ShellExecuteW(None,"open",url,None,None,1)<=32:
        raise RuntimeError("Windows could not open that address")
