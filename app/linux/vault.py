"""Saved keys, one for each AI service, in the desktop's own keyring (GNOME Keyring or KWallet), for this user only."""
import json
import os
from pathlib import Path
import time
from bus import Bus

NAME = "Zenglide/OpenRouter"
S,FACE = "org.freedesktop.secrets","org.freedesktop.Secret."
MAIN = "/org/freedesktop/secrets/aliases/default"
FILE = Path.home()/".zenglide"/"keys.json"          # only where the desktop has no keyring


def label(service):
    """Where the key of a service is kept."""
    return NAME if service=="openrouter" else "Zenglide/"+service


class Ring:
    def __init__(self):
        self.bus = Bus(patience=8)
        try:
            self.session = self.open()
        except BaseException:
            self.bus.close()
            raise

    def full(self,*ask):
        """All parts of an answer."""
        from jeepney import DBusAddress,MessageType,new_method_call
        path,face,method,sign,*values = ask
        try:
            got = self.bus.line.send_and_get_reply(new_method_call(DBusAddress(path,S,face),method,sign or None,tuple(values)),timeout=8)
        except (TimeoutError,ConnectionError) as exc:
            raise OSError(str(exc)) from None
        if got.header.message_type==MessageType.error:
            raise OSError("the keyring said no")
        return got.body

    def open(self):
        return self.full("/org/freedesktop/secrets",FACE+"Service","OpenSession","sv","plain",("s",""))[1]

    def unlock(self,what):
        _,prompt = self.full("/org/freedesktop/secrets",FACE+"Service","Unlock","ao",[what])
        self.wait(prompt,what)

    def wait(self,prompt,what):
        """The desktop may ask the user for the keyring's password. That box is its own, Zenglide never sees it."""
        if prompt in ("/",""):
            return
        self.full(prompt,FACE+"Prompt","Prompt","s","")
        until = time.monotonic()+90
        while time.monotonic()<until:
            time.sleep(.4)
            if self.bus.get(S,what,FACE+("Collection" if "/collection/" in what and what.count("/")<6 or what==MAIN else "Item"),"Locked") is False:
                return
        raise OSError("the keyring stayed locked")

    def find(self,name):
        free,shut = self.full("/org/freedesktop/secrets",FACE+"Service","SearchItems","a{ss}",{"app":"zenglide","name":name})
        if not free and shut:
            self.unlock(shut[0])
            free = shut
        return free

    def close(self):
        self.bus.close()


def plain():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return {}


def keep(all_):
    if not all_:
        FILE.unlink(missing_ok=True)
        return
    FILE.parent.mkdir(exist_ok=True)
    new = FILE.with_suffix(".new")
    with open(os.open(new,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),"w",encoding="utf-8") as f:
        json.dump(all_,f)
    os.replace(new,FILE)


def ring():
    try:
        return Ring()
    except OSError:
        return None


def save(secret,name=NAME):
    r = ring()
    if not r:
        keep({**plain(),name:secret})
        return
    try:
        r.unlock(MAIN)
        _,prompt = r.full(MAIN,FACE+"Collection","CreateItem","a{sv}(oayays)b",
                          {FACE+"Item.Label":("s",name),FACE+"Item.Attributes":("a{ss}",{"app":"zenglide","name":name})},(r.session,b"",secret.encode(),"text/plain"),True)
        if prompt not in ("/",""):
            r.wait(prompt,MAIN)
        if not r.find(name):
            raise RuntimeError("Your keyring could not save the key")
        keep({k:v for k,v in plain().items() if k!=name})
    except OSError:
        raise RuntimeError("Your keyring could not save the key") from None
    finally:
        r.close()


def load(name=NAME):
    r = ring()
    if r:
        try:
            for item in r.find(name):
                return bytes(r.full(item,FACE+"Item","GetSecret","o",r.session)[0][2]).decode("utf-8")
        except OSError:
            pass
        finally:
            r.close()
    return plain().get(name)


def delete(name=NAME):
    r = ring()
    if r:
        try:
            for item in r.find(name):
                r.full(item,FACE+"Item","Delete","")
        except OSError:
            pass
        finally:
            r.close()
    if name in plain():
        keep({k:v for k,v in plain().items() if k!=name})
