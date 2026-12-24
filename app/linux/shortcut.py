"""The entry in the applications menu, and starting when the user signs in."""
import os
from pathlib import Path
import sys
import system


def place():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"applications"/"zenglide.desktop"


def startup():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"autostart"/"zenglide.desktop"


def at_login(on):
    if on:
        add(*here(),startup())
    else:
        startup().unlink(missing_ok=True)


def add(exe,args="",icon=None,where=None):
    where = where or place()
    where.parent.mkdir(parents=True,exist_ok=True)
    where.write_text(f"[Desktop Entry]\nType=Application\nName=Zenglide\nComment=Talk to your computer\nExec={exe}{' '+args if args else ''}\nIcon={icon or 'zenglide'}\n"
                     "Terminal=false\nCategories=Utility;Accessibility;\nStartupWMClass=Zenglide\n",encoding="utf-8")
    where.chmod(0o755)


def here():
    """(program, arguments, icon) of the copy that is running."""
    quote = lambda s:'"'+str(s).replace("\\","\\\\").replace('"','\\"').replace("`","\\`").replace("$","\\$").replace("%","%%")+'"'
    exe,*args = system.me()
    return quote(exe)," ".join(map(quote,args)),system.parts()/"Zenglide.png"
