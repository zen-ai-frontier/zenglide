"""Says things out loud on this PC with a natural voice: free, without internet, and nothing leaves the PC for it.

The model is Supertone's Supertonic 3, fetched once and checked against fixed fingerprints. It stands in wherever the AI in use has
no voice of its own, or its voice doesn't answer. Like the speech model, it runs in a process of its own."""
from array import array
import json
import re
import struct
import threading
import time
import types
from faults import note
import local
import notes

HOST = "https://huggingface.co/csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11/resolve/cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4/"
FILES = (("tts.json",8253,"42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09"),
         ("unicode_indexer.bin",262144,"8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30"),
         ("voice.bin",517168,"67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8"),
         ("duration_predictor.int8.onnx",3700147,"c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
         ("vocoder.int8.onnx",25991073,"e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152"),
         ("text_encoder.int8.onnx",36416150,"c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
         ("vector_estimator.int8.onnx",78400833,"20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd"))
SIZE = "145 MB"
VOICES = {"theo":5,"miles":9,"nora":2,"iris":0}         # our names, and its numbers
LATIN = {"en","es","fr","de","it","pt","nl","pl"}       # of the languages in the settings, the ones it speaks
LETTERS = (("ja",r"[\u3040-\u30ff]"),(None,r"[\u4e00-\u9fff]"),("ko",r"[\uac00-\ud7af]"),(None,r"[ٹڈڑںےگچپ]"),("ar",r"[\u0600-\u06ff]"),("hi",r"[\u0900-\u097f]"),("ru",r"[\u0400-\u04ff]"),("el",r"[\u0370-\u03ff]"))
STEPS = 4                       # more sounds a little finer and takes longer
RATE = 24000
FIRST = re.compile(r".{24,}?[,;:—–] ")
MEMORY = 3.5                    # GB in the PC
fetch,helper = local.Fetch(FILES,HOST),local.Ears("say")
HERE = types.SimpleNamespace(id="here",name="this PC",says="local",mouth="local",line=lambda authorize:Line())


def possible():
    return local.engine() is not None and local.memory()>=MEMORY


def ready():
    try:
        return possible() and all((local.folder()/name).stat().st_size==size for name,size,_ in FILES)
    except OSError:
        return False


def me(voice=""):
    """What aloud.py needs to speak with it: who, the key holder and the voice."""
    return HERE,lambda headers:None,voice if voice in VOICES else next(iter(VOICES))


def get(app):
    """Fetch it, and use it from then on when nothing better is there."""
    def done():
        def tell():
            app.panel.settle()
            app.overlay.answers.show(fetch.error or "I have a natural voice now. It works without internet too. Change it in Settings, Voice.")
        app.post(tell)
    if notes.load()["voice"]=="windows" or not app.session.mouth():
        notes.save(voice="theo")
    fetch.start(done)


def resume(app):
    """A download that a restart cut short goes on by itself."""
    if notes.load()["voice"] in VOICES and possible() and not ready():
        get(app)


def remove():
    fetch.stop()
    helper.close()
    for name,_,_ in FILES:
        for one in (local.folder()/name,local.folder()/(name+".part")):
            one.unlink(missing_ok=True)


def tongue(text,language):
    """The language to read this in, or None for one it doesn't speak. The letters say more than the setting."""
    for name,letters in LETTERS:
        if re.search(letters,text):
            return name
    return language if language in LATIN else "en"


class Line:
    """Stands where a connection to a service would."""
    def __init__(self):
        self.service,self.stop = HERE,threading.Event()

    def cancel(self):
        self.stop.set()

    def sound(self,text,voice,heard):
        """heard(piece) gets it as it is made, and says whether to go on. A long sentence starts with its first part, to be heard sooner."""
        language = tongue(text,notes.load()["language"])
        if language is None:
            return                      # Then the voice in Windows says it.
        cut = FIRST.match(text) if len(text)>70 else None
        for words in (text[:cut.end()],text[cut.end():]) if cut else (text,):
            if self.stop.is_set():
                return
            ask = json.dumps({"text":words.strip(),"voice":VOICES.get(voice,5),"language":language}).encode()
            sound = helper.ask(ask,15+len(words)/8)
            for i in range(0,len(sound),9600):
                if self.stop.is_set() or heard(sound[i:i+9600]) is False:
                    return


def trim(sound,most=1.):
    """Whole numbers instead of fractions, without the long quiet it puts around everything."""
    whole = array("h",(max(-32768,min(32767,int(v*32000))) for v in sound))
    step = RATE//100
    loud = [i for i in range(0,len(whole),step) if max(map(abs,whole[i:i+step:4]),default=0)>260]
    if not loud:
        return b""
    return whole[max(0,loud[0]-2*step):loud[-1]+9*step].tobytes()


# ---- inside the helper ---------------------------------------------------------------

def speech(lib):
    """Turns one request into sound, 24000 samples a second."""
    import ctypes as c
    import os
    P,s,i,f = c.c_void_p,c.c_char_p,c.c_int32,c.c_float
    def shape(*fields):
        return type("Shape",(c.Structure,),{"_fields_":[(f"x{n}",x) if not isinstance(x,tuple) else x for n,x in enumerate(fields)]})
    Super = shape(*[(name,s) for name in ("duration","encoder","estimator","vocoder","settings","letters","style")])
    Model = shape(shape(s,s,s,s,f,f,f,s),("threads",i),i,("provider",s),shape(s,s,s,s,s,f,f,s),shape(s,s,s,s,f,s,s,s),shape(s,s,s,s,f,s),shape(s,s,s,s,s,s,f,f,f,f),shape(s,s,s,s,s,s,s,i),("super",Super))
    Config = shape(("model",Model),s,("most",i),s,("quiet",f))
    How = shape(("quiet",f),("speed",f),("voice",i),P,i,i,s,("steps",i),("extra",s),P,P,i,P,P,i)
    Sound = shape(("samples",c.POINTER(f)),("n",i),("rate",i))
    Out = shape(("samples",c.POINTER(f)),("n",i))
    def take(name,back,*takes):
        got = getattr(lib,"SherpaOnnx"+name)
        got.restype,got.argtypes = back,takes
        return got
    config = Config()
    config.model.threads,config.model.provider,config.most,config.quiet = max(2,min(6,(os.cpu_count() or 4)//2)),b"cpu",1,.2
    u = config.model.super
    u.duration,u.encoder,u.estimator,u.vocoder = b"duration_predictor.int8.onnx",b"text_encoder.int8.onnx",b"vector_estimator.int8.onnx",b"vocoder.int8.onnx"
    u.settings,u.letters,u.style = b"tts.json",b"unicode_indexer.bin",b"voice.bin"
    maker = take("CreateOfflineTts",P,P)(c.byref(config))
    if not maker:
        raise RuntimeError("The model did not load")
    make,free = take("OfflineTtsGenerateWithConfig",c.POINTER(Sound),P,s,P,P,P),take("DestroyOfflineTtsGeneratedAudio",None,P)
    new,feed = take("CreateLinearResampler",P,i,i,f,i),take("LinearResamplerResample",c.POINTER(Out),P,P,i,i)
    done,drop = take("LinearResamplerResampleFree",None,P),take("DestroyLinearResampler",None,P)
    def work(raw):
        ask = {"text":"Hello.","voice":5,"language":"en"} if raw[:1]==b"\0" else json.loads(raw)      # nothing in it: only getting warm
        how = How()
        how.quiet,how.speed,how.voice,how.steps,how.extra = .2,1.05,ask["voice"],STEPS,json.dumps({"lang":ask["language"]}).encode()
        got = make(maker,ask["text"].encode(),c.byref(how),None,None)
        if not got:
            return b""
        try:
            rate,n = got[0].rate,got[0].n
            change = new(rate,RATE,.99*.5*min(rate,RATE),6)
            out = feed(change,got[0].samples,n,1)
            try:
                return trim(out[0].samples[:out[0].n])
            finally:
                done(out)
                drop(change)
        finally:
            free(got)
    return work
