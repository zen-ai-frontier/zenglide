"""Everything small that only Windows knows. mac/ and linux/ hold a file of the same name for theirs, so the rest of the app is shared."""
import ctypes as c
from ctypes import wintypes as w
import locale
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
import winreg

NAME,SETTINGS = "Windows","Windows Settings"
REGULAR,BOLD = "segoeui.ttf","seguisb.ttf"              # for drawing
FACE,STRONG = "Segoe UI","Segoe UI Semibold"            # for Tk
ENGINE = "sherpa-onnx-c-api.dll","onnxruntime.dll"
THREADED = True                                         # windows may be moved from any thread
MODEL_RULES = ""                                        # what the AI must know about this system on top of the rest
u = c.windll.user32


# ---- the screen ----------------------------------------------------------------------

def aware():
    """Real pixels on every display. Must run before the first window."""
    try:
        if u.SetProcessDpiAwarenessContext(c.c_void_p(-4)):
            return
    except AttributeError:
        pass
    u.SetProcessDPIAware()


def window():
    c.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Zenglide")     # Or the taskbar calls it Python.
    return tk.Tk()


def look(any_):
    """What a new window needs to have soft edges. Nothing special on Windows."""
    return {}


def permissions(say):
    """Windows asks for nothing more."""


def scale(root):
    return root.winfo_fpixels("1i")/96


def screen():
    return u.GetSystemMetrics(0),u.GetSystemMetrics(1)


def desk():
    """(left, top, right, bottom) of the main screen without the taskbar, or None."""
    r = w.RECT()
    return (r.left,r.top,r.right,r.bottom) if u.SystemParametersInfoW(48,0,c.byref(r),0) else None


def lively():
    """Windows can be told to go without animations."""
    moves = w.BOOL(True)
    u.SystemParametersInfoW(0x1042,0,c.byref(moves),0)
    return bool(moves.value)


def cursor():
    spot = w.POINT()
    u.GetCursorPos(c.byref(spot))
    return spot.x,spot.y


def flush():
    """Wait for the display's next refresh. True when there is nothing to wait for."""
    return c.windll.dwmapi.DwmFlush()


def smooth(on):
    """One-millisecond timers, only while something moves."""
    (c.windll.winmm.timeBeginPeriod if on else c.windll.winmm.timeEndPeriod)(1)


def hurry():
    """Stay smooth when other programs keep every core busy."""
    kernel = c.windll.kernel32
    kernel.GetCurrentThread.restype = w.HANDLE
    kernel.SetThreadPriority(w.HANDLE(kernel.GetCurrentThread()),2)


# ---- our own windows -----------------------------------------------------------------

def frame(win):
    return u.GetAncestor(win.winfo_id(),2)


def aside(hwnd):
    """Never takes the keyboard from the app in use."""
    u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000080)


def top(hwnd):
    u.SetWindowPos(hwnd,c.c_void_p(-1),0,0,0,0,0x13)


def glass(win,key):
    """Clicks go straight through it. False when that isn't possible."""
    win.attributes("-transparentcolor",key)
    win.update_idletasks()
    hwnd = frame(win)
    # WS_EX_TRANSPARENT | LAYERED | NOACTIVATE | TOOLWINDOW
    u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x080800A0)
    win.deiconify()
    win.update_idletasks()
    return u.GetWindowLongW(hwnd,-20)&0x08080020==0x08080020


def dress(win):
    hwnd = frame(win)
    # Round corners and a soft shadow from Windows 11. Windows 10 ignores this and shows square ones.
    for key,value in ((33,2),(20,1),(34,0x362b26)):
        v = c.c_int(value)
        c.windll.dwmapi.DwmSetWindowAttribute(c.c_void_p(hwnd),key,c.byref(v),4)
    # A window without a frame has no taskbar button unless asked for, and people lose windows that have none.
    u.SetWindowLongW(c.c_void_p(hwnd),-20,u.GetWindowLongW(c.c_void_p(hwnd),-20)&~0x80|0x40000)


def unseen(on,before):
    """Keep our own windows out of pictures of the screen. Takes and returns the ones that are hidden so far."""
    mine = set()
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        pid = w.DWORD()
        u.GetWindowThreadProcessId(w.HWND(h),c.byref(pid))
        if pid.value==os.getpid() and u.IsWindowVisible(w.HWND(h)):
            mine.add(h)
        return True
    if on:
        u.EnumWindows(visit,0)
    for h in (mine-before if on else before):
        u.SetWindowDisplayAffinity(w.HWND(h),0x11 if on else 0)
    if not on:
        return set()
    if mine-before:
        for _ in range(2):
            flush()
    return before|mine


# ---- the computer --------------------------------------------------------------------

def escape():
    return bool(u.GetAsyncKeyState(27)&0x8000)


def lock():
    u.LockWorkStation()


def locked():
    """The lock screen is up. Whoever is talking then may not be the user."""
    own = c.WinDLL("user32")
    own.OpenInputDesktop.restype = c.c_void_p
    there = own.OpenInputDesktop(0,False,0x100)
    if there:
        own.CloseDesktop(c.c_void_p(there))
    return not there


def awake(on,who=""):
    """A sleeping PC finishes nothing."""
    c.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def language():
    """'en_US', or nothing."""
    return locale.windows_locale.get(c.windll.kernel32.GetUserDefaultUILanguage(),"")


def memory():
    """GB in this PC."""
    class Status(c.Structure):
        _fields_ = [("size",c.c_ulong),("load",c.c_ulong)]+[(x,c.c_ulonglong) for x in "abcdefg"]
    got = Status(size=c.sizeof(Status))
    return got.a/2**30 if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(got)) else 0.


