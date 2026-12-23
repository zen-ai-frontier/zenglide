"""A warm OpenRouter connection. Streams chat replies line by line, so work starts early."""
import base64
import http.client
import io
import json
import queue
import socket
import threading
import time
import wave
import spend

HOST = "openrouter.ai"
PATH = "/api/v1/chat/completions"
SPEECH = "/api/v1/audio/transcriptions"
HELP = {401:"Your key stopped working. Open the menu, then Account, to sign in again.",
        402:"You're out of credit. Open the menu, then Account, to add some.",
        403:"Your key hit its limit. You can change that at openrouter.ai.",
        404:"The AI isn't available with your OpenRouter privacy settings.",
        408:"The AI took too long. Try again.",429:"Too many requests just now. Wait a few seconds."}


def trouble(status):
    """What went wrong in plain words, with the number for anyone who needs to look it up."""
    return HELP.get(status,"The AI service had a problem. Try again in a moment.")+f" ({status})"


class Stopped(Exception):
    pass


class Trouble(RuntimeError):
    """A passing problem with the connection or the service. Worth asking again."""


class Wire:
    """One request at a time. Keeps its TLS session open between requests."""
    def __init__(self,authorize,factory=http.client.HTTPSConnection):
        self.authorize,self.factory = authorize,factory
        self.conn = None
        self.last = 0.
        self.busy = threading.Lock()
        self.stop = threading.Event()

    def warm(self):
        """Do the slow handshake before it is needed. Failure is left for the real request."""
        with self.busy:
            if self.conn is not None and time.monotonic()-self.last>45:
                self.drop()             # Idle too long. The server has probably hung up.
            if self.conn is None:
                try:
                    self.open()
                except OSError:
                    self.drop()

    def open(self):
        self.conn = self.factory(HOST,timeout=30)
        self.conn.connect()
        self.last = time.monotonic()
        self.conn.sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)

    def drop(self):
        conn,self.conn = self.conn,None
        if conn:
            conn.close()

    def cancel(self):
        self.stop.set()
        conn = self.conn
        sock = conn and conn.sock
        if sock:
            # Closing alone leaves a blocked Windows read waiting. Detach the handle first.
            try:
                socket.close(sock.detach())
            except OSError:
                pass

    def request(self,path,body):
        headers = {"Content-Type":"application/json"}
        self.authorize(headers)
        data = json.dumps(body,allow_nan=False).encode("utf-8")
        for fresh in (False,True):
            if self.stop.is_set():
                raise Stopped()
            reused = self.conn is not None and not fresh
            try:
                if fresh:
                    self.drop()
                if self.conn is None:
                    self.open()
                self.conn.request("POST",path,data,headers)
                reply = self.conn.getresponse()
            except (OSError,http.client.HTTPException):
                self.drop()
                # An idle connection the server already closed. Nothing was processed.
                if reused and not self.stop.is_set():
                    continue
                raise
            if reply.status!=200:
                reply.read()
                kind = Trouble if reply.status in (408,429) or reply.status>=500 else RuntimeError
                raise kind(trouble(reply.status))
            self.last = time.monotonic()
            return reply

    def guarded(self,work):
        with self.busy:
            if self.stop.is_set():
                raise Stopped()
            try:
                return work()
            except BaseException as exc:
                # A half-read reply must never be mistaken for the next one.
                self.drop()
                if self.stop.is_set():
                    raise Stopped() from None
                if isinstance(exc,OSError) or isinstance(exc,http.client.HTTPException):
                    raise Trouble("Lost the connection to the AI. Check your internet.") from None
                if isinstance(exc,ValueError):
                    raise Trouble("I got a garbled reply from the AI. Try that again.") from None
                raise

    def lines(self,body,heard,part=None):
        """Call heard(line) for each finished line of the reply, and part(text) as one grows. Returns the whole reply."""
        def work():
            reply = self.request(PATH,dict(body,stream=True))
            whole,rest = [],""
            while True:
                raw = reply.readline()
                if self.stop.is_set():
                    raise Stopped()
                if not raw:
                    break
                if not raw.startswith(b"data:"):
                    continue
                raw = raw[5:].strip()
                if raw==b"[DONE]":
                    reply.read()
                    break
                piece = json.loads(raw)
                if piece.get("usage"):
                    spend.add(body.get("model"),piece["usage"])
                if piece.get("error"):
                    raise Trouble("The AI service had a problem. Try again.")
                choices = piece.get("choices")
                text = choices[0].get("delta",{}).get("content") if choices else None
                if text:
                    whole.append(text)
                    rest += text
                    while "\n" in rest:
                        line,rest = rest.split("\n",1)
                        if line.strip():
                            heard(line.strip())
                    if part and rest:
                        part(rest)
            if rest.strip():
                heard(rest.strip())
            return "".join(whole)
        return self.guarded(work)

    def transcribe(self,pcm,model,language="en",prompt=""):
        out = io.BytesIO()
        with wave.open(out,"wb") as audio:
            audio.setparams((1,2,16000,0,"NONE","NONE"))
            audio.writeframes(pcm)
        body = {"model":model,"language":language,"input_audio":{
            "format":"wav","data":base64.b64encode(out.getvalue()).decode("ascii")}}
        if prompt:
            body["prompt"] = prompt
        def work():
            got = json.loads(self.request(SPEECH,body).read(1_000_000))
            spend.add(model,got.get("usage"))
            text = got.get("text")
            return text if isinstance(text,str) else ""
        return self.guarded(work)


