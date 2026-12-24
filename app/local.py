"""Turning speech into words on this PC: free, and what is said never leaves it.

The model is NVIDIA's Parakeet v3, fetched once when the user picks it and checked against fixed fingerprints. It runs in a
process of its own, so it can never take Zenglide down with it, and its memory goes back to the PC when it isn't used."""
import ctypes as c
import hashlib
import http.client
import os
from pathlib import Path
import shutil
import ssl
import struct
import subprocess
import sys
import threading
import types
import urllib.parse
from faults import note
import notes

FLAG = "ZENGLIDE_EARS"
HOST = "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/resolve/47ae16ffe8296c615b38407145d645adf5f9e8c0/"
FILES = (("tokens.txt",93939,"d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
         ("joiner.int8.onnx",6355277,"cbd02f3696e9944970111fb439d9c3fd365a80374565f13f2b9c7007d253fc98"),
         ("decoder.int8.onnx",11845274,"0222a86147299d4dee90edf95b6d13827edb42ad8b7c9cf0b2582f030937c0b5"),
         ("encoder.int8.onnx",653312901,"269c3819b33395c9a85b68afa6378d76cb52ccb2f38cb9e657285c23e0a1ebe8"))
WHOLE = sum(size for _,size,_ in FILES)
SPEAKS = {"en","es","fr","de","it","pt","nl","pl",""}       # of the languages in the settings
MEMORY = 7.                     # GB in the PC. It takes about one while it listens.
IDLE = 600                      # seconds without a word before its memory is given back
PAUSE = 1.                      # seconds before it tries a broken download again, longer each time
ENGINE = "2.0.4"                # the numbers in serve() belong to this one


class Trouble(RuntimeError):
    """Said to the user as it is."""


def folder():
    return notes.FILE.parent/"ears"


def engine():
    """The folder with the program that runs the model. It comes with Zenglide."""
    here = Path(sys.argv[0]).resolve().parent/"ears"
    return here if (here/"sherpa-onnx-c-api.dll").is_file() and (here/"onnxruntime.dll").is_file() else None


def memory():
    class Status(c.Structure):
        _fields_ = [("size",c.c_ulong),("load",c.c_ulong)]+[(x,c.c_ulonglong) for x in "abcdefg"]
    got = Status(size=c.sizeof(Status))
    return got.a/2**30 if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(got)) else 0.


def possible(language=None):
    """This PC can do it, in the language that is spoken."""
    language = notes.load()["language"] if language is None else language
    return language in SPEAKS and engine() is not None and memory()>=MEMORY


def ready():
    """The model is here. Its fingerprint was checked when it came."""
    try:
        return all((folder()/name).stat().st_size==size for name,size,_ in FILES)
    except OSError:
        return False


def own(only=False):
    """Speech is turned into words here: the user chose that, or it is here already and nothing else (only) can listen."""
    got = notes.load()["ears"]
    return (got=="own" or only) and possible() and ready()


def remove():
    ears.close()
    for name,_,_ in FILES:
        for one in (folder()/name,folder()/(name+".part")):
            one.unlink(missing_ok=True)
    try:
        folder().rmdir()
    except OSError:
        pass                    # Something in it is not ours.


# ---- fetching it, once ---------------------------------------------------------------

