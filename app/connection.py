"""Setting up: which AI Zenglide runs on, and how it should behave.

Every service gets the user's own key, checked before the old one is let go. Windows Credential Manager keeps them.
With OpenRouter the browser can hand the key over by itself: it brings a one-time code to an address only this PC can
reach (OAuth with PKCE), and the key it is swapped for is never shown.
"""
import base64
import hashlib
import http.server
import json
import math
import secrets
import threading
import time
import tkinter as tk
import urllib.parse
from PIL import Image,ImageDraw,ImageTk
import brain
import hearing
import lips
import local
import door
import notes
import plan
import shortcut
import spend
import summon
from brain import Refused
from card import FAINT,FIELD,INK,LINE,SOFT,WARN,Card
from faults import note
from hands import browse
import mark
from microphone import Stream
from pointer import artwork
from spoken import rms_dbfs
import vault
import system

HOST = brain.OpenRouter.host
CAP = 10            # dollars offered as the limit of a new key. The user can change it on OpenRouter's page
PATIENCE = 600      # seconds a sign-in code lasts
MINT = "#86facc"
DONE = """<!doctype html><meta charset=utf-8><title>Zenglide</title><style>body{background:#12151b;color:#eef2fb;font:16px 'Segoe UI',sans-serif;
display:grid;place-items:center;height:95vh;text-align:center}p{color:#a3adc2}</style><div><h2>%s</h2><p>%s</p></div>"""


def ask(method,path,key=None,body=None):
    """One small call to OpenRouter. Returns (status, reply)."""
    return brain.ask(brain.OpenRouter(),method,path,key,body,12)


def about(key):
    """What OpenRouter says about a key: what it has spent and what is left. Raises Refused when it is no good."""
    brain.sound(key)
    status,reply = ask("GET","/api/v1/key",key)
    if status in (401,403):
        raise Refused("That key didn't work. Copy it again, or make a new one.")
    if status!=200:
        raise Refused("OpenRouter is busy right now. Try again in a minute.")
    data = reply.get("data")
    return data if isinstance(data,dict) else {}


class Session:
    """The keys, and which AI is in use. Only _authorize and its like ever hand a key on, to the service it belongs to."""
    def __init__(self):
        self._secret = None
        self.ready = False
        self.service = brain.OpenRouter()

    def forget(self):
        self.ready,self._secret = False,None

    def use(self,secret,service=None):
        self.service = service or brain.OpenRouter()
        self._secret,self.ready = secret,True

    @staticmethod
    def kept(name):
        """A service as it was last set up."""
        return brain.make(name,**(notes.load()["known"].get(name) or {}))

    def restore(self,name=None):
        name = name or notes.load()["ai"] or "openrouter"
        try:
            service = self.kept(name)
        except Refused:
            service = brain.OpenRouter()
        secret = self.secret(service.id)
        if not secret and (service.needs_key or not service.host):
            return False
        self.use(secret,service)
        return True

    @staticmethod
    def secret(name):
        """What opens a service: its key, or for ChatGPT the sign-in that renews itself."""
        if name=="chatgpt":
            kept = plan.Plan()
            return kept if kept.ready else None
        return vault.load(*([] if name=="openrouter" else [vault.label(name)]))

    def remember(self):
        self.keep(self._secret,self.service)
        notes.save(ai=self.service.id)

    @staticmethod
    def keep(secret,service):
        if isinstance(secret,plan.Plan):
            plan.write(secret.got)
        elif secret:
            vault.save(secret,*([] if service.id=="openrouter" else [vault.label(service.id)]))
        made = {"quick":service.quick_model,"careful":service.careful_model,"hears":service.hears,"address":getattr(service,"address","")}
        notes.save(known={**notes.load()["known"],service.id:{k:v for k,v in made.items() if v}})

    def others(self):
        """Services that are set up as well, apart from the one in use."""
        return [x for x in dict.fromkeys(["openrouter",*notes.load()["known"]]) if x in brain.ALL and not (self.ready and x==self.service.id)
                and (self.secret(x) or not brain.ALL[x].needs_key)]

    def helper(self,can):
        """(service, key holder) for something the AI in use may not be able to do. Only ever a service the user set up."""
        if self.ready and can(self.service):
            return self.service,self._authorize
        for name in ("openrouter","openai","google","xai","anthropic","chatgpt"):
            if not can(brain.ALL[name]) or self.ready and name==self.service.id:
                continue
            key = self.secret(name) if name=="openrouter" or name in notes.load()["known"] else None
            if key:
                service = self.kept(name)
                return service,lambda headers:service.headers(key,headers)
        return None

    def hosts(self):
        """Who can turn speech into words online."""
        return self.helper(lambda service:bool(service.speech))

    def ears(self):
        """Who turns speech into words: this PC when the user chose that, otherwise a service that can."""
        if local.own():
            return local.HERE,lambda headers:None
        return self.hosts() or ((local.HERE,lambda headers:None) if local.own(only=True) else None)

    def mouth(self):
        """Who can say things out loud with a natural voice."""
        return self.helper(lambda service:bool(service.mouth))

    def looker(self):
        """Who looks things up on the web."""
        return self.helper(lambda service:service.looks)

    def about(self):
        return about(self._secret)

    def _authorize(self,headers):
        if not self.ready:
            raise RuntimeError("Connect an AI first. Open the menu, then Settings, Your AI.")
        self.service.headers(self._secret,headers)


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