class Race:
    """Asks twice at once and follows whichever useful answer starts first.

    Reply times swing a lot from one request to the next. The slower copy is left to finish
    quietly, so its connection stays warm for the next step.
    """
    def __init__(self,authorize,runners=2,spare=2,make=Wire):
        self.wires = [make(authorize) for _ in range(runners+spare)]
        self.runners = runners
        self.stop = threading.Event()

    def warm(self):
        jobs = [threading.Thread(target=x.warm,daemon=True) for x in self.wires[:self.runners+1]]
        for job in jobs:
            job.start()

    def cancel(self):
        self.stop.set()
        for wire in self.wires:
            wire.cancel()

    def lines(self,body,heard,good=lambda line:True,newer=lambda:False,part=None,begun=lambda text:False,copies=None):
        """newer() is asked while waiting. If it says yes before a reply starts, returns None.

        part() sees a line while it is still being written. begun() says when that is worth following."""
        if self.stop.is_set():
            raise Stopped()
        news = queue.SimpleQueue()
        free = sorted(self.wires,key=lambda x:(x.busy.locked(),x.conn is None))[:copies or self.runners]
        def run(wire):
            try:
                news.put((wire,"end",wire.lines(body,lambda line:news.put((wire,"line",line)),
                                                 *([lambda text:news.put((wire,"part",text))] if part else []))))
            except BaseException as exc:
                news.put((wire,"error",exc))
        for wire in free:
            threading.Thread(target=run,args=(wire,),daemon=True).start()
        lead,early,left = None,{wire:[] for wire in free},len(free)
        error = whole = None
        while True:
            try:
                wire,what,item = news.get(timeout=.05)
            except queue.Empty:
                if self.stop.is_set():
                    raise Stopped() from None
                if lead is None and newer():
                    return None
                continue
            if self.stop.is_set():
                raise Stopped()
            if lead and wire is not lead:
                continue
            if what=="part":
                if lead is None and begun(item):
                    lead = wire
                    for line in early[wire]:
                        heard(line)
                if lead:
                    part(item)
                continue
            if what=="line":
                early[wire].append(item)
                if lead is None and good(item):
                    lead = wire
                    for line in early[wire]:
                        heard(line)
                elif lead:
                    heard(item)
                continue
            if lead:
                if what=="error":
                    raise item
                return item
            left -= 1
            if what=="error":
                error = item
            elif whole is None:
                whole = wire,item
            if not left:
                if whole is None:
                    raise error
                for line in early[whole[0]]:
                    heard(line)
                return whole[1]
