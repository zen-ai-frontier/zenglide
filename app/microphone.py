"""WinMM default input. No device access until the user presses Start."""
import ctypes as c
from ctypes import wintypes as w
import time


class Format(c.Structure):
    _pack_ = 1
    _fields_ = [("tag",w.WORD),("channels",w.WORD),("rate",w.DWORD),("per_second",w.DWORD),
                ("align",w.WORD),("bits",w.WORD),("extra",w.WORD)]


class Header(c.Structure):
    _fields_ = [("data",c.c_void_p),("size",w.DWORD),("recorded",w.DWORD),
                ("user",c.c_size_t),("flags",w.DWORD),("loops",w.DWORD),
                ("next",c.c_void_p),("reserved",c.c_size_t)]


class Capture:
    seconds = 15
    size = 3200  # 100 ms buffers, so callers can hear a pause while recording
    def __init__(self):
        self.mm = c.WinDLL("winmm")
        self.handle = w.HANDLE()
        count = self.seconds*32000//self.size     # One header and one buffer for each piece.
        self.data = c.create_string_buffer(self.size*count)
        base = c.addressof(self.data)
        self.headers = (Header*count)(*[Header(base+i*self.size,self.size) for i in range(count)])
        self.prepared = 0

    def call(self,operation,*args):
        result = getattr(self.mm,operation)(self.handle,*args)
        if result:
            raise RuntimeError(f"Windows audio failed ({result}). Check default input and device access.")

    def start(self):
        fmt = Format(1,1,16000,32000,2,16,0)
        code = self.mm.waveInOpen(c.byref(self.handle),-1,c.byref(fmt),0,0,0)
        if code:
            raise RuntimeError(f"Cannot open the default 16 kHz microphone ({code})")
        try:
            for header in self.headers:
                args = (c.byref(header),c.sizeof(header))
                self.call("waveInPrepareHeader",*args)
                self.prepared += 1
                self.call("waveInAddBuffer",*args)
            self.call("waveInStart")
            self.started = time.monotonic()
        except Exception:
            self.close()
            raise

    def chunks(self):
        """Completed 100 ms pieces so far."""
        found = []
        for header in self.headers:
            if not header.flags&1 or not header.recorded:
                break
            found.append(c.string_at(header.data,header.recorded))
        return found

    def finish(self):
        try:
            self.call("waveInReset")
            return b"".join(self.chunks())
        finally:
            self.close()

    def close(self):
        if self.handle.value:
            self.mm.waveInReset(self.handle)
            for header in self.headers[:self.prepared]:
                self.mm.waveInUnprepareHeader(self.handle,c.byref(header),c.sizeof(header))
            self.prepared = 0
            self.mm.waveInClose(self.handle)
            self.handle = w.HANDLE()


class Stream(Capture):
    """Endless capture. Small buffers go round, so each piece is read once and never piles up."""
    size = 1600  # 50 ms
    seconds = 3
    def __init__(self):
        super().__init__()
        self.at = 0

    def fresh(self):
        """Pieces finished since the last call, oldest first."""
        found = []
        for _ in range(len(self.headers)):
            header = self.headers[self.at]
            if not self.handle.value or not header.flags&1:
                break
            if header.recorded:
                found.append(c.string_at(header.data,header.recorded))
            header.flags &= ~1
            header.recorded = 0
            self.call("waveInAddBuffer",c.byref(header),c.sizeof(header))
            self.at = (self.at+1)%len(self.headers)
        return found