STEPS = "hello","ai","voice","ask","keys","ready"
ASKING = (("matters","Only when it matters","Before it pays, sends, deletes, installs or runs something."),
          ("every","Before every step","Before each click and everything it types."),
          ("never","Never","It gets on with it. Esc always stops it."))


class Account(Card):
    """Setting up from the first hello, or only the page about the AI."""
    TOP = 150                           # the sky
    def __init__(self,app,done,guide=False):
        super().__init__(app.root,"Zenglide · Setup" if guide else "Zenglide · Your AI",520,580)
        self.app,self.done,self.guide = app,done,guide
        self.trying = self.mic = self.entry = None
        self.turn = .1
        self.serial = 0                 # each new page drops the answers meant for the one before
        self.way,self.goal,self.glow = 0.,0.,.25
        self.listening = False          # waiting for the user to press the shortcut
        self.recording = False          # or a new one
        self.fresh = guide and not app.session.ready and not notes.load()["seen"]
        if self.fresh:
            notes.save(ask="matters")       # Somebody new who closes this early is still asked first.
        glider = artwork(1.7*self.scale).rotate(-128,Image.Resampling.BICUBIC,expand=True) if guide else None
        self.sky = mark.Sky(self.px(520),self.px(self.TOP),glider,len(STEPS) if guide else 0)
        self.win.bind("<Key>",self.typed,add="+")
        if guide:
            self.hello()
        elif app.session.ready:
            self.inside()
        else:
            self.home()
        self.open()
        self.move()

    def close(self):
        self.serial += 1
        self.quiet()
        if self.recording:
            self.record(False)
        if self.trying:
            self.trying.cancel()
        super().close()

    def quiet(self):
        mic,self.mic = self.mic,None
        if mic:
            mic.close()

    def page(self,title,text,step=None):
        self.serial += 1
        self.quiet()
        self.listening = False
        if self.recording:
            self.record(False)
        self.entry = None
        self.clear()
        self.face = None
        self.move(False)
        if step:
            self.goal = STEPS.index(step)/(len(STEPS)-1)
        self.text(title,40,172,23,INK,True,center=True)
        return self.text(text,56,210,14,SOFT,center=True) if text else 210

    def move(self,again=True):
        """The lights, slowly, and the glider on its way to the next step."""
        if not self.alive:
            return
        self.turn = (self.turn+.0016)%1
        self.way += (self.goal-self.way)*.09
        aim = .3+.7*self.goal if self.guide else .7
        self.glow += (aim-self.glow)*.06
        self.photo = ImageTk.PhotoImage(self.sky.frame(self.turn,self.glow,self.way if self.guide else None).convert("RGB"),master=self.win)
        if self.face is None:
            self.face = self.canvas.create_image(0,0,image=self.photo,anchor="nw")
            self.canvas.tag_lower(self.face)
        else:
            self.canvas.itemconfigure(self.face,image=self.photo)
        if again:
            self.root.after(24 if abs(self.goal-self.way)>.004 else 50,self.move)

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

    def bottom(self,back=None,text=None):
        """The way back, always in the same place, and a quiet line above it."""
        if text:
            self.text(text,48,486,12.5,FAINT,center=True)
        if back:
            self.link("back","Go back",542,back)

    def wrong(self,text,y):
        if text:
            self.text(text,48,y,13,WARN,center=True)

    # ---- the first hello ----------------------------------------------------------

    def hello(self):
        self.page("Welcome to Zenglide","Say what you want done on your PC,\nand it does it while you keep working.","hello")
        self.button("start","Set it up",110,290,300,self.home,main=True,h=48)
        self.text("It takes about a minute. You can change everything later.",48,352,13,FAINT,center=True)
        if self.app.session.ready:
            self.link("skip","Keep everything as it is",390,self.close)

    # ---- choosing the AI -----------------------------------------------------------

    def home(self,wrong=None):
        """Every way to connect an AI. What is connected now stays until another one works."""
        ready = self.app.session.ready
        self.page("Choose your AI","Use a plan you already have, or pay as you go.","ai")
        y = 244
        kept = self.app.session.others()
        before = "You connected this before. Press to use it again"
        for i,(name,label,text,act,sign) in enumerate((
                ("plan","Continue with ChatGPT",before if "chatgpt" in kept else "Uses the ChatGPT plan you already pay for",self.plan,"\ue8bd"),
                ("claude","Use my Claude plan",before if "anthropic" in kept else "Max, Ultra and Team pay for it every month",self.claude,"\ue71b"),
                ("in","Sign in with OpenRouter",before if "openrouter" in kept else "One account that has every AI. Pay for what you use",self.browser,"\ue774"),
                ("key","Use my own key","Claude, OpenAI, Gemini, Grok, DeepSeek or OpenRouter",self.paste,"\ue8d7"))):
            whose = {"plan":"chatgpt","claude":"anthropic","in":"openrouter"}.get(name)
            if whose in kept:
                act = lambda n=whose:self.again(n)
            self.option(name,label,text,y,act,icon=sign,tint=i/3)
            y += 60
        extra = [x for x in kept if x not in ("chatgpt","openrouter","anthropic")][:1]
        for x in extra:
            self.link("use0",f"Go back to {brain.ALL[x].name if x!='own' else 'your server'}",492,lambda:self.again(x),70)
        self.link("server","Use my own server",492,self.server,300 if extra else None)
        if wrong:
            self.wrong(wrong,518)
        self.bottom((self.voice if self.guide else self.inside) if ready else self.hello if self.guide else None,
                    None)
        if ready and self.guide:
            self.canvas.delete("back")
            self.link("back",f"Keep {self.app.session.service.name}",542,self.voice)

    # ---- plans people already pay for -----------------------------------------------

    def plan(self):
        """OpenAI's own page asks whether Zenglide may use the plan."""
        try:
            self.trying = plan.SignIn(DONE)
            browse(self.trying.address)
        except (OSError,RuntimeError):
            self.home("Your browser didn't open. Use your own key instead.")
            return
        self.page("Finish in your browser","Sign in to ChatGPT there and allow Zenglide\nto use your plan. Then come back.","ai")
        self.button("again","Open the page again",150,290,220,lambda:browse(self.trying.address))
        self.bottom(self.back,"Your password stays with OpenAI. Zenglide never sees it.")
        self.later(self.trying.wait,lambda got,wrong:self.home(wrong) if wrong else got and self.check(brain.ChatGPT(),got))

    def planned(self):
        """Said once, the way OpenAI asks apps to."""
        self.page("You're using your ChatGPT plan","What Zenglide does counts towards the limits of your plan,\nnot towards a bill from Zenglide. See or limit it in ChatGPT.","ai")
        self.button("go","Got it",110,300,300,self.after_ai,main=True,h=46)
        self.button("usage","Manage usage",110,360,300,lambda:browse(brain.ChatGPT.money))
        self.text("This is a preview by OpenAI, so it can change. ChatGPT plans don't listen or speak for other apps, so Zenglide can do that itself, free, on your PC.",56,430,12.5,FAINT,center=True)

    def claude(self):
        """Anthropic doesn't let other apps sign in with a plan, but the bigger plans come with money for a key, and a key can do everything."""
        self.page("Use your Claude plan","Max, Ultra and Team plans include money for a key.\nWith that key you talk to Zenglide like any other AI.","ai")
        self.option("one","1.  Switch the money on","Opens Claude. Under API credits, press Link organization",268,lambda:browse(brain.Claude.plan))
        self.option("two","2.  Make a key","Opens Claude's page for keys. Copy the new key",330,lambda:browse(brain.Claude.keys))
        self.button("go","3.  Paste the key",70,402,380,self.paste,main=True,h=46)
        self.link("apps","Or give Zenglide's hands to the Claude app",464,self.apps)
        self.bottom(self.home,"A Pro plan has no money for keys in it. You would pay for the key apart.")

    def apps(self,wrong=None):
        """The other way round: the Claude or ChatGPT app thinks, and Zenglide is its hands."""
        self.page("Use it from Claude or ChatGPT","The app does the thinking on the plan you already pay for.\nZenglide does the work on your PC.","ai" if self.guide else None)
        y,on = 268,False
        for i,(app,name,place) in enumerate((("claude","Claude app","https://claude.com/download"),("codex","ChatGPT app","https://chatgpt.com/download"))):
            now = door.joined(app)
            on = on or bool(now)
            self.option(app,name,"Get the app first, then come back" if now is None else f"Connected. Close {name[:-4]} completely and open it once" if now else "Press to connect it",
                        y,(lambda p=place:browse(p)) if now is None else lambda a=app,n=now:self.join(a,not n),on=bool(now),box=True)
            y += 62
        self.wrong(wrong,398)
        if on and not wrong:
            self.text("Then ask in that app: “Use Zenglide to tidy my Downloads”",48,398,13.5,INK,center=True)
        if self.guide:
            self.button("next","Continue",110,436,300,self.voice if self.app.session.ready else self.asking,main=on,h=46)
        self.bottom(self.home if self.guide or not self.app.session.ready else self.finish_apps,
                    "Zenglide asks you before it lets an app in. What it sees then goes to the maker of that app.")

    def finish_apps(self):
        self.close()

    def join(self,app,on):
        try:
            door.join(app,on)
        except Refused as exc:
            self.apps(str(exc))
            return
        self.app.doors()
        self.apps()

    def again(self,name):
        if not self.app.session.restore(name):
            self.plan() if name=="chatgpt" else self.home("That one isn't signed in any more. Connect it again.")
            return
        self.app.session.remember()
        self.after_ai()

    def browser(self):
        try:
            self.trying = SignIn()
            browse(self.trying.address)
        except (OSError,RuntimeError):
            self.home("Your browser didn't open. Use your own key instead.")
            return
        self.page("Finish in your browser","Sign in or make an account there,\nthen press Authorize.","ai")
        self.button("again","Open the page again",150,290,220,lambda:browse(self.trying.address))
        self.bottom(self.back)
        self.later(self.trying.wait,lambda key,wrong:self.home(wrong) if wrong else key and self.check(brain.OpenRouter(),key))

    def back(self):
        if self.trying:
            self.trying.cancel()
            self.trying = None
        self.home()

    def field(self,y,secret=False,then=None,hint=None):
        p = self.px
        if hint:
            self.text(hint,72,y-23,12.5,SOFT,wide=376)
        self.picture(self.slab(380,46,13,FIELD,LINE),70,y)
        entry = tk.Entry(self.canvas,show="•" if secret else "",relief="flat",bd=0,bg=FIELD,fg=INK,insertbackground="#b9c4dc",exportselection=False,
                         font=(system.FACE,-p(15)),highlightthickness=0,selectbackground="#3a4152")
        if secret:
            for event in ("<<Copy>>","<<Cut>>"):
                entry.bind(event,lambda _:"break")
        self.canvas.create_window(p(88),p(y+11),window=entry,anchor="nw",width=p(344),height=p(24))
        entry.bind("<Return>",lambda _:then())
        return entry

    def paste(self,wrong=None,voice=False):
        """Any key. How it starts says whose it is, and that is shown while it goes in."""
        makers = [x for x in brain.MAKERS if x.speech or not voice]
        self.for_voice = voice
        self.page("Paste your key","A key from "+", ".join(x.name for x in makers[:-1])+" or "+makers[-1].name+" works.",None if voice else "ai")
        self.entry = self.field(286,True,self.enter)
        self.entry.focus_set()
        self.button("go","Connect",70,372,380,self.enter,main=True,h=46)
        self.link("get","Where do I get a key?",430,lambda:self.places(voice))
        self.wrong(wrong,462)
        self.bottom(self.voice if voice else self.home,None if wrong else "Windows keeps it for you. It is only ever sent to the company it belongs to.")
        self.told = None
        def look():
            """Name the owner as soon as it is clear."""
            if not self.alive or self.entry is None or serial!=self.serial:
                return
            text = "".join(self.entry.get().split())
            who = brain.whose(text)
            say = "" if len(text)<6 else f"That's a key from {brain.ALL[who[0]].name}." if len(who)==1 else "" if who else "I don't know this kind of key, so I'll ask whose it is."
            if say!=self.told:
                self.told = say
                self.canvas.delete("owner")
                if say:
                    font = self.font(13)
                    im = Image.new("RGBA",(self.px(424),self.px(24)))
                    ImageDraw.Draw(im).text((im.width/2,im.height/2),say,font=font,fill=MINT if len(who)==1 else SOFT,anchor="mm")
                    self.picture(im,48,340,tag="owner")
            self.root.after(120,look)
        serial = self.serial
        look()

    def places(self,voice=False):
        self.page("Get a key","Pick one. Its page opens in your browser.\nMake a key there, copy it and come back.",None if voice else "ai")
        makers = [x for x in brain.MAKERS if x.speech or not voice]
        for i,x in enumerate(makers):
            self.button("get"+x.id,x.name,70+194*(i%2),280+52*(i//2),186,lambda page=x.keys:browse(page),h=42)
        self.button("have","I have it now",70,280+52*((len(makers)+1)//2)+12,380,lambda:self.paste(voice=voice),main=True,h=46)
        self.bottom(lambda:self.paste(voice=voice))

    def enter(self):
        key = "".join(self.entry.get().split())
        if not key:
            self.entry.focus_set()
            return
        voice = self.for_voice
        try:
            brain.sound(key)
        except Refused as exc:
            self.paste(str(exc),voice)
            return
        who = [x for x in brain.whose(key) or [x.id for x in brain.MAKERS] if brain.ALL[x].speech or not voice]
        if len(who)==1:
            self.check(brain.make(who[0]),key,lambda wrong=None:self.paste(wrong,voice),voice)
        elif not who:
            self.paste(f"{brain.ALL[brain.whose(key)[0]].name} can't turn speech into words. Use a key from one of these.",True)
        else:
            # Trying it out on each would show one company's key to another.
            self.page("Whose key is it?","I can't tell from the key itself,\nand I won't show it to the wrong company.",None if voice else "ai")
            for i,name in enumerate(who):
                self.button("is"+name,brain.ALL[name].name,70+194*(i%2),280+52*(i//2),186,
                            lambda n=name:self.check(brain.make(n),key,lambda wrong=None:self.paste(wrong,voice),voice),h=42)
            self.bottom(lambda:self.paste(voice=voice))

    def server(self,wrong=None,was=("","","")):
        self.page("Use your own server","","ai")
        self.boxes = [self.field(y,secret,self.reach,hint) for y,secret,hint in (
            (238,False,"Address, like https://my-server.com/v1"),(312,True,"Key, if it needs one"),(386,False,"Model, if you want a certain one"))]
        for box,text in zip(self.boxes,was):
            box.insert(0,text)
        self.boxes[0].focus_set()
        self.button("go","Connect",70,446,380,self.reach,main=True,h=44)
        self.wrong(wrong,496)
        self.bottom(self.home)

    def reach(self):
        address,key,model = (x.get().strip() for x in self.boxes)
        again = lambda wrong=None:self.server(wrong,(address,"",model))
        try:
            service = brain.Own(model or None,None,address) if address else None
        except Refused as exc:
            again(str(exc))
            return
        if service:
            self.check(service,"".join(key.split()) or None,again)

    def check(self,service,key,back=None,voice=False):
        self.page("One moment",f"Checking that {service.name[0].lower()+service.name[1:] if service.id=='own' else service.name} works…",None if voice else "ai")
        def work():
            if service.id=="openrouter":
                return about(key)       # Its own page about keys costs nothing and says more.
            brain.check(service,key)
            return {}
        def then(info,wrong):
            if wrong:
                (back or self.home)(wrong)
            elif voice:
                try:
                    self.app.session.keep(key,service)
                except RuntimeError:
                    self.paste("Windows couldn't save that key. Try again.",True)
                    return
                self.voice()
            else:
                self.accept(key,info,service)
        self.later(work,then)

    def accept(self,key,info,service=None):
        self.app.session.use(key,service)
        self.app.rewire()
        try:
            self.app.session.remember()
        except (RuntimeError,OSError):
            self.app.overlay.answers.show("Windows couldn't save your key, so you'll need to connect again next time.")
        if info.get("is_free_tier"):
            # Signed in, but nothing has ever been paid in, so the first request would only bring an error.
            self.page("You're signed in","One thing left. Zenglide needs a little credit\nin your OpenRouter account to run on.","ai")
            self.button("add","Add credit",110,290,300,lambda:browse(f"https://{HOST}/credits"),main=True,h=46)
            self.link("go","I have credit, carry on",352,self.after_ai)
        elif isinstance(service,brain.ChatGPT):
            self.planned()
        else:
            self.after_ai()

    def after_ai(self):
        self.app.rewire()
        service = self.app.session.service
        if service.speech and service.mouth and service.looks:
            self.go_on()
        else:
            self.covers()

    def go_on(self):
        if self.guide:
            self.hearing()
        else:
            self.finish()

    def covers(self):
        """What this AI can't do is done some other way, and that is said right here, so nobody finds out later."""
        session,name = self.app.session,self.app.session.service.name
        name = name[0].upper()+name[1:]
        def who(got,own,here,none):
            """In plain words who does a thing, and whether it still has to be fetched."""
            if got:
                return (name if got[0] is session.service else "This PC, free" if got[0].id=="here" else f"{got[0].name}, with your other key"),False
            return (here,True) if own else (none,False)
        hears,one = who(session.ears(),not hearing.missing(),f"This PC, free. One download, {hearing.SIZE}","Needs a second key, or you type")
        speaks,two = who(self.app.mouth(),lips.possible(),f"This PC, free. One download, {lips.SIZE}","The voice in Windows")
        looks,_ = who(session.looker(),False,"","Your own browser")
        self.page("Almost everything works" if hears.startswith("Needs") else "Everything works",f"What {name[0].lower()+name[1:] if name.startswith('Your') else name} can't do, Zenglide does another way.","ai")
        for i,(what,by) in enumerate((("Thinks",name),("Hears you",hears),("Speaks",speaks),("Looks things up",looks))):
            self.text(what,84,262+i*32,14,SOFT)
            self.text(by,214,262+i*32,14,INK,wide=250)
        def fetch():
            if one:
                hearing.pick(self.app,"own")
            if two:
                lips.get(self.app)
            self.voice() if self.guide else self.finish()
        if one or two:
            self.button("go","Get hearing and a voice, free" if one and two else "Get hearing, free" if one else "Get a natural voice, free",110,406,300,fetch,main=True,h=46)
            self.link("next","Not now",466,self.go_on)
            self.text("You can carry on while it downloads.",48,496,12.5,FAINT,center=True)
        else:
            self.button("go","Continue",110,420,300,self.go_on,main=True,h=46)
        self.bottom(self.home)

    def finish(self):
        self.close()
        self.done()

    def inside(self):
        """The AI in use, what it cost, and how to change it."""
        service = self.app.session.service
        self.page("Using your ChatGPT plan" if service.id=="chatgpt" else f"{service.name} is connected" if service.id!="own" else "Your server is connected","")
        self.button("switch","Use another AI",110,322,300,self.home,main=True,h=44)
        ears = self.app.session.ears()
        if service.id=="openrouter":
            self.button("add","Add credit",110,376,300,lambda:browse(f"https://{HOST}/credits"))
        elif service.money:
            self.button("add","Manage usage" if service.id=="chatgpt" else "See what I spend",110,376,300,lambda:browse(service.money))
        self.button("out","Sign out",110,426,300,self.leave)
        self.text(f"Your voice is turned into words by {ears[0].name}." if ears else f"{service.name[0].upper()+service.name[1:]} can't listen by itself. Choose who does under Settings, Voice.",
                  48,486,12.5,FAINT,center=True)
        if service.id!="openrouter":
            self.text(f"Quick work: {service.quick_model}"+(f"\nTalking and hard steps: {service.careful_model}" if service.careful_model!=service.quick_model else ""),
                      48,218,13.5,SOFT,center=True)
            return
        def tell(info,wrong):
            if wrong:
                self.wrong(wrong,222)
                return
            today,month,left = (money(info.get(x)) for x in ("usage_daily","usage_monthly","limit_remaining"))
            self.text("  ·  ".join(x for x in (today and today+" today",month and month+" this month") if x),40,216,15.5,INK,center=True)
            parts = "  ·  ".join(f"{name} {'under $0.01' if cost<.01 else f'${cost:.2f}'}" for name,cost in spend.today()[:2])
            if left:
                self.text(f"{left} left of the limit on this sign-in",40,246,13.5,SOFT,center=True)
            if parts:
                self.text(parts,40,272,13,SOFT,center=True)
        self.later(self.app.session.about,tell)

    def leave(self):
        self.app.sign_out()
        self.home()

    # ---- the voice -------------------------------------------------------------------

    def hearing(self):
        """Free here or online. Asked when there is something to choose."""
        if hearing.missing():
            self.voice()
            return
        def draw():
            if not self.alive:
                return
            self.leaf = None
            self.page("How should it hear you?","","voice")
            hearing.rows(self,self.app,222,draw,lambda:self.paste(voice=True))
            chosen = notes.load()["ears"] or self.app.session.ears()
            self.button("next","Continue" if chosen else "I'll type for now",110,452,300,self.voice if chosen else self.asking,main=True,h=46)
            self.text("You can change this any time under Settings, Voice.",48,508,12.5,FAINT,center=True)
            self.bottom(self.home)
        draw()

    def voice(self):
        ears = self.app.session.ears() or notes.load()["ears"]=="own" and not hearing.missing()     # still on its way
        if not ears:
            self.page("Talk to it",f"{self.app.session.service.name[0].upper()+self.app.session.service.name[1:]} can't turn speech into words.\nAdd a second key for that, or type instead.","voice")
            self.button("ears","Add a key for voice",110,290,300,lambda:self.paste(voice=True),main=True,h=46)
            self.link("next","I'll type for now",352,self.asking)
            self.bottom(self.home)
            return
        self.page("Talk to it","Check that it can hear you. This test stays on your PC.","voice")
        self.button("try","Test my microphone",110,254,300,self.hear,h=46)
        spoken = dict(notes.LANGUAGES)[notes.load()["language"]]
        if lips.possible() and not self.app.session.mouth():
            def get():
                if not lips.ready():
                    lips.get(self.app)
                    self.voice()
            self.option("natural","Answer in a natural voice","Ready. Free, on this PC" if lips.ready() else "Getting it. You can carry on" if lips.fetch.busy else f"Free, on this PC. One download, {lips.SIZE}",
                        312,get,on=lips.ready() or lips.fetch.busy)
        self.option("language","I speak "+(spoken if notes.load()["language"] else "more than one language"),"Press to change",372,self.languages)
        self.button("next","Continue",110,452,300,self.asking,main=True,h=46)
        self.bottom(self.home if hearing.missing() else self.hearing)

    def hear(self):
        """Shows how loud it is. The sound goes nowhere."""
        self.quiet()
        self.canvas.delete("heard")
        try:
            self.mic = Stream()
            self.mic.start()
        except (OSError,RuntimeError):
            self.mic = None
            self.note_("No microphone. Plug one in, or allow it in Windows Settings, Privacy, Microphone.",WARN)
            return
        mic,serial,heard,loud,began = self.mic,self.serial,[0],[0.]*31,time.monotonic()
        self.note_("Say something",SOFT)
        def step():
            if not self.alive or self.mic is not mic or serial!=self.serial:
                return
            try:
                level = max([rms_dbfs(x) for x in mic.fresh()],default=None)
            except (OSError,RuntimeError):
                self.quiet()
                self.note_("The microphone went away. Try again.",WARN)
                return
            now = max(0.,min(1.,((level if level is not None else -60)+52)/32))
            loud.insert(0,max(now,loud[0]*.75))
            loud.pop()
            if now>.35:
                heard[0] += 1
                if heard[0]==6:
                    self.note_("I can hear you.",MINT)
            elif not heard[0] and time.monotonic()-began>9 and heard[0]<6:
                heard[0] = -999
                self.note_("I can't hear anything. Check that it isn't muted.",WARN)
            self.lights(loud)
            if time.monotonic()-began>25:
                self.quiet()            # Never left on by accident.
                self.canvas.delete("lights")
                return
            self.root.after(33,step)
        step()

    def note_(self,text,color):
        self.canvas.delete("heard")
        im = Image.new("RGBA",(self.px(460),self.px(24)))
        ImageDraw.Draw(im).text((im.width/2,im.height/2),text,font=self.font(13),fill=color,anchor="mm")
        self.picture(im,30,340,tag="heard")

    def lights(self,loud):
        """A row of lights from the middle outwards, as in the bar."""
        n,q = len(loud),2
        w,h = self.px(300)*q,self.px(24)*q
        im = Image.new("RGBA",(w,h))
        d = ImageDraw.Draw(im)
        for i in range(n):
            far = abs(i-n//2)*2
            tall = (3+(h/q-4)*loud[min(n-1,far)]*(1-(far/(n+4))**2))*q/2
            x,r = (i+.5)*w/n,1.6*self.scale*q
            d.rounded_rectangle((x-r,h/2-max(r,tall),x+r,h/2+max(r,tall)),r,fill=mark.blend(i/(n-1)))
        self.lit = ImageTk.PhotoImage(im.resize((w//q,h//q),Image.Resampling.LANCZOS),master=self.win)
        self.canvas.delete("lights")
        self.canvas.create_image(self.px(110),self.px(314),image=self.lit,anchor="nw",tags="lights")

    def languages(self):
        self.page("What do you speak?","","voice")
        now = notes.load()["language"]
        def pick(code):
            notes.save(language=code)
            self.voice()
        for i,(code,name) in enumerate(notes.LANGUAGES):
            self.button("say"+code,name,70+194*(i%2),222+44*(i//2),186,lambda c=code:pick(c),on=code==now,h=38)
        self.bottom(self.voice)

    # ---- when to ask, and the shortcut -------------------------------------------------

    def asking(self,chosen=None):
        chosen = chosen or ("matters" if self.fresh else notes.load()["ask"])
        self.page("When should it ask you first?","","ask")
        y = 226
        for name,title,text in ASKING:
            self.option("ask-"+name,title,text,y,lambda n=name:self.asking(n),on=name==chosen)
            y += 70
        def go():
            notes.save(ask=chosen)
            self.fresh = False
            self.keys() if self.app.session.ready else self.ready()
        self.button("next","Continue",110,452,300,go,main=True,h=46)
        self.bottom(self.voice if self.app.session.ready else self.apps)

    def keys(self,wrong=None):
        self.page("Talk from anywhere","Press this once, then speak. Press it again to stop.\nTry it now.","keys")
        self.caps(notes.load()["shortcut"])
        self.listening = bool(self.app.summon)
        self.wrong(wrong,366)
        self.button("change","Use other keys",150,392,220,lambda:self.record(True))
        self.button("next","Continue",110,452,300,self.ready,main=True,h=46)
        self.bottom(self.asking)

    def caps(self,text,color=INK,y=284):
        """The shortcut, drawn as keys."""
        self.canvas.delete("caps")
        names = summon.pretty(text).split("+") if text else ["…"]
        font = self.font(16,True)
        wides = [max(52,font.getlength(x)/self.scale+34) for x in names]
        x = (self.w-sum(wides)-12*(len(names)-1))/2
        for name,wide in zip(names,wides):
            im = self.slab(wide,56,13,"#0c0e13",LINE)
            im.alpha_composite(self.slab(wide-2,50,12,"#222733"),(self.px(1),self.px(1)))
            ImageDraw.Draw(im).text((im.width/2,self.px(26)),name,font=font,fill=color,anchor="mm")
            self.picture(im,x,y,tag="caps")
            x += wide+12

    def pressed(self):
        """The shortcut was pressed on this page. True when that was the point."""
        if not self.listening:
            return False
        self.caps(notes.load()["shortcut"],MINT)
        self.canvas.delete("heard")
        self.note_("That works.",MINT)
        return True

    def record(self,on):
        self.recording = on
        if self.app.summon and on:
            self.app.summon.rest()
        if on:
            self.listening = False
            self.caps("")
            self.canvas.delete("heard")
            self.note_("Hold Ctrl, Alt or Windows and press another key. Esc keeps the old one.",SOFT)
            self.win.focus_force()
        elif self.app.summon:
            self.app.summon.use(notes.load()["shortcut"])

    def typed(self,event):
        if not self.recording or event.keysym in ("Control_L","Control_R","Shift_L","Shift_R","Alt_L","Alt_R","Win_L","Win_R"):
            return None
        wrong = None if event.keysym=="Escape" else self.app.rekey(summon.spelled(event.keycode,summon.held(),event.keysym))
        if wrong:
            self.note_(wrong,WARN)
            return "break"
        self.recording = False
        if event.keysym=="Escape" and self.app.summon:
            self.app.summon.use(notes.load()["shortcut"])
        self.keys()
        return "break"

    # ---- ready -------------------------------------------------------------------------

    def ready(self):
        got = notes.load()
        ears = self.app.session.ears()
        self.page("You're ready","","ready")
        y = 222
        alone = self.app.session.ready
        name = self.app.session.service.name if self.app.session.service.id!="own" else "your server"
        for text in (f"{name[0].upper()+name[1:]} does the thinking" if alone else "Claude or ChatGPT does the thinking",
                     (f"It listens in {dict(notes.LANGUAGES)[got['language']]}" if got["language"] else "It listens in any language") if ears else "You type to it" if alone else "You ask in that app",
                     {"matters":"It asks before anything that matters","every":"It asks before every step","never":"It never asks. Esc stops it"}[got["ask"]],
                     summon.pretty(got["shortcut"])+" from anywhere" if alone else "It lets an app in only when you say so"):
            self.tick(118,y+3)
            y = self.text(text,146,y,14.5,INK,wide=320)+8
        login,menu = shortcut.startup().exists(),shortcut.place().exists()
        self.option("login","Open when Windows starts","So it's there when you need it",354,lambda:self.link_up("login",not login),on=login,box=True)
        self.option("menu","Show in the Start menu","So you can find it",416,lambda:self.link_up("menu",not menu),on=menu,box=True)
        self.button("done","Start using Zenglide",110,488,300,self.over,main=True,h=46)
        self.bottom(self.keys if alone else self.asking)

    def tick(self,x,y):
        im = Image.new("RGBA",(self.px(18)*4,)*2)
        n = im.width
        ImageDraw.Draw(im).line((n*.16,n*.54,n*.4,n*.76,n*.86,n*.24),fill=MINT,width=round(n*.12),joint="curve")
        self.picture(im.resize((n//4,n//4),Image.Resampling.LANCZOS),x,y)

    def link_up(self,what,on):
        try:
            if what=="login":
                shortcut.at_login(on)
            elif on:
                shortcut.add(*shortcut.here())
            else:
                shortcut.place().unlink(missing_ok=True)
        except (OSError,KeyError) as exc:
            note(exc)
            self.app.overlay.answers.show("Windows didn't allow that.")
        self.ready()

    def over(self):
        notes.save(seen="1")
        self.finish()


def setup(app,done,guide=False):
    old = getattr(app,"account",None)
    if old and old.alive:
        if old.guide or not guide:
            old.open()
            return old
        old.close()
    app.account = Account(app,done,guide)
    return app.account
