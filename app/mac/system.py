"""Everything small that only a Mac knows."""
import ctypes as c
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
import AppKit
import Quartz as Q
import quartz
from lockbox import crypt

NAME,SETTINGS = "Mac","System Settings"
FONT = "/System/Library/Fonts/"
FACE,STRONG = "Helvetica Neue","Helvetica Neue"
REGULAR = BOLD = ""
ENGINE = "libsherpa-onnx-c-api.dylib","libonnxruntime.dylib"
THREADED = False                # Only the main thread may move windows.
HIDDEN = {}
MODEL_RULES = """
This computer is a Mac, not Windows. Write shortcuts the way you would for Windows, and Zenglide turns them into the Mac's own: ctrl+c becomes Command+C, alt+left goes back, alt+f4 quits the app.
win is the Command key, for what only a Mac has: win+space opens Spotlight, win+comma opens an app's settings. Closing a window is ctrl+w. In a terminal ctrl stays ctrl, and copy and paste are win+c and win+v.
An app's menus (File, Edit, View...) are listed with its window although they are at the top of the screen. The files app is Finder: enter opens a file there, delete puts it in the Trash."""


def fonts():
    """The Mac's own letters in one weight each. They can be in one file, which our drawing has to be told about."""
    global REGULAR,BOLD
    from PIL import ImageFont
    whole = FONT+"HelveticaNeue.ttc"
    if not hasattr(ImageFont,"plain_truetype"):
        ImageFont.plain_truetype = real = ImageFont.truetype
        def pick(font=None,size=10,index=0,**kw):
            if isinstance(font,str) and "#" in font:
                font,index = font.rsplit("#",1)
            return real(font,size,int(index),**kw)
        ImageFont.truetype = pick
    REGULAR = FONT+"Helvetica.ttc#0"
    BOLD = FONT+"Helvetica.ttc#1"
    if os.path.exists(whole):
        faces = {}
        for i in range(20):
            try:
                faces[ImageFont.plain_truetype(whole,12,index=i).getname()[1]] = i
            except OSError:
                break
        REGULAR = f"{whole}#{faces.get('Regular',0)}"
        BOLD = f"{whole}#{faces.get('Medium',faces.get('Bold',1))}"


fonts()


# ---- the screen ----------------------------------------------------------------------

def aware():
    pass


def window():
    root = tk.Tk(className="Zenglide")
    import retina
    retina.put_in(root)
    return root


def look(any_):
    """What a new window needs to have soft edges. Nothing special here."""
    return {}


def scale(root):
    return quartz.dots()


def main():
    return AppKit.NSScreen.screens()[0]


def screen():
    f,k = main().frame(),quartz.dots()
    return round(f.size.width*k),round(f.size.height*k)


def desk():
    """(left, top, right, bottom) of the main screen without the menu bar and the Dock."""
    f,v,k = main().frame(),main().visibleFrame(),quartz.dots()
    top = f.size.height-(v.origin.y+v.size.height)
    return round(v.origin.x*k),round(top*k),round((v.origin.x+v.size.width)*k),round((top+v.size.height)*k)


def lively():
    """People can ask their Mac to go without animations."""
    return not AppKit.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()


def cursor():
    at,k = Q.CGEventGetLocation(Q.CGEventCreate(None)),quartz.dots()
    return round(at.x*k),round(at.y*k)


def flush():
    return True


def smooth(on):
    pass


def hurry():
    pass


# ---- our own windows -----------------------------------------------------------------

def frame(win):
    from layers import behind
    ns = behind(win)
    return ns.windowNumber() if ns else 0


def aside(hwnd):
    """Tk's windows without a frame take the keyboard only when asked to."""


def top(hwnd):
    ns = AppKit.NSApp().windowWithWindowNumber_(hwnd)
    if ns:
        ns.orderFrontRegardless()


def glass(win,key):
    """Nothing is drawn on this one here: each picture has a window of its own."""
    return True


def dress(win):
    from layers import LEVEL,behind
    ns = behind(win)
    if not ns:
        return
    ns.setHasShadow_(True)
    ns.setOpaque_(False)
    ns.setBackgroundColor_(AppKit.NSColor.clearColor())
    ns.setLevel_(LEVEL)
    view = ns.contentView()
    view.setWantsLayer_(True)
    view.layer().setCornerRadius_(14)
    view.layer().setMasksToBounds_(True)
    ns.invalidateShadow()


def unseen(on,before):
    """Windows are pictured one by one here, so ours are not in the picture."""
    return set()


# ---- the computer --------------------------------------------------------------------

def escape():
    return bool(Q.CGEventSourceKeyState(Q.kCGEventSourceStateHIDSystemState,53))


