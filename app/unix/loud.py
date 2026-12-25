"""The loudspeaker, and the voice that is built into this computer. sound.py knows how this system plays."""
from array import array
import io
import math
import threading
import time
import wave
from sound import Out,speech

RATE = 24000
STEP = RATE//50                 # 20 ms at a time, so a pause is heard at once


class Speaker:
    """Plays sound while it is still arriving."""
    def __init__(self,rate=RATE):
        self.rate = rate
        self.out = Out(rate)
        self.waiting,self.lock,self.more = bytearray(),threading.Lock(),threading.Event()
        self.written = self.sent = 0
        self.levels = []            # how loud each twentieth of a second is
        self.held = self.done = False
        self.wrong = None
        self.end = 0.               # when the last of it will have been heard
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        try:
            while not self.done:
                with self.lock:
                    piece = b"" if self.held else bytes(self.waiting[:STEP*2])
                    del self.waiting[:len(piece)]
                    if not piece:
                        self.more.clear()
                if not piece:
                    self.more.wait(.2)
                    continue
                self.out.write(piece)
                self.sent += len(piece)//2
                self.end = time.monotonic()+self.out.late()
        except OSError as exc:
            self.wrong = exc
        finally:
            self.out.close()

    def put(self,sound):
        if not sound:
            return
        if self.wrong:
            raise OSError("the speaker went away")
        with self.lock:
            self.waiting += sound
        self.written += len(sound)//2
        step = RATE//20
        heard = array("h",sound)
        for i in range(0,len(heard),step):
            piece = heard[i:i+step:6]
            self.levels.append((max(1,(i+self.written-len(heard))//step),min(1.,(sum(x*x for x in piece)/max(1,len(piece)))**.5/6500)))
        self.more.set()

    def played(self):
        if self.wrong:
            return self.written         # Nobody may wait for a speaker that is gone.
        return max(0,self.sent-round(max(0,self.end-time.monotonic())*self.rate))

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
        self.held = on
        self.more.set()

    def close(self):
        self.done = True
        self.more.set()
        if self.thread is not threading.current_thread():
            self.thread.join(1)


def pcm(raw,rate=RATE):
    """The sound in a wav file as one row of numbers at our own speed."""
    with wave.open(io.BytesIO(raw)) as f:
        wide,ways,own = f.getsampwidth(),f.getnchannels(),f.getframerate()
        data = array("h",f.readframes(1<<28)) if wide==2 else array("h")        # Programs that write to a pipe don't know the length beforehand.
    data = data[::ways]
    if own==rate or not data:
        return data.tobytes()
    k,last = own/rate,len(data)-1
    out = array("h")
    for i in range(int(len(data)/k)):
        x = i*k
        a = int(x)
        out.append(round(data[a]+(data[min(a+1,last)]-data[a])*(x-a)))
    return out.tobytes()


def play(tune):
    """A whole short sound."""
    try:
        box = Speaker()
        box.put(pcm(tune))
        until = time.monotonic()+20
        while box.played()<box.written and time.monotonic()<until:
            time.sleep(.03)
        time.sleep(.05)
        box.close()
    except (OSError,EOFError,wave.Error):
        pass


def builtin(reply,parts,kept,holding):
    """The voice that came with the computer. Nothing leaves it."""
    for first,letters,words in parts:
        if reply.brief:
            return
        sound = pcm(speech(words))
        if reply.off:
            return
        box,held = Speaker(),False
        try:
            box.put(sound)
            reply.loud = box.loud
            while box.played()<box.written and not reply.off:
                if holding.is_set()!=held:
                    held = not held
                    box.pause(held)
                spot = first+letters*min(1.,box.played()/max(1,box.written))
                reply.where = lambda spot=spot:spot
                time.sleep(.04)
        finally:
            reply.loud = lambda:0.
            box.close()
