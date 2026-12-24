"""The shortcuts that work from anywhere, and making sure only one Zenglide is open. keys.py knows how this system does the first part."""
import os
from pathlib import Path
import re
import socket
import threading
from keys import MODS,PRINTED,TOGGLE,Grab,held,named

DOOR = Path.home()/".zenglide"/"open.sock"
KEYS = {1:("ctrl+shift+space","talk"),2:("ctrl+alt+z","toggle")}
BUSY = {"ctrl+"+x for x in "acvxzyswnotpflr"}|{"win+"+x for x in "acvxzyswnotpflrqmh"}|{"alt+space","ctrl+space","win+space","ctrl+shift+n","ctrl+shift+t","ctrl+shift+v"}
NAMED = {"prior":"pageup","next":"pagedown","grave":"`","space":"space","insert":"insert","home":"home","end":"end","up":"up","down":"down","left":"left","right":"right"}


def altgr(key=None):
    return False


def claim(name=None):
    """A door for this copy, or None when Zenglide is already open. The open one is then called up."""
    place = str(name or DOOR)
    Path(place).parent.mkdir(exist_ok=True)
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(place)        # Knocking is enough.
            return None
    except TimeoutError:
        return None                 # It is there, only busy.
    except OSError:
        pass
    Path(place).unlink(missing_ok=True)         # left behind by a copy that is gone
    door = socket.socket(socket.AF_UNIX)
    door.bind(place)
    os.chmod(place,0o600)
    door.listen(4)
    return door


def spelled(code,held,name=""):
    """'ctrl+shift+space' for a key and the ones held with it, or None when that cannot be a shortcut."""
    name = str(named(code,name)).lower()
    name = NAMED.get(name) or (name if re.fullmatch(r"[a-z0-9]|f(?:[1-9]|1\d|2[0-4])",name) else None)
    if not name or not held&{"ctrl","alt","win"}:
        return None
    return "+".join([m for m in MODS if m in held]+[name])


def chord(text):
    """(modifiers, key), or None."""
    *mods,name = str(text).lower().split("+")
    if name not in NAMED.values() and not re.fullmatch(r"[a-z0-9]|f(?:[1-9]|1\d|2[0-4])",name):
        return None
    if not mods or any(m not in MODS for m in mods) or set(mods)=={"shift"}:
        return None
    return frozenset(mods),name


def pretty(text):
    """The way it is printed on the keys."""
    return "+".join({"pageup":"Page Up","pagedown":"Page Down",**PRINTED}.get(x,x.capitalize()) for x in text.split("+"))


class Summon:
    """Watches the shortcuts, and a second launch, on its own threads."""
    def __init__(self,call,event=None,talk=None):
        self.call,self.event,self.done = call,event,False
        self.map = dict(KEYS)
        if talk and chord(talk) and 1 in self.map:
            self.map[1] = talk,"talk"
        self.talk = talk if talk and chord(talk) else "ctrl+shift+space"
        self.grab = Grab(lambda n:self.call(self.map[n][1]))
        for n,(keys,_) in self.map.items():
            if not self.grab.take(n,*chord(keys)):
                self.call("taken "+pretty(keys))
        if event:
            threading.Thread(target=self.watch,daemon=True).start()

    def rest(self):
        """Stop taking the talk shortcut for a moment."""
        self.grab.drop(1)

    def use(self,text):
        """Take a new talk shortcut. False when another app has it, and then the old one stays."""
        if not chord(text):
            return False
        self.grab.drop(1)
        if not self.grab.take(1,*chord(text)):
            self.grab.take(1,*chord(self.talk))
            return False
        self.map[1],self.talk = (text,"talk"),text
        return True

    def watch(self):
        while not self.done:
            try:
                self.event.accept()[0].close()
            except OSError:
                return
            if not self.done:
                self.call("show")

    def close(self):
        self.done = True
        self.grab.close()
        if self.event:
            try:
                name = self.event.getsockname()
                Path(name).unlink(missing_ok=True)
                try:
                    self.event.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.event.close()
            except OSError:
                pass
