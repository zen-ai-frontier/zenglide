"""Knows the user's voice, when they want that, so a television or somebody else in the room can't interrupt or give orders.

The user reads three lines once. What is kept is a list of numbers that describes the voice, locked by Windows to this user. It is not
a recording, and it never leaves this PC. The small model that works them out is WeSpeaker's CAM++, fetched once and checked."""
from array import array
import json
import math
import struct
import threading
import time
from faults import note
import local
from microphone import Stream
import notes
from plan import crypt

FILE = "wespeaker_en_voxceleb_CAM++_LM.onnx"
FILES = ((FILE,29281678,"0be5daa2973ccf935ff75016ac908e78a2b8bba6b0d92a4d51474a6f4e767704"),)
HOST = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
STRANGER = .33                  # a whole sentence below this is somebody else
LINES = ("Hi, this is my normal voice, the way I talk to my computer.","Open my email and read me the newest message, please.","Wait, stop there. What is the weather going to be like tomorrow?")
fetch,helper = local.Fetch(FILES,HOST),local.Ears("who")
held = None                     # (the file it came from, the voice)


def file():
    return notes.FILE.with_name("myvoice.bin")


def ready():
    try:
        return local.engine() is not None and (local.folder()/FILE).stat().st_size==FILES[0][1]
    except OSError:
        return False


def known():
    """The user's voice as numbers, or None when it was never learned."""
    global held
    if held is None or held[0]!=file():
        try:
            got = [float(x) for x in json.loads(crypt(file().read_bytes(),False))]
            held = file(),got if len(got)>=64 else None
        except (OSError,ValueError,TypeError):
            held = file(),None
    return held[1]


def on():
    return bool(notes.load()["mine"] and known() and ready())


def enough(seconds):
    """How alike it has to be to count as the user. The more there is to go by, the surer it can be."""
    return .33 if seconds<.8 else .40 if seconds<1.2 else .46


def unit(v):
    size = math.sqrt(sum(x*x for x in v)) or 1.
    return [x/size for x in v]


def alike(a,b):
    return sum(x*y for x,y in zip(a,b))


def mark(pcm):
    """The voice in this sound, as numbers."""
    got = array("f",bytes.fromhex(helper.hear(pcm)))
    return unit(got) if got else None


def score(pcm):
    """How much this sounds like the user: 1 is exactly, strangers are around 0.1. None when that can't be said."""
    me = known()
    try:
        got = mark(pcm) if me and len(pcm)>=9600 else None
    except (OSError,RuntimeError,ValueError) as exc:
        note(exc)
        return None
    return alike(me,got) if got else None


def keep(marks):
    global held
    me = unit([sum(x) for x in zip(*marks)])
    file().parent.mkdir(exist_ok=True)
    file().write_bytes(crypt(json.dumps([round(x,5) for x in me]).encode(),True))
    held = file(),me


def forget():
    global held
    held = None
    notes.save(mine=False)
    file().unlink(missing_ok=True)


def remove():
    fetch.stop()
    helper.close()
    file().unlink(missing_ok=True)
    for name in (FILE,FILE+".part"):
        (local.folder()/name).unlink(missing_ok=True)


class Learn:
    """Listens to the user reading three lines."""
    def __init__(self,say,done):
        self.say,self.done,self.ending = say,done,threading.Event()
        threading.Thread(target=self.run,daemon=True).start()

    def stop(self):
        self.ending.set()

    def run(self):
        from ears import Phrases
        mic,marks,good = None,[],False
        try:
            helper.warm()
            mic = Stream()
            mic.start()
            for n,line in enumerate(LINES):
                self.say(f"Read this out loud ({n+1} of {len(LINES)}): “{line}”")
                phrases,sound,since = Phrases(),b"",time.monotonic()
                while not self.ending.is_set():
                    for piece in mic.fresh():
                        got = phrases.feed(piece)
                        if got:
                            sound += got
                    if len(sound)>=32000*2 and not phrases.parts and phrases.quiet>.7:
                        break
                    if time.monotonic()-since>25:
                        self.say("I couldn't hear enough. Check the microphone in Windows Settings, Sound, and try again.")
                        return
                    time.sleep(.03)
                if self.ending.is_set():
                    return
                marks.append(mark(sound))
            if min(alike(marks[0],marks[1]),alike(marks[1],marks[2]),alike(marks[0],marks[2]))<.4:
                self.say("Those three sounded like different people, or it was loud around you. Find a quieter moment and try again.")
                return
            keep(marks)
            good = True
        except (OSError,RuntimeError,ValueError) as exc:
            note(exc)
            self.say("That didn't work. Check that a microphone is plugged in, then try again.")
        finally:
            if mic:
                mic.close()
            self.done(good)