def play(tune):
    """A short sound, from the bytes of a wav file."""
    import winsound
    try:
        winsound.PlaySound(tune,winsound.SND_MEMORY|winsound.SND_NODEFAULT)
    except RuntimeError:
        pass


def start(what,args=None):
    """Open a file, an address or a program the way a double click does. False when Windows would not."""
    return c.windll.shell32.ShellExecuteW(None,"open",str(what),args,None,1)>32


def alert(text):
    u.MessageBoxW(None,text,"Zenglide",16)


class Blob(c.Structure):
    _fields_ = [("size",w.DWORD),("data",c.c_void_p)]


def crypt(raw,lock):
    """Encrypted by Windows so only this user on this PC can read it, or back again."""
    api = c.WinDLL("crypt32",use_last_error=True)
    buf = c.create_string_buffer(raw,len(raw))
    out = Blob()
    call = api.CryptProtectData if lock else api.CryptUnprotectData
    if not call(c.byref(Blob(len(raw),c.addressof(buf))),None,None,None,None,1,c.byref(out)):
        raise OSError("Windows could not do that")
    try:
        return c.string_at(out.data,out.size)
    finally:
        free = c.WinDLL("kernel32").LocalFree
        free.argtypes = [c.c_void_p]
        free(out.data)


# ---- what opens what ------------------------------------------------------------------

def opener(end):
    """The program that opens files with this ending, "" when nobody knows, or None when Windows calls the ending dangerous."""
    try:
        if c.windll.shlwapi.AssocIsDangerous(c.c_wchar_p(end)):
            return None
        size,app = c.c_ulong(1024),c.create_unicode_buffer(1024)
        if c.windll.shlwapi.AssocQueryStringW(0,2,c.c_wchar_p(end),None,app,c.byref(size))==0:
            return Path(app.value).stem.lower()
    except OSError:
        pass
    return ""


def executable(entry):
    """Runs although its name doesn't say so. Not on Windows, where the ending decides."""
    return False


def folders(hwnd):
    """The folders open in an Explorer window, one for each of its tabs. None when Windows does not say."""
    ask = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;(New-Object -ComObject Shell.Application).Windows()|"
           f"?{{$_.HWND -eq {int(hwnd)}}}|%{{$_.Document.Folder.Self.Path}}")
    try:
        got = subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",ask],capture_output=True,timeout=6,creationflags=0x08000000)
        return [x.strip() for x in got.stdout.decode("utf-8","replace").splitlines() if x.strip()] or None
    except (OSError,subprocess.SubprocessError):
        return None


def registered(stem):
    """An app Windows can start by this name alone."""
    for root in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:
            winreg.CloseKey(winreg.OpenKey(root,rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{stem}.exe"))
            return True
        except (OSError,ValueError):
            pass
    return False


# ---- this program --------------------------------------------------------------------

HIDDEN = {"creationflags":0x08000000}                   # no black window for a helper


def me():
    """What starts another copy of this program."""
    exe = Path(sys.executable)
    return [str(exe)] if exe.stem.lower()=="zenglide" else [str(exe.with_name("pythonw.exe")),"-E","-P",str(Path(sys.argv[0]).resolve())]


def parts():
    """Where the files are that come with the app."""
    return Path(sys.argv[0]).resolve().parent


def alone(args,env):
    """Start something that lives on when we close."""
    for flags in (0x01000208,0x208):
        try:
            subprocess.Popen(args,env=env,creationflags=flags,close_fds=True,cwd=str(Path.home()),
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass


class Limits(c.Structure):
    _fields_ = [("a",c.c_longlong*2),("flags",w.DWORD),("b",c.c_size_t*2),("c",w.DWORD),("d",c.c_size_t),("e",w.DWORD*2),("f",c.c_ulonglong*6),("g",c.c_size_t*4)]


def tied(process):
    """Everything this program starts ends together with us, however we end."""
    k = c.WinDLL("kernel32")
    k.CreateJobObjectW.restype = c.c_void_p
    job = k.CreateJobObjectW(None,None)
    k.SetInformationJobObject(c.c_void_p(job),9,c.byref(Limits(flags=0x2000)),c.sizeof(Limits))
    k.AssignProcessToJobObject(c.c_void_p(job),c.c_void_p(int(process._handle)))
    return job


def untie(process,job):
    """End it, with all it started."""
    c.WinDLL("kernel32").TerminateJobObject(c.c_void_p(job),1) if job else process.kill()


def gone(process,seconds):
    """Wait until that program has closed."""
    k = c.WinDLL("kernel32")
    k.OpenProcess.restype = c.c_void_p
    there = k.OpenProcess(0x100000,False,process)
    if not there:
        return True
    over = k.WaitForSingleObject(c.c_void_p(there),int(seconds*1000))==0
    k.CloseHandle(c.c_void_p(there))
    return over


def speech(where):
    """The library that runs the speech models."""
    os.add_dll_directory(str(where))
    c.WinDLL(str(where/ENGINE[1]))
    return c.CDLL(str(where/ENGINE[0]))


def claude():
    """The settings folders of the Claude app on this PC. It has two homes, depending on how it was installed."""
    local,roam = Path(os.environ.get("LOCALAPPDATA","")),Path(os.environ.get("APPDATA",""))
    return [p for p in (*local.glob("Packages/Claude_*/LocalCache/Roaming/Claude"),roam/"Claude") if p.is_dir()]
