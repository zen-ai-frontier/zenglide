"""The default microphone. No device access until the user presses Start. sound.py knows how this system records."""
import threading
import time
from sound import In

RATE = 16000


class Capture:
    seconds = 15
    size = 3200                 # 100 ms pieces, so callers can hear a pause while recording
    def __init__(self):
        self.pieces,self.lock,self.source,self.thread,self.wrong = [],threading.Lock(),None,None,None
        self.most = self.seconds*RATE*2//self.size

    def start(self):
        try:
            self.source = In(RATE)
        except OSError as exc:
            raise RuntimeError(f"Cannot open the default 16 kHz microphone ({exc})") from None
        self.started = time.monotonic()
        self.thread = threading.Thread(target=self.run,args=(self.source,),daemon=True)
        self.thread.start()

    def full(self):
        return len(self.pieces)>=self.most

    def run(self,source):
        """Reads until it is closed. Only this thread touches the device, so closing can never pull it away in the middle."""
        try:
            while self.source is source:
                piece = source.read(self.size)
                with self.lock:
                    if self.source is not source or self.full():
                        break
                    self.pieces.append(piece)
        except OSError as exc:
            self.wrong = exc
        finally:
            source.close()

    def chunks(self):
        """Completed pieces so far."""
        with self.lock:
            return list(self.pieces)

    def finish(self):
        try:
            return b"".join(self.chunks())
        finally:
            self.close()

    def close(self):
        source,self.source = self.source,None
        if source and self.thread is not threading.current_thread():
            self.thread.join(1)


class Stream(Capture):
    """Endless capture. Each piece is read once and never piles up."""
    size = 1600                 # 50 ms
    seconds = 3
    def full(self):
        if len(self.pieces)>=self.most:
            del self.pieces[0]          # Nobody listened for three seconds. The oldest goes.
        return False

    def fresh(self):
        """Pieces finished since the last call, oldest first."""
        if self.wrong:
            raise RuntimeError(f"The microphone went away ({self.wrong})")
        with self.lock:
            got,self.pieces = self.pieces,[]
        return got
