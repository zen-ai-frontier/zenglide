"""Playing and recording on a Mac, through its AudioQueue."""
import ctypes as c
import os
import queue
import subprocess
import tempfile
import threading
import time

P = c.c_void_p
api = c.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")


class Format(c.Structure):
    _fields_ = [("rate",c.c_double),("kind",c.c_uint32),("flags",c.c_uint32),("packet",c.c_uint32),("frames",c.c_uint32),("frame",c.c_uint32),("channels",c.c_uint32),("bits",c.c_uint32),("rest",c.c_uint32)]
class Buffer(c.Structure):
    _fields_ = [("room",c.c_uint32),("data",P),("size",c.c_uint32),("user",P),("packets",c.c_uint32),("descriptions",P),("count",c.c_uint32)]


B = c.POINTER(Buffer)
Heard = c.CFUNCTYPE(None,P,P,B,P,c.c_uint32,P)
Played = c.CFUNCTYPE(None,P,P,B)
api.AudioQueueNewInput.argtypes = [P,Heard,P,P,P,c.c_uint32,P]
api.AudioQueueNewOutput.argtypes = [P,Played,P,P,P,c.c_uint32,P]
api.AudioQueueAllocateBuffer.argtypes = [P,c.c_uint32,c.POINTER(B)]
api.AudioQueueEnqueueBuffer.argtypes = [P,B,c.c_uint32,P]
api.AudioQueueStart.argtypes = [P,P]
api.AudioQueueStop.argtypes = api.AudioQueueDispose.argtypes = [P,c.c_ubyte]
MANY,PIECE = 5,.02              # how many pieces wait at a time, and how long each is


def check(code):
    if code:
        raise OSError(f"the Mac's sound said {code}")


class Line:
    def __init__(self,rate):
        self.rate,self.h,self.size = rate,P(),round(rate*PIECE)*2
        self.format = Format(rate,int.from_bytes(b"lpcm","big"),4|8,2,1,2,1,16,0)

    def room(self):
        got = B()
        check(api.AudioQueueAllocateBuffer(self.h,self.size,c.byref(got)))
        return got

    def close(self):
        h,self.h = self.h,P()
        if h:
            self.over = True
            api.AudioQueueStop(h,1)
            api.AudioQueueDispose(h,1)


class In(Line):
    def __init__(self,rate):
        super().__init__(rate)
        self.over,self.got,self.left = False,queue.Queue(),b""
        def heard(_,h,piece,*__):
            if not self.over:
                self.got.put(c.string_at(piece[0].data,piece[0].size))
                api.AudioQueueEnqueueBuffer(h,piece,0,None)
        self.proc = Heard(heard)
        check(api.AudioQueueNewInput(c.byref(self.format),self.proc,None,None,None,0,c.byref(self.h)))
        try:
            for _ in range(MANY):
                check(api.AudioQueueEnqueueBuffer(self.h,self.room(),0,None))
            check(api.AudioQueueStart(self.h,None))
        except OSError:
            self.close()
            raise

    def read(self,size):
        while len(self.left)<size:
            try:
                self.left += self.got.get(timeout=3)
            except queue.Empty:
                raise OSError("no sound came") from None
        out,self.left = self.left[:size],self.left[size:]
        return out


class Out(Line):
    def __init__(self,rate):
        super().__init__(rate)
        self.over,self.free,self.end,self.going = False,queue.Queue(),0.,False
        self.proc = Played(lambda _,__,piece:self.free.put(piece))
        check(api.AudioQueueNewOutput(c.byref(self.format),self.proc,None,None,None,0,c.byref(self.h)))
        for _ in range(MANY):
            self.free.put(self.room())

    def write(self,data):
        for i in range(0,len(data),self.size):
            part = data[i:i+self.size]
            try:
                piece = self.free.get(timeout=3)
            except queue.Empty:
                raise OSError("the speaker stopped") from None
            c.memmove(piece[0].data,part,len(part))
            piece[0].size = len(part)
            check(api.AudioQueueEnqueueBuffer(self.h,piece,0,None))
            self.end = max(time.monotonic()+.03,self.end)+len(part)/2/self.rate
            if not self.going:
                self.going = True
                check(api.AudioQueueStart(self.h,None))

    def late(self):
        """Seconds of sound that were given but not heard yet."""
        return max(0.,self.end-time.monotonic())


def speech(words):
    """A wav file of the words, in the Mac's own voice for the user's language."""
    with tempfile.TemporaryDirectory() as room:
        file = os.path.join(room,"a.wav")
        got = subprocess.run(["say","-o",file,"--file-format=WAVE","--data-format=LEI16@24000","-f","-"],input=words.encode(),capture_output=True,timeout=60)
        if got.returncode or not os.path.exists(file):
            raise OSError("The Mac's voice did not answer")
        with open(file,"rb") as f:
            return f.read()
