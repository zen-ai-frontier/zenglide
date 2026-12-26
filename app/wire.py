"""A warm connection to the AI. Streams chat replies line by line, so work starts early."""
import base64
import http.client
import io
import json
import queue
import secrets
import socket
import threading
import time
import wave
import brain
import spend

HELP = {401:"Your key stopped working. Open the menu, then Settings, Your AI, to connect again.",
        402:"You're out of credit. Open the menu, then Settings, Your AI, to add some.",
        403:"Your key hit its limit. You can change that where you made it.",
        404:"That AI isn't available to your key. If you use OpenRouter, check its privacy settings.",
        408:"The AI took too long. Try again.",429:"Too many requests just now. Wait a few seconds."}


def trouble(status,help={}):
    """What went wrong in plain words, with the number for anyone who needs to look it up."""
    return help[status] if status in help else HELP.get(status,"The AI service had a problem. Try again in a moment.")+f" ({status})"


class Stopped(Exception):
    pass


class Trouble(RuntimeError):
    """A passing problem with the connection or the service. Worth asking again."""


class Wire:
    """One request at a time. Keeps its TLS session open between requests."""
    def __init__(self,authorize,factory=None,service=None):
        self.authorize,self.factory = authorize,factory
        self.service = service or brain.OpenRouter()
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
        self.conn = self.service.connection(30,self.factory)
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

    def request(self,path,body,kind="application/json"):
        headers = {"Content-Type":kind}
        self.authorize(headers)
        data = body if isinstance(body,bytes) else json.dumps(body,allow_nan=False).encode("utf-8")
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
                status = self.service.problem(reply.status,reply.read() or b"")
                raise (Trouble if status in (408,429) or status>=500 else RuntimeError)(trouble(status,self.service.help))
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
            reply = self.request(self.service.chat,self.service.body(dict(body,stream=True)))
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
                text,usage,wrong = self.service.piece(piece)
                if usage:
                    spend.add(body.get("model"),usage)
                if isinstance(wrong,str):
                    raise RuntimeError(wrong)
                if wrong:
                    raise Trouble("The AI service had a problem. Try again.")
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

    def sound(self,text,voice,heard):
        """Turn words into speech. heard(piece) gets it as it arrives, 24000 samples a second, and says whether to go on."""
        def work():
            reply = self.request(self.service.mouth,self.service.speak(text,voice))
            for piece in self.service.sounds(reply):
                if self.stop.is_set() or heard(piece) is False:
                    raise Stopped()
            spend.add(self.service.says,{"cost":len(text)*self.service.price})
        return self.guarded(work)

    def transcribe(self,pcm,model,language="en",prompt="",made="wav"):
        """What was said. pcm is 16000 samples a second, or a whole sound file of the kind that made names."""
        out = io.BytesIO()
        if made!="wav":
            out.write(pcm)
        else:
            with wave.open(out,"wb") as audio:
                audio.setparams((1,2,16000,0,"NONE","NONE"))
                audio.writeframes(pcm)
        where = self.service.speech
        sound = {"format":made,"data":base64.b64encode(out.getvalue()).decode("ascii")}
        kind = "application/json"
        if where=="chat":
            body = {"model":model,"max_tokens":2000,"reasoning_effort":"low","messages":[{"role":"user","content":[
                {"type":"text","text":brain.WRITE+(f" The language is probably {language}." if language else "")+(f" Said just before: {prompt}" if prompt else "")},
                {"type":"input_audio","input_audio":sound}]}]}
            where = self.service.chat
        elif isinstance(self.service,brain.OpenRouter):
            body = {"model":model,"input_audio":sound,**({"language":language} if language else {}),**({"prompt":prompt} if prompt else {})}
        else:
            body,kind = form(self.service.spoken(model,language,prompt),out.getvalue(),made)
        def work():
            got = json.loads(self.request(where,body,kind).read(1_000_000))
            spend.add(model,got.get("usage"))
            text = self.service.whole(got).strip() if "choices" in got else got.get("text")
            return text if isinstance(text,str) else ""
        return self.guarded(work)


def form(fields,sound,made="wav"):
    """A web form with one sound file in it, which is how most services take speech."""
    edge = "zenglide"+secrets.token_hex(12)
    parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8") for k,v in fields.items() if v]
    parts.append(f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="speech.{made}"\r\nContent-Type: audio/{made}\r\n\r\n'.encode()+sound+b"\r\n")
    return b"".join(parts)+f"--{edge}--\r\n".encode(),"multipart/form-data; boundary="+edge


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
