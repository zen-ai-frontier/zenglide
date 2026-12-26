"""Everything small that only Linux knows."""
import ctypes as c
import functools
import locale
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
import x
from lockbox import crypt

NAME,SETTINGS = "Linux","your system's settings"
HERE = Path(getattr(sys,"_MEIPASS","") or Path(sys.argv[0]).resolve().parent)
ENGINE = "libsherpa-onnx-c-api.so","libonnxruntime.so"
THREADED = True
HIDDEN = {}
MODEL_RULES = """
This computer runs Linux, not Windows. Shortcuts are the usual Linux ones, and win is the Super key. In a terminal copy and paste are ctrl+shift+c and ctrl+shift+v.
Settings pages: wifi, bluetooth, display, sound, power, notifications, keyboard, mouse, printers, background, users, about."""


@functools.cache
def face(bold):
    """A good font that is on this computer."""
    for name in ("Inter","Ubuntu","Cantarell","Noto Sans","Open Sans","DejaVu Sans","sans"):
        try:
            got = subprocess.run(["fc-match","-f","%{family[0]}|%{file}",name+(":semibold" if bold else ":regular")],capture_output=True,text=True,timeout=5).stdout.split("|")
        except (OSError,subprocess.SubprocessError):
            break
        if len(got)==2 and (got[0].startswith(name) or name=="sans") and got[1].lower().endswith((".ttf",".otf",".ttc")):
            return got
    for file in Path("/usr/share/fonts").rglob("*.[to]tf"):
        return ["sans",str(file)]
    raise RuntimeError("Zenglide needs a font. Install fonts-dejavu or another one.")


REGULAR,BOLD = face(False)[1],face(True)[1]
FACE = STRONG = face(False)[0]


# ---- the screen ----------------------------------------------------------------------

def aware():
    pass


class Root(tk.Toplevel):
    """The main window, on a screen kind with room for soft edges. Tk only allows that for a second window, so the first stays hidden behind it."""
    def __init__(self):
        self.first = tk.Tk(className="Zenglide")
        self.first.withdraw()
        super().__init__(self.first,**look(self.first))
        self.report_callback_exception = self.first.report_callback_exception

    def destroy(self):
        super().destroy()
        if self.first:
            first,self.first = self.first,None
            first.destroy()


def look(any_):
    """What a new window needs to have soft edges."""
    if x.D and x.deep() and any("truecolor 32" in " ".join(map(str,v)) for v in any_.winfo_visualsavailable() or []):
        return {"visual":"truecolor 32","colormap":"new"}
    return {}


def window():
    if not x.D:
        raise RuntimeError("Zenglide needs a graphical desktop.")
    return Root()


def scale(root):
    """Desktops tell their text size in Xft.dpi."""
    got = root.winfo_fpixels("1i")/96
    try:
        got = float(root.option_get("dpi","Xft") or 0)/96 or got
    except (tk.TclError,ValueError):
        pass
    return max(1,min(4,got))


def screen():
    a = x.attributes(x.ROOT)
    left,top,right,bottom = monitor() or (0,0,a.width,a.height)
    return right,bottom


@functools.cache
def randr():
    return x.lib("libXrandr.so.2")


class Monitor(c.Structure):
    _fields_ = [("name",x.L),("primary",c.c_int),("auto",c.c_int),("outputs",c.c_int),("x",c.c_int),("y",c.c_int),("w",c.c_int),("h",c.c_int),("mw",c.c_int),("mh",c.c_int),("out",x.P)]


def monitor():
    """The main screen among several."""
    api = randr()
    if api is None:
        return None
    try:
        api.XRRGetMonitors.restype,api.XRRGetMonitors.argtypes = c.POINTER(Monitor),[x.P,x.L,c.c_int,c.POINTER(c.c_int)]
    except AttributeError:
        return None
    api.XRRFreeMonitors.argtypes = [c.POINTER(Monitor)]
    n = c.c_int()
    with x.lock:
        got = api.XRRGetMonitors(x.D,x.ROOT,1,c.byref(n))
        if not got:
            return None
        try:
            m = next((got[i] for i in range(n.value) if got[i].primary),got[0] if n.value else None)
            return m and (m.x,m.y,m.x+m.w,m.y+m.h)
        finally:
            api.XRRFreeMonitors(got)


