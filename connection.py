"""Signing in. OpenRouter runs the AI, and the user's own account there pays for it.

The browser hands back a one-time code to an address only this PC can reach (OAuth with PKCE).
The key it is swapped for is never shown, and Windows Credential Manager keeps it.
"""
import base64
import hashlib
import http.client
import http.server
import json
import secrets
import threading
import tkinter as tk
import urllib.parse
import spend
from card import FAINT,FIELD,INK,LINE,SOFT,WARN,Card
from faults import note
from hands import browse
import mark
import vault
from wire import HOST

CAP = 10            # dollars offered as the limit of a new key. The user can change it on OpenRouter's page
PATIENCE = 600      # seconds a sign-in code lasts
DONE = """<!doctype html><meta charset=utf-8><title>Zenglide</title><style>body{background:#12151b;color:#eef2fb;font:16px 'Segoe UI',sans-serif;
display:grid;place-items:center;height:95vh;text-align:center}p{color:#a3adc2}</style><div><h2>%s</h2><p>%s</p></div>"""


class Refused(ValueError):
    """Said to the user as it is."""


def ask(method,path,key=None,body=None):
    """One small call to OpenRouter. Returns (status, reply)."""
    conn = http.client.HTTPSConnection(HOST,timeout=12)
    try:
        headers = {"Accept":"application/json"}
        if key:
            headers["Authorization"] = "Bearer "+key
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method,path,None if body is None else json.dumps(body),headers)
        reply = conn.getresponse()
        raw = reply.read(200_000)
    except (OSError,http.client.HTTPException):
        raise Refused("Can't reach OpenRouter. Check your internet and try again.") from None
    finally:
        conn.close()
    try:
        found = json.loads(raw)
    except ValueError:
        found = {}
    return reply.status,found if isinstance(found,dict) else {}


def about(key):
    """What OpenRouter says about a key: what it has spent and what is left. Raises Refused when it is no good."""
    if not key or not key.isascii() or not key.isprintable() or " " in key or len(key)<12:
        raise Refused("That doesn't look like a key. Copy it again.")
    status,reply = ask("GET","/api/v1/key",key)
    if status in (401,403):
        raise Refused("That key didn't work. Copy it again, or make a new one.")
    if status!=200:
        raise Refused("OpenRouter is busy right now. Try again in a minute.")
    data = reply.get("data")
    return data if isinstance(data,dict) else {}


class Session:
    """The key in use. Only _authorize ever hands it on, to the connection that needs it."""
    def __init__(self):
        self._secret = None
        self.ready = False

    def forget(self):
        self.ready,self._secret = False,None

    def use(self,secret):
        self._secret,self.ready = secret,True

    def restore(self):
        self._secret = vault.load()
        self.ready = bool(self._secret)

    def remember(self):
        vault.save(self._secret)

    def about(self):
        return about(self._secret)

    def _authorize(self,headers):
        if not self._secret:
            raise RuntimeError("Sign in first")
        headers["Authorization"] = "Bearer "+self._secret


