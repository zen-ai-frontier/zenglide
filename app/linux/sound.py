"""Playing and recording on Linux: PulseAudio, or PipeWire, which speaks the same language."""
import ctypes as c
import shutil
import subprocess
import system
import x

P = c.c_void_p
api = x.lib("libpulse-simple.so.0")
wrong = x.lib("libpulse.so.0")


class Sample(c.Structure):
    _fields_ = [("format",c.c_int),("rate",c.c_uint32),("channels",c.c_uint8)]
class Room(c.Structure):
    _fields_ = [(n,c.c_uint32) for n in ("most","target","pre","least","piece")]


if api is not None:
    api.pa_simple_new.restype = P
    api.pa_simple_new.argtypes = [c.c_char_p,c.c_char_p,c.c_int,c.c_char_p,c.c_char_p,P,P,P,P]
    for name in ("read","write"):
        getattr(api,"pa_simple_"+name).argtypes = [P,P,c.c_size_t,P]
    api.pa_simple_free.argtypes = api.pa_simple_flush.argtypes = [P]
    api.pa_simple_free.restype = None
    api.pa_simple_flush.argtypes = [P,P]
    api.pa_simple_get_latency.restype,api.pa_simple_get_latency.argtypes = c.c_uint64,[P,P]


def reason(code):
    try:
        wrong.pa_strerror.restype = c.c_char_p
        return wrong.pa_strerror(code).decode()
    except (AttributeError,OSError):
        return str(code)


class Line:
    def __init__(self,rate,way):
        if api is None:
            raise OSError("this system has no PulseAudio or PipeWire")
        code = c.c_int()
        few = rate*2//50
        room = Room(0xffffffff,few*3,few,0xffffffff,few)
        self.h = api.pa_simple_new(None,b"Zenglide",way,None,b"Voice",c.byref(Sample(3,rate,1)),None,c.byref(room),c.byref(code))
        if not self.h:
            raise OSError(reason(code.value))

    def close(self):
        h,self.h = self.h,None
        if h:
            api.pa_simple_free(h)


class In(Line):
    def __init__(self,rate):
        super().__init__(rate,2)

    def read(self,size):
        keep,code = c.create_string_buffer(size),c.c_int()
        if api.pa_simple_read(self.h,keep,size,c.byref(code))<0:
            raise OSError(reason(code.value))
        return keep.raw


class Out(Line):
    def __init__(self,rate):
        super().__init__(rate,1)

    def write(self,data):
        code = c.c_int()
        if api.pa_simple_write(self.h,data,len(data),c.byref(code))<0:
            raise OSError(reason(code.value))

    def late(self):
        """Seconds of sound that were given but not heard yet."""
        got = api.pa_simple_get_latency(self.h,None)
        return got/1e6 if got<5_000_000 else 0.


def speech(words):
    """A wav file of the words, from a voice this computer has."""
    for name in ("espeak-ng","espeak"):
        if shutil.which(name):
            language = (system.language() or "en").replace("_","-").lower()
            for voice in (["-v",language],["-v",language[:2]],[]):
                got = subprocess.run([name,"--stdout","--stdin","-s","165",*voice],input=words.encode(),capture_output=True,timeout=30,env=system.outside())
                if got.returncode==0 and len(got.stdout)>100:
                    return got.stdout
    raise OSError("There is no voice on this computer yet. Pick one of Zenglide's free voices in Settings, Voice, or install espeak-ng.")