def run(*args):
    """Start a program and leave it alone. False when that can't be done."""
    try:
        subprocess.Popen(args,start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def lock():
    try:
        c.CDLL("/System/Library/PrivateFrameworks/login.framework/Versions/Current/login").SACLockScreenImmediate()
    except (OSError,AttributeError):
        run("pmset","displaysleepnow")


def locked():
    """The lock screen is up. Whoever is talking then may not be the user."""
    now = Q.CGSessionCopyCurrentDictionary()
    return bool(now and now.get("CGSSessionScreenIsLocked"))


keeper = {}


def awake(on,who=""):
    """A sleeping computer finishes nothing. Each who has its own say."""
    if who in keeper:
        keeper.pop(who).terminate()
    if on:
        keeper[who] = (subprocess.Popen(["caffeinate","-i","-w",str(os.getpid())]))


def language():
    """'en_US', or nothing."""
    from Foundation import NSLocale
    return str((NSLocale.preferredLanguages() or [""])[0]).replace("-","_")


def memory():
    """GB in this computer."""
    return os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")/2**30


def play(tune):
    """A short sound, from the bytes of a wav file."""
    from loud import play as sound
    threading.Thread(target=sound,args=(tune,),daemon=True).start()


def start(what,args=None):
    """Open a file, a folder or an address with its usual app, or a page of the settings."""
    try:
        return subprocess.run(["open","--",str(what)],capture_output=True,timeout=15).returncode==0
    except (OSError,subprocess.SubprocessError):
        return False


def alert(text):
    subprocess.run(["osascript","-e","on run a","-e",'display alert "Zenglide" message (item 1 of a) as critical',"-e","end run",str(text)[:900]],capture_output=True)


def permissions(say):
    """A Mac only lets an app help once its user has switched that on. Its own box opens the right page."""
    import ApplicationServices as A
    missing = [name for name,ok in (("Accessibility",quartz.trusted()),("Screen & System Audio Recording",quartz.seeing())) if not ok]
    if not missing:
        return
    if not quartz.trusted():
        A.AXIsProcessTrustedWithOptions({A.kAXTrustedCheckOptionPrompt:True})
    if not quartz.seeing():
        Q.CGRequestScreenCaptureAccess()
    say("Your Mac needs your OK before I can work in your apps. In System Settings, Privacy & Security, switch Zenglide on under "+" and ".join(missing)+". Then quit me and open me again.")


# ---- what opens what ------------------------------------------------------------------

def opener(end):
    """The program that opens files with this ending, or ""."""
    from UniformTypeIdentifiers import UTType,UTTypeExecutable,UTTypeApplication,UTTypeScript
    kind = UTType.typeWithFilenameExtension_(end.lstrip("."))
    if kind is None:
        return ""
    if any(kind.conformsToType_(t) for t in (UTTypeExecutable,UTTypeApplication)):
        return None
    url = AppKit.NSWorkspace.sharedWorkspace().URLForApplicationToOpenContentType_(kind)
    return Path(str(url.path())).stem.lower() if url else ""


def executable(entry):
    """Runs although its name doesn't say so."""
    try:
        if entry.is_dir():
            return os.path.isdir(os.path.join(entry.path,"Contents","MacOS"))
        if not os.access(entry.path,os.X_OK):
            return False
        with open(entry.path,"rb") as f:
            head = f.read(4)
        return head[:2]==b"#!" or head in (b"\xcf\xfa\xed\xfe",b"\xce\xfa\xed\xfe",b"\xca\xfe\xba\xbe")
    except OSError:
        return True


def folders(hwnd):
    """The folder a Finder window shows, as Finder tells it. None when that isn't sure."""
    import hands
    got = hands.document(hwnd)
    if got and os.path.isdir(got):
        return [got]
    name = hands.title(hwnd)
    import store
    for f in store.PLACES:
        if store.known(f).name==name:
            return [str(store.known(f))]
    return [str(Path.home())] if name==Path.home().name else ["/Applications"] if name=="Applications" else None


def registered(stem):
    """An app that can be started by this name alone."""
    import shutil
    return shutil.which(stem) is not None or any(os.path.isdir(f"{d}/{stem}.app") for d in ("/Applications","/System/Applications","/System/Applications/Utilities"))


# ---- this program --------------------------------------------------------------------

def me():
    """What starts another copy of this program."""
    return [sys.executable] if getattr(sys,"frozen",False) else [sys.executable,"-E","-P",str(Path(sys.argv[0]).resolve())]


def parts():
    """Where the files are that come with the app."""
    return Path(getattr(sys,"_MEIPASS","") or Path(sys.argv[0]).resolve().parent)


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
    here = Path.home()/"Library/Application Support/Claude"
    return [here] if here.is_dir() else []