class SignIn:
    """One try at signing in through the browser."""
    def __init__(self):
        self.verifier,self.state = secrets.token_urlsafe(48),secrets.token_urlsafe(24)
        self.code = None
        self.stopped = threading.Event()
        mine = self
        class Page(http.server.BaseHTTPRequestHandler):
            timeout = 5
            def do_GET(self):
                parts = urllib.parse.urlsplit(self.path)
                query = urllib.parse.parse_qs(parts.query)
                got = lambda name:(query.get(name) or [""])[0]
                if parts.path!="/callback":
                    self.send_error(404)
                    return
                # Another page on this PC could call this address, so only the answer to our own question counts.
                good = bool(got("code")) and secrets.compare_digest(got("state").encode(),mine.state.encode())
                text = ("You're signed in","You can close this tab and go back to Zenglide.") if good else (
                    "Not signed in","Close this tab and try again from Zenglide.")
                raw = (DONE%text).encode()
                self.send_response(200 if good else 400)
                for name,value in (("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(raw))),("Referrer-Policy","no-referrer")):
                    self.send_header(name,value)
                self.end_headers()
                self.wfile.write(raw)
                if good:
                    mine.code = got("code")
            def log_message(self,*_):
                pass                    # The address holds the code.
        self.server = http.server.HTTPServer(("127.0.0.1",0),Page)
        self.server.timeout = .3
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        self.address = f"https://{HOST}/auth?"+urllib.parse.urlencode({
            "callback_url":f"http://localhost:{self.server.server_port}/callback","code_challenge":challenge,"code_challenge_method":"S256",
            "state":self.state,"key_label":"Zenglide","limit":CAP})

    def cancel(self):
        self.stopped.set()

    def wait(self):
        """The new key, or None when it was cancelled. Runs off the UI thread."""
        try:
            for _ in range(round(PATIENCE/.3)):
                if self.stopped.is_set():
                    return None
                self.server.handle_request()
                if self.code:
                    break
            else:
                raise Refused("That took too long, so the sign-in expired. Try again.")
        finally:
            self.server.server_close()
        status,reply = ask("POST","/api/v1/auth/keys",body={"code":self.code,"code_verifier":self.verifier,"code_challenge_method":"S256"})
        key = reply.get("key")
        if status!=200 or not isinstance(key,str) or not key:
            raise Refused("OpenRouter didn't accept that sign-in. Try again.")
        return key


def money(value):
    return f"${value:,.2f}" if isinstance(value,(int,float)) else None


class Account(Card):
    """Sign in, see what has been spent, sign out."""
    def __init__(self,app,done):
        super().__init__(app.root,"Zenglide · Account",400,428)
        self.app,self.done = app,done
        self.trying = None
        self.keep = True
        self.turn = .1
        self.serial = 0                 # each new page drops the answers meant for the one before
        self.ring = mark.Aurora(self.px(62))
        self.home() if not app.session.ready else self.inside()
        self.open()
        self.move()

    def close(self):
        self.serial += 1
        if self.trying:
            self.trying.cancel()
        super().close()

    def page(self,title,text):
        self.serial += 1
        self.clear()
        self.face = None
        self.text(title,40,122,19,INK,True,center=True)
        return self.text(text,44,156,13,SOFT,center=True)

    def move(self):
        """The same lights as the circle, slowly."""
        if not self.alive:
            return
        self.turn = (self.turn+.0032)%1
        from PIL import Image,ImageTk
        frame = Image.new("RGBA",(self.px(62),)*2)
        frame.alpha_composite(self.ring.pool())
        frame.alpha_composite(self.ring.frame(self.turn))
        self.photo = ImageTk.PhotoImage(frame,master=self.win)
        if self.face is None:
            self.face = self.canvas.create_image(self.px(200),self.px(78),image=self.photo)
        else:
            self.canvas.itemconfigure(self.face,image=self.photo)
        self.root.after(50,self.move)

    def later(self,work,then):
        """Do something slow away from the screen, then show the answer unless the user moved on."""
        serial = self.serial
        def run():
            try:
                answer,wrong = work(),None
            except Refused as exc:
                answer,wrong = None,str(exc)
            except Exception as exc:
                note(exc)
                answer,wrong = None,"Something went wrong. Try again."
            self.app.post(lambda:self.alive and serial==self.serial and then(answer,wrong))
        threading.Thread(target=run,daemon=True).start()

    # ---- the pages ---------------------------------------------------------------

    def home(self,wrong=None):
        y = self.page("Welcome to Zenglide","Say what you want done on your PC,\nand it does it while you keep working.")
        self.button("in","Sign in with OpenRouter",60,y+22,280,self.browser,main=True,h=44)
        self.link("key","I have a key",y+76,self.paste)
        if wrong:
            self.text(wrong,40,y+106,12.5,WARN,center=True)
        else:
            self.text("OpenRouter runs the AI. You pay them for what you use, and a few dollars of credit goes a long way.",50,y+106,12,FAINT,center=True)
        self.small()

    def small(self):
        self.canvas.create_line(self.px(40),self.px(362),self.px(360),self.px(362),fill=LINE)
        self.text("What you ask, and what is in the windows it uses, goes to the AI. So does sound while the microphone is on.",40,372,11.5,FAINT,center=True)

    def browser(self):
        try:
            self.trying = SignIn()
            browse(self.trying.address)
        except (OSError,RuntimeError):
            self.home("Your browser didn't open. Use “I have a key” instead.")
            return
        y = self.page("Finish in your browser","Sign in or make an account there,\nthen press Authorize.")
        self.button("again","Open the page again",100,y+22,200,lambda:browse(self.trying.address))
        self.link("back","Go back",y+76,self.back)
        self.small()
        self.later(self.trying.wait,lambda key,wrong:self.home(wrong) if wrong else key and self.check(key))

    def back(self):
        if self.trying:
            self.trying.cancel()
            self.trying = None
        self.home()

    def paste(self,wrong=None):
        y = self.page("Paste your key","It starts with sk-or-")
        p = self.px
        self.picture(self.slab(300,42,12,FIELD,LINE),50,y+18)
        self.entry = tk.Entry(self.canvas,show="•",relief="flat",bd=0,bg=FIELD,fg=INK,insertbackground="#b9c4dc",exportselection=False,
                              font=("Segoe UI",-p(14)),highlightthickness=0)
        for event in ("<<Copy>>","<<Cut>>"):
            self.entry.bind(event,lambda _:"break")
        self.canvas.create_window(p(66),p(y+28),window=self.entry,anchor="nw",width=p(268),height=p(22))
        self.entry.bind("<Return>",lambda _:self.enter())
        self.entry.focus_set()
        self.button("go","Connect",50,y+72,300,self.enter,main=True,h=44)
        self.link("get","Get a key",y+126,lambda:browse(f"https://{HOST}/keys"),x=62)
        self.link("back","Go back",y+126,self.home,x=286)
        if wrong:
            self.text(wrong,40,y+154,12.5,WARN,center=True)
        self.small()

    def enter(self):
        key = "".join(self.entry.get().split())
        if not key:
            self.entry.focus_set()
            return
        self.check(key,self.paste)

    def check(self,key,back=None):
        self.page("One moment","Checking with OpenRouter…")
        self.later(lambda:about(key),lambda info,wrong:(back or self.home)(wrong) if wrong else self.accept(key,info))

    def accept(self,key,info):
        self.app.session.use(key)
        try:
            self.app.session.remember()
        except RuntimeError:
            self.app.overlay.answers.show("Windows couldn't save your sign-in, so you will need to do it again next time.")
        if info.get("is_free_tier"):
            # Signed in, but nothing has ever been paid in, so the first request would only bring an error.
            y = self.page("You're signed in","One thing left. Zenglide needs a little credit in your OpenRouter account to run on.")
            self.button("add","Add credit",60,y+22,280,lambda:browse(f"https://{HOST}/credits"),main=True,h=44)
            self.link("go","I have credit, carry on",y+76,self.finish)
            self.small()
        else:
            self.finish()

    def finish(self):
        self.close()
        self.done()

    def inside(self):
        self.page("You're signed in","")
        self.button("add","Add credit",50,246,300,lambda:browse(f"https://{HOST}/credits"))
        self.button("out","Sign out",50,294,300,self.leave)
        self.small()
        def tell(info,wrong):
            if wrong:
                self.text(wrong,40,164,12.5,WARN,center=True)
                return
            today,month,left = (money(info.get(x)) for x in ("usage_daily","usage_monthly","limit_remaining"))
            self.text("  ·  ".join(x for x in (today and today+" today",month and month+" this month") if x),40,164,14,INK,center=True)
            parts = "  ·  ".join(f"{name} {'under $0.01' if cost<.01 else f'${cost:.2f}'}" for name,cost in spend.today()[:2])
            if parts:
                self.text(parts,40,212,12,SOFT,center=True)
            if left:
                self.text(f"{left} left of the limit on this sign-in",40,190,12.5,SOFT,center=True)
        self.later(self.app.session.about,tell)

    def leave(self):
        self.app.sign_out()
        self.home()


def setup(app,done):
    old = getattr(app,"account",None)
    if old and old.alive:
        old.open()
        return old
    app.account = Account(app,done)
    return app.account