def desk():
    """(left, top, right, bottom) of the main screen without the panels, or None."""
    m,area = monitor(),x.prop(x.ROOT,"_NET_WORKAREA")
    if len(area)<4:
        return m
    a,b,wide,high = area[:4]
    if not m:
        return a,b,a+wide,b+high
    got = max(a,m[0]),max(b,m[1]),min(a+wide,m[2]),min(b+high,m[3])
    return got if got[2]>got[0] and got[3]>got[1] else m


def lively():
    """People can ask their desktop to go without animations."""
    try:
        return "false" not in subprocess.run(["gsettings","get","org.gnome.desktop.interface","enable-animations"],capture_output=True,text=True,timeout=2).stdout
    except (OSError,subprocess.SubprocessError):
        return True


def cursor():
    return x.pointer()[:2]


def flush():
    """X does not say when the screen refreshes, so the caller waits a moment itself."""
    return True


def smooth(on):
    pass


def hurry():
    pass


# ---- our own windows -----------------------------------------------------------------

def frame(win):
    win.update_idletasks()
    return int(win.wm_frame(),16) or win.winfo_id()


def aside(hwnd):
    """Windows without a frame never take the keyboard by themselves here."""


def top(hwnd):
    with x.lock:
        x.X.XRaiseWindow(x.D,hwnd)
        x.X.XFlush(x.D)


def glass(win,key):
    """Nothing is drawn on this one here: each picture has a window of its own."""
    return True


def dress(win):
    pass


def unseen(on,before):
    """Windows are pictured one by one here, so ours are not in the picture."""
    return set()


# ---- the computer --------------------------------------------------------------------

