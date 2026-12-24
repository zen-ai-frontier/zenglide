"""Being in Applications, and opening when the user signs in."""
from pathlib import Path
import plistlib
import shutil
import sys
import system

NAME = "io.github.zen-ai-frontier.zenglide"


def bundle():
    """The app that is running, or None when it runs from its code."""
    exe = Path(sys.executable)
    return next((p for p in exe.parents if p.suffix==".app"),None) if getattr(sys,"frozen",False) else None


def place():
    here = bundle()
    if here and "Applications" in here.parts:
        return here
    return Path("/Applications/Zenglide.app") if Path("/Applications/Zenglide.app").exists() else Path.home()/"Applications"/"Zenglide.app"


def startup():
    return Path.home()/"Library"/"LaunchAgents"/(NAME+".plist")


def at_login(on):
    if not on:
        startup().unlink(missing_ok=True)
        return
    if bundle() and not place().exists():
        add()               # A Mac runs a fresh download from a hidden place that is gone the next day.
    app = place() if bundle() else None
    startup().parent.mkdir(parents=True,exist_ok=True)
    startup().write_bytes(plistlib.dumps({"Label":NAME,"ProgramArguments":["/usr/bin/open",str(app)] if app else system.me(),"RunAtLoad":True}))


def add(exe=None,args="",icon=None,where=None):
    """Copy the app to Applications."""
    here = bundle()
    if not here:
        raise OSError("Only the app itself can be put there")
    if place().exists():
        return
    try:
        shutil.copytree(here,"/Applications/Zenglide.app",symlinks=True)
    except OSError:
        shutil.copytree(here,Path.home()/"Applications"/"Zenglide.app",symlinks=True)


def here():
    """(program, arguments, icon) of the copy that is running."""
    exe,*args = system.me()
    return exe," ".join(args),None