class Fetch:
    """Gets the model in the background. It carries on where it stopped, also after a restart."""
    def __init__(self,files=None,host=""):
        self.files,self.host = files,host       # the speech model, unless something else is asked for
        self.thread,self.quit,self.error = None,threading.Event(),""
        self.have = 0

    @property
    def busy(self):
        return bool(self.thread and self.thread.is_alive() and not self.quit.is_set())

    @property
    def share(self):
        return min(1.,self.have/self.whole)

    @property
    def whole(self):
        return sum(size for _,size,_ in self.files) if self.files else WHOLE

    def start(self,done=lambda:None):
        if self.busy:
            return
        before,self.quit = self.thread,threading.Event()
        self.error = ""
        self.thread = threading.Thread(target=self.work,args=(done,self.quit,before),daemon=True)
        self.thread.start()

    def stop(self):
        self.quit.set()

    def work(self,done,quit,last):
        if last:
            last.join()                 # Never two writing the same file.
        try:
            room = folder()
            room.mkdir(parents=True,exist_ok=True)
            if shutil.disk_usage(room).free<self.whole+500_000_000:
                raise Trouble(f"There isn't enough room on this PC. It needs about {(self.whole+5e8)/1e9:.1f} GB free.")
            before = 0
            for name,size,mark in self.files or FILES:
                self.file(room/name,size,mark,before,quit)
                before += size
            self.have = self.whole
        except Trouble as exc:
            self.error = "" if quit.is_set() else str(exc)
        except (OSError,http.client.HTTPException) as exc:
            note(exc)
            self.error = "The download stopped. Press again and it carries on where it was."
        if not quit.is_set():
            done()

    def file(self,path,size,mark,before,quit):
        part = path.with_name(path.name+".part")
        if path.exists() and path.stat().st_size==size:
            self.have = before+size
            return
        for go in range(6):
            have = part.stat().st_size if part.exists() else 0
            if have>size:
                part.unlink()
                have = 0
            self.have = before+have
            if have==size:
                break
            try:
                self.get((self.host or HOST)+urllib.parse.quote(path.name),part,have,size,before,quit)
            except (OSError,http.client.HTTPException):
                if go==5 or quit.wait(PAUSE*(1+go*2)):
                    raise
        sum_ = hashlib.sha256()
        with open(part,"rb") as f:
            while piece := f.read(4<<20):
                sum_.update(piece)
        if sum_.hexdigest()!=mark:
            part.unlink()
            raise Trouble("The download came through damaged, so I threw it away. Please try again.")
        part.replace(path)

    def get(self,url,part,have,size,before,quit):
        for _ in range(5):
            to = urllib.parse.urlsplit(url)
            if to.scheme!="https":
                raise OSError("Only a safe connection will do")
            conn = http.client.HTTPSConnection(to.hostname,to.port or 443,timeout=20,context=ssl.create_default_context())
            try:
                conn.request("GET",to.path+("?"+to.query if to.query else ""),headers={"User-Agent":"Zenglide","Range":f"bytes={have}-"})
                reply = conn.getresponse()
                if reply.status in (301,302,303,307,308):
                    url = urllib.parse.urljoin(url,reply.getheader("Location") or "")
                    continue
                if reply.status not in (200,206):
                    raise OSError(f"The server answered {reply.status}")
                if reply.status==200:
                    have = 0            # It starts from the beginning whatever was asked.
                with open(part,"r+b" if have else "wb") as f:
                    f.seek(have)
                    while have<size:
                        if quit.is_set():
                            raise Trouble("Stopped. What came so far is kept.")
                        piece = reply.read(min(1<<18,size-have))
                        if not piece:
                            raise OSError("The connection ended early")
                        f.write(piece)
                        have += len(piece)
                        self.have = before+have
                return
            finally:
                conn.close()
        raise OSError("Sent round in circles")


# ---- using it ------------------------------------------------------------------------

