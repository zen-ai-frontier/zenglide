"""Locking small files so that only this user can read them. The key itself stays in the system's own keychain."""
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import vault

NAME = "Zenglide/files"
kept = []
FILE = Path.home()/".zenglide"/"files.key"


def beside(new=None):
    """The same key in a file that only this user can open."""
    if new:
        FILE.parent.mkdir(exist_ok=True)
        with open(os.open(FILE,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),"w") as f:
            f.write(new)
    try:
        return FILE.read_text()
    except OSError:
        return None


def key():
    if not kept:
        got = vault.load(NAME)
        if not got:
            got = beside() or secrets.token_hex(32)
            try:
                vault.save(got,NAME)
            except (RuntimeError,OSError):
                beside(got)                     # A keychain that stays locked must not cost the user their history.
        kept.append(bytes.fromhex(got))
    return kept[0]


def crypt(raw,lock):
    """A fresh stream of random-looking bytes for every file, and a seal that shows any change."""
    one,two = (hashlib.sha256(key()+x).digest() for x in (b"hide",b"seal"))
    hide = lambda data,salt:bytes(a^b for a,b in zip(data,hashlib.shake_256(one+salt).digest(len(data)))) if data else b""
    if lock:
        salt = secrets.token_bytes(16)
        body = salt+hide(raw,salt)
        return hmac.digest(two,body,"sha256")+body
    seal,body = raw[:32],raw[32:]
    if len(raw)<48 or not hmac.compare_digest(seal,hmac.digest(two,body,"sha256")):
        raise OSError("That file is not ours, or was changed")
    return hide(body[16:],body[:16])
