"""The loudspeaker, and the voice that is built into Windows."""
from array import array
import ctypes as c
from ctypes import wintypes as w
import math
import time
from uia import GUID,Com,ole

RATE = 24000


class Format(c.Structure):
    _pack_ = 1
    _fields_ = [("tag",w.WORD),("channels",w.WORD),("rate",w.DWORD),("bytes",w.DWORD),("block",w.WORD),("bits",w.WORD),("extra",w.WORD)]
class Header(c.Structure):
    _fields_ = [("data",c.c_void_p),("size",w.DWORD),("recorded",w.DWORD),("user",c.c_size_t),("flags",w.DWORD),("loops",w.DWORD),("next",c.c_void_p),("rest",c.c_size_t)]
class Moment(c.Structure):
    _fields_ = [("kind",w.UINT),("value",w.DWORD),("pad",w.DWORD)]


class Speaker:
    """Plays sound while it is still arriving."""
    def __init__(self):
        self.mm = c.WinDLL("winmm")
        self.h = c.c_void_p()
        kind = Format(1,1,RATE,RATE*2,2,16,0)
        if self.mm.waveOutOpen(c.byref(self.h),w.UINT(0xffffffff),c.byref(kind),None,None,0):
            raise OSError("no speaker")
        self.held = []
        self.written = 0
        self.levels = []            # how loud each twentieth of a second is

    def put(self,sound):
        if not sound:
            return
        keep = c.create_string_buffer(sound,len(sound))
        head = Header(c.cast(keep,c.c_void_p),len(sound))
        if self.mm.waveOutPrepareHeader(self.h,c.byref(head),c.sizeof(head)) or self.mm.waveOutWrite(self.h,c.byref(head),c.sizeof(head)):
            raise OSError("the speaker went away")
        self.held.append((head,keep))
        self.written += len(sound)//2
        step = RATE//20
        heard = array("h",sound)
        for i in range(0,len(heard),step):
            piece = heard[i:i+step:6]
            self.levels.append((max(1,(i+self.written-len(heard))//step),min(1.,(sum(x*x for x in piece)/max(1,len(piece)))**.5/6500)))

    def played(self):
        at = Moment(2)
        if self.mm.waveOutGetPosition(self.h,c.byref(at),c.sizeof(at)):
            return 0
        return at.value//2 if at.kind==4 else at.value if at.kind==2 else 0

    def loud(self):
        want = self.played()//(RATE//20)
        return next((v for i,v in reversed(self.levels) if i<=want),0.)

    def near(self):
        """The loudest of the last third of a second, in decibels. Its echo is never far behind."""
        want = self.played()//(RATE//20)
        top = 0.
        for i,v in reversed(self.levels):
            if i<want-7:
                break
            if i<=want+1:
                top = max(top,v)
        return 20*math.log10(max(1e-4,top*6500/32768))

    def pause(self,on):
        (self.mm.waveOutPause if on else self.mm.waveOutRestart)(self.h)

    def close(self):
        self.mm.waveOutReset(self.h)
        for head,_ in self.held:
            self.mm.waveOutUnprepareHeader(self.h,c.byref(head),c.sizeof(head))
        self.mm.waveOutClose(self.h)


# ---- the voice built into Windows. Nothing leaves the PC for it -------------------------

class Status(c.Structure):
    _fields_ = [("stream",w.ULONG),("last",w.ULONG),("result",c.c_long),("state",w.DWORD),("word",w.ULONG),("length",w.ULONG)]+[(f"x{i}",c.c_ulonglong) for i in range(8)]


def builtin(reply,parts,kept,holding):
    if not kept:
        c.windll.ole32.CoInitializeEx(None,2)
        found,kind,face = c.c_void_p(),GUID("96749377-3391-11D2-9EE3-00C04F797396"),GUID("6C44DF74-72B9-4992-A1EC-EF996E0422D4")
        ole.CoCreateInstance(c.byref(kind),None,23,c.byref(face),c.byref(found))
        kept.append(Com(found.value))
    voice = kept[0]
    say = lambda words,how:voice.call(20,(w.LPCWSTR,w.DWORD,c.c_void_p),words,how,None)
    for first,letters,words in parts:
        if reply.brief:
            return
        say(words,1|2|16)               # at once, as plain text
        began,held = time.monotonic(),False
        while True:
            if holding.is_set()!=held and not reply.off:
                held = not held
                voice.call(16 if held else 17,())
            if reply.off:
                if held:
                    voice.call(17,())
                say(None,2)
                return
            at = Status()
            voice.call(22,(c.c_void_p,c.c_void_p),c.addressof(at),None)
            spot = first+letters*min(1.,(at.word+at.length)/max(1,len(words)))
            reply.where = lambda spot=spot:spot
            reply.loud = lambda:.3+.2*((time.monotonic()*7)%1)
            if held:
                began = time.monotonic()
            if at.state==1 or time.monotonic()-began>120:
                break
            time.sleep(.04)
        reply.loud = lambda:0.