def escape():
    if not x.D:
        return False
    with x.lock:
        down = c.create_string_buffer(32)
        x.X.XQueryKeymap(x.D,down)
        code = x.X.XKeysymToKeycode(x.D,0xff1b)
    return bool(down.raw[code//8]>>(code%8)&1)


def run(*args):
    """Start a program and leave it alone. False when it isn't there."""
    if not shutil.which(args[0]):
        return False
    try:
        subprocess.Popen(args,env=outside(),start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def outside():
    """Other programs must not get the libraries that came in our own package."""
    env = dict(os.environ)
    for name in ("LD_LIBRARY_PATH",):
        env.pop(name,None)
        if env.get(name+"_ORIG"):
            env[name] = env.pop(name+"_ORIG")
    for name in ("TCL_LIBRARY","TK_LIBRARY"):
        if getattr(sys,"frozen",False):
            env.pop(name,None)
    return env


def lock():
    run("loginctl","lock-session") or run("xdg-screensaver","lock")


seen = [0.,False]


def locked():
    """The lock screen is up. Whoever is talking then may not be the user."""
    if time.monotonic()-seen[0]>2:
        seen[0] = time.monotonic()
        said = []
        for ask in (["loginctl","show-session",os.environ.get("XDG_SESSION_ID","self"),"-p","LockedHint","--value"],      # Not every lock screen tells both.
                    ["gdbus","call","--session","--timeout","1","--dest","org.freedesktop.ScreenSaver","--object-path","/org/freedesktop/ScreenSaver","--method","org.freedesktop.ScreenSaver.GetActive"]):
            try:
                got = subprocess.run(ask,capture_output=True,text=True,timeout=2,env=outside())
            except (OSError,subprocess.SubprocessError):
                continue
            word = got.stdout.strip().strip("(),").lower() if got.returncode==0 else ""
            if word in ("yes","true","no","false"):
                said.append(word in ("yes","true"))
            if any(said):
                break
        if said:
            seen[1] = any(said)             # Without any answer, what was known last still counts.
    return seen[1]


keeper = {}


def awake(on,who=""):
    """A sleeping computer finishes nothing. Each who has its own say."""
    if who in keeper:
        keeper.pop(who).terminate()
    if on and shutil.which("systemd-inhibit"):
        keeper[who] = (subprocess.Popen(["systemd-inhibit","--what=idle:sleep","--who=Zenglide","--why=Finishing something for you","sleep","10800"],env=outside(),
                                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))


def language():
    """'en_US', or nothing."""
    return (locale.getlocale()[0] or os.environ.get("LANG","")).split(".")[0].replace("C","").strip() or ""


def memory():
    """GB in this computer."""
    return os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")/2**30


def play(tune):
    """A short sound, from the bytes of a wav file."""
    from loud import play as sound
    threading.Thread(target=sound,args=(tune,),daemon=True).start()


def start(what,args=None):
    """Open a file, a folder or an address with its usual app, or a page of the settings."""
    what = str(what)
    if what.startswith("settings:"):
        page = what[9:].split("|")
        return run("gnome-control-center",*[p for p in page[:1] if p]) or run("systemsettings",*[p for p in page[1:2] if p]) or run("xfce4-settings-manager") or run("cinnamon-settings",*[p for p in page[:1] if p]) or run("mate-control-center")
    return run("xdg-open",what) or run("gio","open",what)


def alert(text):
    if not (run("zenity","--error","--title=Zenglide","--text="+text) or run("kdialog","--error",text) or run("notify-send","Zenglide",text)):
        print(text,file=sys.stderr)


def permissions(say):
    """What the user should know about this desktop, once."""
    if x.WAYLAND:
        say("Your desktop uses Wayland, which doesn't let one app work in another. I can talk, research, and handle files, but clicking and typing in most apps needs a session with X11. "
            "Many systems let you pick that with the small gear on the sign-in screen.")


# ---- what opens what ------------------------------------------------------------------

def opener(end):
    """The program that opens files with this ending, or ""."""
    import mimetypes
    kind = mimetypes.guess_type("a"+end)[0]
    if not kind:
        return ""
    if "executable" in kind or "script" in kind and "postscript" not in kind or "x-sh" in kind:
        return None
    try:
        got = subprocess.run(["xdg-mime","query","default",kind],capture_output=True,text=True,timeout=3,env=outside()).stdout.strip()
    except (OSError,subprocess.SubprocessError):
        return ""
    return got.removesuffix(".desktop").split(".")[-1].lower()


def executable(entry):
    """Runs although its name doesn't say so."""
    try:
        if not entry.is_file() or not os.access(entry.path,os.X_OK):
            return False
        with open(entry.path,"rb") as f:
            head = f.read(4)
        return head[:2]==b"#!" or head==b"\x7fELF"          # On some drives everything is marked as a program, pictures too.
    except OSError:
        return True


def folders(hwnd):
    """The folder a file window shows, going by its title. None when that isn't sure."""
    import hands
    import store
    title = hands.title(hwnd)
    name = title.split(" — ")[0].split(" - ")[0].strip()
    if name.startswith("/") and os.path.isdir(name):
        return [name]
    for f in store.FOLDERS:
        if store.known(f).name==name:
            return [str(store.known(f))]
    return [str(Path.home())] if name in ("Home",Path.home().name) else None


def registered(stem):
    """An app that can be started by this name alone."""
    return shutil.which(stem) is not None


# ---- this program --------------------------------------------------------------------

def me():
    """What starts another copy of this program."""
    if getattr(sys,"frozen",False):
        return [os.environ.get("APPIMAGE") or sys.executable]
    return [sys.executable,"-E","-P",str(Path(sys.argv[0]).resolve())]


def parts():
    """Where the files are that come with the app."""
    return HERE


def alone(args,env):
    """Start something that lives on when we close."""
    subprocess.Popen(args,env=env,start_new_session=True,cwd=str(Path.home()),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def tied(process):
    """It leads a group of its own, with everything it starts."""
    return process.pid


def untie(process,group):
    """End it, with all it started."""
    try:
        os.killpg(group,signal.SIGTERM) if group else process.kill()
    except (ProcessLookupError,PermissionError):
        pass


def gone(process,seconds):
    """Wait until that program has closed."""
    for _ in range(int(seconds*10)):
        try:
            os.kill(process,0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return True                 # That number belongs to somebody else's program by now.
        time.sleep(.1)
    return False


def speech(where):
    """The library that runs the speech models."""
    c.CDLL(str(where/ENGINE[1]),mode=c.RTLD_GLOBAL)
    return c.CDLL(str(where/ENGINE[0]))


def claude():
    """The settings folder of the Claude app, where there is one."""
    here = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"Claude"
    return [here] if here.is_dir() else []
