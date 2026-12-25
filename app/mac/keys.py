"""Shortcuts from anywhere, as the Mac itself offers them. No permission is needed for these."""
import ctypes as c
import Quartz as Q

MODS = "ctrl","alt","shift","win"
BITS = {"win":0x100,"shift":0x200,"alt":0x800,"ctrl":0x1000}
FLAGS = {"win":Q.kCGEventFlagMaskCommand,"shift":Q.kCGEventFlagMaskShift,"alt":Q.kCGEventFlagMaskAlternate,"ctrl":Q.kCGEventFlagMaskControl}
PRINTED = {"win":"Command","alt":"Option","ctrl":"Control"}
TOGGLE = "Control+Option+Z"
P = c.c_void_p
carbon = c.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")


class Kind(c.Structure):
    _fields_ = [("group",c.c_uint32),("kind",c.c_uint32)]
class Id(c.Structure):
    _fields_ = [("sign",c.c_uint32),("id",c.c_uint32)]


Answer = c.CFUNCTYPE(c.c_int32,P,P,P)
carbon.GetEventDispatcherTarget.restype = P
carbon.InstallEventHandler.argtypes = [P,Answer,c.c_ulong,c.POINTER(Kind),P,P]
carbon.RegisterEventHotKey.argtypes = [c.c_uint32,c.c_uint32,Id,P,c.c_uint32,c.POINTER(P)]
carbon.UnregisterEventHotKey.argtypes = [P]
carbon.GetEventParameter.argtypes = [P,c.c_uint32,c.c_uint32,P,c.c_ulong,P,P]
SIGN = int.from_bytes(b"zeng","big")


def held():
    """Which modifiers are down right now."""
    now = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateCombinedSessionState)
    return {m for m,bit in FLAGS.items() if now&bit}


def codes():
    from hands import CODES,letters_
    return {**letters_(),**CODES,"`":50}


def named(code,sym):
    """The key itself. With Option held down, a Mac gives another letter."""
    real = code>>24 if code>0xffffff else code>>16 if code>0xffff else code
    return next((n for n,v in codes().items() if v==real&0x7f and (len(n)==1 and n.isalnum() or n[0]=="f" and n[1:].isdigit() or n in ("space","home","end","pageup","pagedown","left","right","up","down","insert","`"))),sym)


class Grab:
    def __init__(self,call):
        self.call,self.mine = call,{}
        def answer(_,event,__):
            got = Id()
            carbon.GetEventParameter(event,int.from_bytes(b"----","big"),int.from_bytes(b"hkid","big"),None,c.sizeof(got),None,c.byref(got))
            if got.sign==SIGN and got.id in self.mine:
                self.call(got.id)
            return 0
        self.proc = Answer(answer)              # Kept, or the Mac would call into nothing.
        self.handler = P()
        carbon.InstallEventHandler(carbon.GetEventDispatcherTarget(),self.proc,1,c.byref(Kind(int.from_bytes(b"keyb","big"),5)),None,c.byref(self.handler))

    def take(self,n,mods,name):
        code,ref = codes().get(name),P()
        if code is None or carbon.RegisterEventHotKey(code,sum(BITS[m] for m in mods),Id(SIGN,n),carbon.GetEventDispatcherTarget(),0,c.byref(ref)):
            return False
        self.mine[n] = ref
        return True

    def drop(self,n):
        ref = self.mine.pop(n,None)
        if ref:
            carbon.UnregisterEventHotKey(ref)

    def close(self):
        for n in list(self.mine):
            self.drop(n)
        if self.handler:
            carbon.RemoveEventHandler.argtypes = [P]
            carbon.RemoveEventHandler(self.handler)
            self.handler = P()
