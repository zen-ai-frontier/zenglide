"""Saved keys, one for each AI service, in Windows Credential Manager, for this Windows user only."""
import ctypes as c
from ctypes import wintypes as w

NAME = "Zenglide/OpenRouter"
BEFORE = "Zenrora/OpenRouter","Aurowing/OpenRouter","Zen Dive/OpenRouter"      # what it was saved under before the app had its name
api = c.WinDLL("advapi32",use_last_error=True)


class Credential(c.Structure):
    _fields_ = [("flags",w.DWORD),("type",w.DWORD),("target",w.LPWSTR),("comment",w.LPWSTR),
                ("written",w.FILETIME),("size",w.DWORD),("blob",c.c_void_p),("persist",w.DWORD),
                ("attributes",w.DWORD),("attribute",c.c_void_p),("alias",w.LPWSTR),("user",w.LPWSTR)]


def label(service):
    """Where the key of a service is kept."""
    return NAME if service=="openrouter" else "Zenglide/"+service


def save(secret,name=NAME):
    data = secret.encode("utf-8")
    buf = c.create_string_buffer(data,len(data))
    # Generic credential, kept on this computer and never roamed.
    item = Credential(type=1,target=name,size=len(data),blob=c.addressof(buf),persist=2,user="zenglide")
    if not api.CredWriteW(c.byref(item),0):
        raise RuntimeError("Windows could not save the key")


def load(name=NAME):
    item = c.POINTER(Credential)()
    if not api.CredReadW(name,1,0,c.byref(item)):
        if name!=NAME:
            return None
        for before in BEFORE:
            old = load(before)
            if old:
                save(old)
                delete(before)
                return old
        return None
    try:
        return c.string_at(item.contents.blob,item.contents.size).decode("utf-8")
    finally:
        api.CredFree(item)


def delete(name=NAME):
    api.CredDeleteW(name,1,0)
    if name==NAME:
        for before in BEFORE:
            api.CredDeleteW(before,1,0)