class Ears:
    """Keeps the helper going while there is something to hear."""
    def __init__(self,kind="words"):
        self.kind = kind
        self.lock,self.proc,self.timer = threading.Lock(),None,None

    def warm(self):
        """Get going before the first word is over."""
        if not self.proc and not self.lock.locked():
            threading.Thread(target=self.wake,daemon=True).start()

    def wake(self):
        with self.lock:
            try:
                self.begin()
            except (OSError,Trouble) as exc:
                note(exc)

    def begin(self):
        self.later()
        if self.proc and self.proc.poll() is None:
            return
        self.end()
        exe,app = Path(sys.executable),Path(sys.argv[0]).resolve()
        args = [str(exe)] if exe.stem.lower()=="zenglide" else [str(exe.with_name("pythonw.exe")),"-E","-P",str(app)]
        # It gets its own folder and nothing else: no keys, no internet needed, no windows.
        self.proc = subprocess.Popen(args,env={**os.environ,FLAG:str(folder()),FLAG+"_FOR":self.kind},stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                     creationflags=0x08000000,cwd=str(folder()))
        if self.reply(40)!="ready":
            self.end()
            raise Trouble("The speech model on this PC couldn't start.")

    def reply(self,seconds):
        got = self.raw(seconds)
        return None if got is None else got.decode("utf-8","replace")

    def raw(self,seconds):
        proc = self.proc
        late = threading.Timer(seconds,proc.kill)       # A stuck helper must not hold up everything said after it.
        late.daemon = True
        late.start()
        try:
            head = proc.stdout.read(4)
            if len(head)<4:
                return None
            return proc.stdout.read(struct.unpack("<I",head)[0])
        finally:
            late.cancel()

    def hear(self,pcm):
        """Words for 16-bit sound at 16,000 a second."""
        return self.ask(pcm,12+len(pcm)/32000).decode("utf-8","replace").strip()

    def ask(self,what,seconds):
        with self.lock:
            for _ in range(2):
                self.begin()
                try:
                    self.proc.stdin.write(struct.pack("<I",len(what))+what)
                    self.proc.stdin.flush()
                    got = self.raw(seconds)
                except OSError:
                    got = None
                if got is not None:
                    return got
                self.end()              # It stopped. Once more with a new one.
        raise Trouble("The speech model on this PC stopped. Say it again, or choose Online in the menu, under Settings, Voice.")

    def later(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(IDLE,self.close)
        self.timer.daemon = True
        self.timer.start()

    def end(self):
        proc,self.proc = self.proc,None
        if proc:
            for pipe in (proc.stdin,proc.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            if proc.poll() is None:
                proc.kill()
            proc.wait(5)

    def close(self):
        if self.timer:
            self.timer.cancel()
        with self.lock:
            self.end()


    def sleep(self):
        """Give the memory back without making anybody wait."""
        threading.Thread(target=self.close,daemon=True).start()


ears,fetch = Ears(),Fetch()
HERE = types.SimpleNamespace(id="here",name="this PC",hears="local",speech="local")     # stands where a service would


# ---- the helper itself ---------------------------------------------------------------

def serve():
    """Runs in its own process. Takes sound on one pipe and gives words back on the other, until the pipe closes."""
    room,out = os.environ[FLAG],os.fdopen(os.dup(1),"wb",0)
    into = os.fdopen(os.dup(0),"rb")
    where = engine()
    os.add_dll_directory(str(where))
    c.WinDLL(str(where/"onnxruntime.dll"))
    lib = c.CDLL(str(where/"sherpa-onnx-c-api.dll"))
    P = c.c_void_p
    for name,back,takes in (("GetVersionStr",c.c_char_p,()),("CreateOfflineRecognizer",P,(P,)),("CreateOfflineStream",P,(P,)),("AcceptWaveformOffline",None,(P,c.c_int32,P,c.c_int32)),
                            ("DecodeOfflineStream",None,(P,P)),("GetOfflineStreamResult",P,(P,)),("DestroyOfflineRecognizerResult",None,(P,)),("DestroyOfflineStream",None,(P,))):
        f = getattr(lib,"SherpaOnnx"+name)
        f.restype,f.argtypes = back,takes
    if lib.SherpaOnnxGetVersionStr().decode()!=ENGINE:
        raise RuntimeError("Another engine than the one this was made for")
    if os.environ.get(FLAG+"_FOR")=="who":
        os.chdir(room)
        return answer(into,out,voices(lib))
    if os.environ.get(FLAG+"_FOR")=="say":
        import lips
        os.chdir(room)
        return answer(into,out,lips.speech(lib))
    os.chdir(room)                      # Short names, because the engine can't open a folder with letters from another alphabet in it.
    config,kept = c.create_string_buffer(640),[]
    def put(at,value):
        if isinstance(value,int):
            c.c_int32.from_buffer(config,at).value = value
        else:
            kept.append(c.create_string_buffer(value))
            P.from_buffer(config,at).value = c.addressof(kept[-1])
    cores = max(2,min(6,(os.cpu_count() or 4)//2))
    for at,value in ((0,16000),(4,80),(8,b"encoder.int8.onnx"),(16,b"decoder.int8.onnx"),(24,b"joiner.int8.onnx"),(104,b"tokens.txt"),(112,cores),
                     (120,b"cpu"),(128,b"nemo_transducer"),(544,b"greedy_search")):
        put(at,value)
    maker = lib.SherpaOnnxCreateOfflineRecognizer(config)
    if not maker:
        raise RuntimeError("The model did not load")
    def words(pcm):
        n = len(pcm)//2
        sound = (c.c_float*n)(*[v/32768 for v in struct.unpack(f"<{n}h",pcm[:n*2])])
        stream = lib.SherpaOnnxCreateOfflineStream(maker)
        try:
            lib.SherpaOnnxAcceptWaveformOffline(stream,16000,sound,n)
            lib.SherpaOnnxDecodeOfflineStream(maker,stream)
            got = lib.SherpaOnnxGetOfflineStreamResult(stream)
            text = c.cast(got,c.POINTER(c.c_char_p))[0] or b""
            lib.SherpaOnnxDestroyOfflineRecognizerResult(got)
            return text
        finally:
            lib.SherpaOnnxDestroyOfflineStream(stream)
    answer(into,out,words)


def answer(into,out,work):
    def say(text):
        out.write(struct.pack("<I",len(text))+text)
    work(bytes(32000))                  # The first time is slower, so it is over before anybody speaks.
    say(b"ready")
    while True:
        head = into.read(4)
        if len(head)<4:
            os._exit(0)
        say(work(into.read(struct.unpack("<I",head)[0])))


def voices(lib):
    """Turns a piece of talking into the numbers that describe whose voice it is. who.py compares them."""
    import who
    P = c.c_void_p
    class Config(c.Structure):
        _fields_ = [("model",c.c_char_p),("threads",c.c_int32),("debug",c.c_int32),("provider",c.c_char_p)]
    def take(name,back,*takes):
        f = getattr(lib,"SherpaOnnx"+name)
        f.restype,f.argtypes = back,takes
        return f
    maker = take("CreateSpeakerEmbeddingExtractor",P,P)(c.byref(Config(who.FILE.encode(),2,0,b"cpu")))
    if not maker:
        raise RuntimeError("The model did not load")
    size = take("SpeakerEmbeddingExtractorDim",c.c_int32,P)(maker)
    new,feed = take("SpeakerEmbeddingExtractorCreateStream",P,P),take("OnlineStreamAcceptWaveform",None,P,c.c_int32,P,c.c_int32)
    over,drop = take("OnlineStreamInputFinished",None,P),take("DestroyOnlineStream",None,P)
    work,free = take("SpeakerEmbeddingExtractorComputeEmbedding",P,P,P),take("SpeakerEmbeddingExtractorDestroyEmbedding",None,P)
    def voice(pcm):
        n = len(pcm)//2
        stream = new(maker)
        try:
            feed(stream,16000,(c.c_float*n)(*[v/32768 for v in struct.unpack(f"<{n}h",pcm[:n*2])]),n)
            over(stream)
            got = work(maker,stream)
            if not got:
                return b""
            numbers = c.string_at(got,size*4).hex().encode()
            free(got)
            return numbers
        finally:
            drop(stream)
    return voice
