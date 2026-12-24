"""The Start menu entry, written by Windows itself. No script is run for it."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import sys
from uia import GUID,Com,ole


def place():
    return Path(os.environ["APPDATA"])/"Microsoft"/"Windows"/"Start Menu"/"Programs"/"Zenglide.lnk"


def startup():
    return place().parent/"Startup"/"Zenglide.lnk"


def at_login(on):
    """Open with Windows, or stop doing that. The same kind of link that the Startup folder always holds."""
    if on:
        startup().parent.mkdir(parents=True,exist_ok=True)
        add(*here(),startup())
    else:
        startup().unlink(missing_ok=True)


def add(exe,args="",icon=None,where=None):
    c.windll.ole32.CoInitializeEx(None,2)
    found = c.c_void_p()
    kind,face = GUID("00021401-0000-0000-C000-000000000046"),GUID("000214F9-0000-0000-C000-000000000046")
    ole.CoCreateInstance(c.byref(kind),None,1,c.byref(face),c.byref(found))
    link = Com(found.value)
    for slot,text in ((20,str(exe)),(11,args),(9,str(Path(exe).parent)),(7,"Talk to your PC")):
        link.call(slot,(w.LPCWSTR,),text)
    link.call(17,(w.LPCWSTR,c.c_int),str(icon or exe),0)
    file = c.c_void_p()
    face = GUID("0000010b-0000-0000-C000-000000000046")
    link.call(0,(c.c_void_p,c.POINTER(c.c_void_p)),c.addressof(face),c.byref(file))
    Com(file.value).call(6,(w.LPCWSTR,w.BOOL),str(where or place()),1)


def here():
    """(program, arguments, icon) of the copy that is running."""
    exe = Path(sys.executable)
    if exe.stem.lower()=="zenglide":
        return exe,"",exe.with_name("Zenglide.ico")
    app = Path(sys.argv[0]).resolve()
    return exe.with_name("pythonw.exe"),f'-E -P "{app}"',app.with_suffix(".ico")
