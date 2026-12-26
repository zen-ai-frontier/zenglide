"""Zenglide for Windows."""
import sys
import queue
import re
import time
import tkinter as tk
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from connection import Session
import door
from panel import Panel
from voice import Voice
from ears import off
from spoken import is_stop
from agent import MODEL,TITLES,Agent,Question
from history import History
from hands import Apps,Hands,front_window
import alarms
import crew
import aloud
import hands
import hearing
import jobs

import lips
import local
import manners
import notes
import past
import phone
import summon
import system
from wire import Race,Wire
import shortcut
import tray
import updates
import wake
import who
from overlay import Overlay
from faults import note

USER = hands.u
NAME = re.compile(r"(?:[zsx][ea](?:nd?|m)|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|slide|guide|lied)\b",re.I)


POOL = ThreadPoolExecutor(max_workers=2)


def middle(h):
    a,b,r,d = hands.bounds(h)
    return (a+r)//2,(b+d)//2


UPDATE = re.compile(r"(?:(?:hey|ok|okay|please|can you|could you|zen(?:glide)?)[ ,]+)*(?:update|upgrade) (?:zen ?glide|yourself|this app|the app)(?: (?:now|please|to the (?:newest|latest)(?: version)?))*\W*",re.I)
CUT = " … [the user cut you off here and never heard the rest]"


def heard_only(reply,rest):
    """An answer as far as the user heard it."""
    at = reply.find(rest[:60]) if rest else -1
    return reply[:at].rstrip()+CUT if at>=0 else reply


class Desktop:
    def __init__(self,root):
        self.root = root
        root.title("Zenglide")
        self.w,self.h = system.screen()
        self.overlay = Overlay(root,self.w,self.h)
        self.session = Session()
        self.last_window = None
        self.jobs = queue.SimpleQueue()
        self.apps = Apps(load=False)
        self.wire = None
        self.unseen = set()
        self.past = []
        self.chat = []
        self.wasted,self.hinted = 0,False
        self.area,self.checked = None,0.
        self.turn = None
        self.since = time.time()                # what came before this is remembered, what comes after is still known
        self.later,self.nodded = [],""          # answers that wait until the user has finished speaking, and the last quick word
        self.unsaid = None                      # (the rest of an answer that was cut off, when)
        self.spoke = 0                          # whose answer came last
        self.latest = None                      # the last site or app opened by name, in case it was the wrong one of the two
        self.history = History(root)
        aloud.mouth = self.mouth
        self.overlay.answers.writing = lambda:bool(getattr(self.turn,"streaming",False))
        self.voice = Voice(self)
        self.active = False
        self.status = tk.StringVar(value="Ready")
        self.projects = jobs.Projects(self.second_look,lambda p:self.post(lambda:self.heard_project(p)))
        self.phone = phone.Phone(self)
        self.away_from = None                   # the request that came from the phone, so its answer goes back there
        self.tidings = []                       # news about projects that waits until nobody is speaking
        self.panel = Panel(self)
        self.overlay.home = self.panel.home
        self.summon = None
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<Destroy>",self.shutdown,add="+")
        self.poll()

    def enable_ai(self):
        """A working key is all it takes. Requests still only start when the user makes one."""
        self.apps = Apps()
        self.warm()

    def connect(self,guide=None):
        """The page about the AI. The first time ever, the whole setup."""
        from connection import setup
        setup(self,self.connected,not self.session.ready and not notes.load()["seen"] if guide is None else guide)

    def guide(self):
        self.connect(True)

    way_in = None                           # where the Claude and ChatGPT apps come in, while the user lets them

    def doors(self,first=False):
        """Open or shut the way in, as the user has it."""
        wanted = notes.load()["door"] if first else any(door.joined(x) for x in ("claude","codex"))
        if not first:
            notes.save(door=wanted)
        if wanted and not self.way_in:
            self.way_in = door.Door(self)
            if first:
                POOL.submit(door.mend)
        elif not wanted and self.way_in:
            self.way_in.close()
            self.way_in = None

    def host(self,who):
        """The request of an app that was let in. None while Zenglide is busy with the user's own."""
        turn = self.turn
        if isinstance(turn,door.Guest) and turn.who==who and turn.thread.is_alive() and not turn.halt.is_set():
            return turn
        if isinstance(turn,door.Guest):
            self.finish("Finished")
        if self.active:
            return None
        if not self.apps.names:
            self.apps = Apps()
        window = self.last_window if self.last_window and USER.IsWindow(self.last_window) else None
        guest = self.turn = door.Guest(self,who,window)
        self.active = True
        self.panel.tuck(False)
        self.overlay.reset_pointer()
        self.overlay.ink.clear()
        self.overlay.answers.clear()
        guest.start()
        return guest

    def rewire(self):
        """Another AI or another key from now on."""
        if self.active:
            self.finish("Stopped")
        if self.wire:
            self.wire.cancel()
        self.wire = None
        self.voice.close()
        self.panel.settle()

    def race(self):
        service = self.session.service
        copies = service.copies if isinstance(service.copies,int) else 2
        return Race(lambda headers:self.session._authorize(headers),copies,2 if copies>1 else 1,
                    lambda authorize:Wire(authorize,service=service))

    def rekey(self,text):
        """Take a new shortcut for talking. Returns what is wrong with it, or None."""
        if not text:
            return "Hold Ctrl, Alt or Windows, and press a letter, number, Space or F key."
        if text in summon.BUSY:
            return summon.pretty(text)+" is used by nearly every app. Pick another."
        if self.summon and not self.summon.use(text):
            return "Another app uses "+summon.pretty(text)+". Pick another."
        notes.save(shortcut=text)
        return None

    news = ""                               # a newer version that people can get

    def look_for_news(self):
        """Once a day, and only while the user leaves it on."""
        if notes.load()["updates"]:
            def ask():
                found = updates.newer()
                self.post(lambda:self.heard_news(found))
            POOL.submit(ask)
        self.root.after(updates.DAY*1000,self.look_for_news)

    def heard_news(self,found):
        if found and found!=self.news and not self.active:
            self.overlay.answers.show(f"Zenglide {found} is out. Say “update Zenglide”, or open the menu, Settings, More.")
        self.news = found or self.news

    def update(self):
        """The user wants the newest version. It is fetched and tried out first, and then takes the place of this one."""
        show = lambda text:self.post(lambda:self.overlay.answers.show(text))
        if not updates.home():
            hands.browse(updates.PAGE)          # This copy runs from its code, or from a place that can't be written to.
            self.overlay.answers.show("This copy can't replace itself, so I opened the download page.")
            return
        if updates.busy:
            self.overlay.answers.show(f"Getting it now, {round(100*updates.share)}% so far.")
            return
        self.overlay.answers.show("Getting the newest Zenglide. I'll close and come back by myself in a minute.")
        def work():
            place = updates.install(show)
            if place:
                self.post(lambda:self.change_to(place))
        threading.Thread(target=work,daemon=True).start()

    def change_to(self,place):
        if self.gone():
            return
        if self.active or self.voice.talking is True or aloud.speaking.is_set():
            self.root.after(2000,lambda:self.change_to(place))         # Never in the middle of something.
            return
        try:
            updates.leave_to(place)
        except OSError as exc:
            note(exc)
            self.overlay.answers.show("The new version couldn't take over, so I kept this one.")
            return
        self.close()

    def after_update(self):
        how = updates.told()
        if how=="done":
            self.overlay.answers.show(f"Updated. This is Zenglide {updates.VERSION}.")
        elif how:
            self.overlay.answers.show("The update didn't work out, so this is still the version you had.")

    def ask(self,question):
        """The agent wants a yes before it goes on. Runs on the UI thread."""
        if self.turn is question.agent:
            self.panel.tuck(False)
            self.panel.question(question)
            if self.panel.ask_lines[-1:]==["…"] and not question.whole:
                self.overlay.answers.show(question.detail,"All of it",pinned=True)       # The bar has room for nine lines.
            if self.away_from is question.agent:
                question.LIMIT = 900            # A phone in a pocket is slower than a hand on the mouse.
                self.phone.question(question)
            if self.speaks(question.agent):
                aloud.say(question.title)

    def connected(self):
        if self.session.ready:
            self.enable_ai()
            self.panel.welcome()
        else:
            self.overlay.answers.show("Close Claude or ChatGPT completely, open it again and ask there: “Use Zenglide to open my Downloads”.","You're ready",pinned=True)

    def sign_out(self):
        """Forget the key in use, here and in Windows. Keys of other services stay."""
        import vault
        service = self.session.service
        if self.active:
            self.finish("Stopped")
        self.voice.close()
        self.panel.settle()
        self.session.forget()
        if service.id=="chatgpt":
            import plan
            def leave():
                if not plan.Plan().leave():
                    self.post(lambda:self.overlay.answers.show("Signed out here, but I couldn't tell OpenAI. To be sure, disconnect Zenglide in ChatGPT, under Settings."))
            POOL.submit(leave)
        else:
            vault.delete(*([] if service.id=="openrouter" else [vault.label(service.id)]))
        got = notes.load()
        if got["ai"] or service.id in got["known"]:
            notes.save(ai="",known={k:v for k,v in got["known"].items() if k!=service.id})
        self.wire = None

    def shutdown(self,event):
        if event.widget is not self.root:
            return
        self.projects.close()
        self.phone.close()
        self.session.forget()
        if self.waiting:
            self.waiting.stop()
        if self.learning:
            self.learning.stop()
        who.helper.sleep()
        lips.helper.sleep()
        if self.way_in:
            self.way_in.close()
        if self.summon:
            self.summon.close()
        if self.turn:
            self.turn.cancel()
        self.voice.close()
        for timer in self.root.tk.splitlist(self.root.tk.call("after","info")):
            self.root.after_cancel(timer)

    def poll(self):
        try:
            self.watch()
        finally:
            # Whatever went wrong, Esc and Stop must keep working.
            if not self.gone():
                self.root.after(8 if self.active else 15,self.poll)

    def watch(self):
        agent = self.turn if isinstance(self.turn,Agent) else None
        if self.active and system.escape() and not (
                agent and time.monotonic()-agent.hands.esc<.4):
            self.finish("Stopped with Esc")
        elif not self.active and aloud.speaking.is_set() and system.escape():
            self.overlay.answers.clear()
            aloud.hush()
        self.drain()
        self.catch_up()
        if agent and self.active and not agent.nodded:
            self.nod(agent)
        if agent and self.active and agent.answering:
            words = " ".join(agent.words.split())
            self.overlay.answers.work(words[:1].upper()+words[1:],agent.trail or [agent.stage])
        if time.monotonic()-self.checked>1:
            self.checked = time.monotonic()
            self.fit()
            self.attend()
        if not self.active:
            self.last_window = front_window() or self.last_window

    def fit(self):
        """A screen was plugged in, taken away or resized. Everything moves to where it can be seen."""
        area = *(system.desk() or (0,0,0,0)),*system.screen()
        if self.area and area!=self.area and area[2]>area[0]:
            self.w,self.h = area[4:]
            self.panel.place(*area[:3])
            self.overlay.resize(area[:4],*area[4:])
        self.area = area

    # ---- the agent --------------------------------------------------------------

    def post(self,fn):
        """Run something on the UI thread. Safe from any thread."""
        self.jobs.put(fn)

    def drain(self):
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                return
            try:
                job()
            except Exception as exc:
                note(exc)
                # One bad drawing must never take Stop and Esc down with it.
                if self.gone():
                    return
                self.root.report_callback_exception(*sys.exc_info())

    def gone(self):
        try:
            return not self.root.winfo_exists()
        except tk.TclError:
            return True

    def warm(self):
        """Open the connection ahead of the request."""
        if self.wire is None or self.wire.stop.is_set():
            self.wire = self.race()
        self.wire.warm()

    def overheard(self,text):
        """Talk in the room that keeps turning out not to be for Zenglide. After three of those within a minute it waits for its name."""
        if self.wasted and time.monotonic()-self.idle>60:
            self.wasted = 0                     # That was a while ago. Whoever speaks now deserves an answer.
        if self.wasted<3:
            return False
        if NAME.search(text):
            self.wasted = 0
            return False
        if not self.hinted:
            self.hinted = True
            self.overlay.answers.show("I hear other voices, so start with “Zenglide” when you want me.")
        return True

    def tell(self,text,listening=False,spoken=False):
        """A typed request or a spoken phrase. It starts a request or joins the running one."""
        if self.voice.recorder and off(text):
            self.voice.stop()
            return
        if isinstance(self.turn,door.Guest) and self.turn.resting and self.session.ready:
            self.finish("Finished")             # Claude or ChatGPT is between two steps. The user's own words come first.
        if isinstance(self.turn,Agent):
            self.turn.hear(text)
            return
        if is_stop(text):
            aloud.hush()                        # Nothing is running, so this is only about its talking. No answer to that.
            return
        if spoken and manners.YES.fullmatch(text) and not (self.chat and "?" in self.chat[-1][1][-200:] and time.monotonic()-self.idle<180):
            return                              # A yes to a question nobody asked. Acting on it would press whatever is on the screen.
        if self.unsaid and time.monotonic()-self.unsaid[1]<300 and manners.GO_ON.fullmatch(text):
            self.go_on()
            return
        if self.chat and manners.AGAIN.fullmatch(text):
            self.unsaid = None
            words = self.chat[-1][1].replace(CUT,"")
            self.overlay.answers.show(words)
            if notes.load()["aloud"]!="never":
                aloud.say(aloud.gist(words))
            return
        if UPDATE.fullmatch(text.strip()):
            self.update()
            return
        way = wake.asked(text)
        if way is not None:
            now = notes.load()["wake"]
            self.wake_by("both" if way and now and now!=way else way)
            return
        quick = summon.instant(text)
        if quick and self.instant(*quick,spoken=spoken):
            return
        if spoken and self.overheard(text):
            return
        if not spoken:
            self.wasted = 0
        if self.wire is None or self.wire.stop.is_set():
            self.wire = self.race()
        window = self.last_window if self.last_window and USER.IsWindow(self.last_window) else None
        unheard = self.missed()
        aloud.hush()
        self.unsaid = None
        self.panel.close_menu()
        quick,careful = self.session.service.quick_model,self.session.service.careful_model
        agent = self.turn = Agent(self,quick if isinstance(quick,str) else MODEL,self.wire,window)
        if isinstance(careful,str):
            agent.better = careful
        if self.past:
            agent.before = "Earlier in this chat:\n"+"\n".join(self.past[-3:])+"\n\n"
        if unheard:
            agent.before += f"The user was still speaking, so they have not heard this yet: {unheard}\nWork it into your reply in a few words.\n\n"
        agent.memory = past.brief(text,self.since)
        agent.chat = list(self.chat)
        agent.hearing,agent.spoken = listening,spoken
        agent.aloud = self.speaks(agent)
        if spoken and agent.aloud:
            POOL.submit(aloud.prepare,manners.stock(notes.load()["language"]))
        self.active = True
        self.overlay.reset_pointer()
        self.overlay.ink.clear()
        self.overlay.answers.clear()
        self.overlay.answers.unwanted = ""
        agent.hear(text)
        agent.start()

    def instant(self,what,arg,spoken=False):
        """Everyday commands, done at once with no AI and nothing sent anywhere. False when it needs thinking after all."""
        def say(text,heading="Zenglide"):
            self.overlay.answers.show(text,heading)
            how = notes.load()["aloud"]
            if how=="always" or how=="talk" and spoken:
                aloud.say(text)
        if what in ("browser","scroll","window"):
            h = self.last_window
            if not h or not USER.IsWindow(h) or notes.load()["ask"]=="every" or what=="browser" and h not in dict(hands.browsers()):
                return False
            def act():
                try:
                    mine = Hands(clear_way=lambda x,y:self.post(lambda:self.panel.avoid(x,y)))
                    if what=="window":
                        USER.ShowWindow(h,6 if arg=="small" else 3)
                    elif mine.front(h) and what=="browser":
                        for _ in range(arg[1]):
                            mine.keys(arg[0])
                    elif what=="scroll" and abs(arg)>=100:
                        mine.keys("ctrl+end" if arg>0 else "ctrl+home") if h in dict(hands.browsers()) else mine.wheel(*middle(h),arg)
                    elif what=="scroll":
                        mine.wheel(*middle(h),arg)
                except (RuntimeError,OSError) as exc:
                    self.post(lambda text=str(exc):say(text))
            POOL.submit(act)
            return True
        if what=="timer":
            minutes,span,about = arg
            self.remind(minutes,about[:1].upper()+about[1:] if about else f"Your {span} are up." if not span.startswith("1 ") else f"Your {span} is up.")
            say(f"All right, I'll remind you in {span}." if about else f"Timer set for {span}.")
            return True
        if what=="sum":
            say(arg)
            return True
        if what=="keys":
            def press():
                try:
                    hands = Hands()
                    for _ in range(arg[1]):
                        hands.keys(arg[0])
                except RuntimeError as exc:
                    self.post(lambda text=str(exc):say(text))
            POOL.submit(press)
        elif what=="lock":
            system.lock()
        elif what=="hide":
            self.panel.tuck(True)
        elif what=="come":
            x,y = system.cursor()
            self.panel.tuck(False)
            self.overlay.glide(x+26,y+10)
            self.overlay.return_home(6000)
        elif what=="dock":
            self.overlay.return_home(0)
        elif what=="time":
            say("It's "+time.strftime("%I:%M %p").lstrip("0"))
        elif what=="date":
            say("It's "+time.strftime("%A, ")+str(time.localtime().tm_mday)+time.strftime(" %B %Y"))
        else:
            return False
        return True

    tray = None

    def called(self,what):
        """A shortcut, or Zenglide opened a second time."""
        if what=="toggle" and not self.panel.tucked:
            self.panel.tuck(True)
            return
        if what.startswith("taken"):
            text = f"Another app uses {what[6:]}, so that shortcut won't work here."
            self.overlay.answers.show(text if what[6:]==summon.TOGGLE else text+" You can pick another in the menu, under Settings, Shortcut.")
            return
        if what=="quit":
            self.close()
            return
        card = getattr(self,"account",None)
        if what=="talk" and card and card.alive and card.pressed():
            return
        self.panel.tuck(False)
        if what=="menu":
            if not self.panel.menu_open:
                self.panel.menu()
            return
        if what=="talk":
            self.panel.voice()
        elif not self.active:
            self.panel.grab()

    def clip(self,text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def remind(self,minutes,text):
        alarms.add(time.time()+minutes*60,text)
        if minutes<=1:
            self.root.after(round(minutes*60000)+30,self.ring)      # To the second. The others are looked at every so often.

    def ring(self):
        """Show the reminders whose time has come, also those that came while Zenglide was closed or the PC slept."""
        try:
            words = alarms.due()
        except OSError:
            return                      # The file is busy. It is tried again soon.
        if words:
            self.panel.tuck(False)
            self.panel.bloom.v += 9
            self.overlay.answers.show("\n".join(words)[:1200],"Reminder" if len(words)==1 else "Reminders",pinned=True)
            self.root.bell()
            for text in words:
                self.phone.send("Reminder: "+text)

    def second_look(self,rules,words):
        """What the cleverer model says to something, away from any request. For checking the work of others."""
        if not self.session.ready:
            raise RuntimeError("No AI is connected")
        wire = Wire(lambda headers:self.session._authorize(headers),service=self.session.service)
        try:
            return wire.lines({"model":self.session.service.careful_model,"max_tokens":3000,"reasoning":{"effort":"low"},"provider":{"data_collection":"deny"},
                               "messages":[{"role":"system","content":rules},{"role":"user","content":words}]},lambda line:None)
        finally:
            wire.drop()

    def heard_project(self,p):
        """A project is ready, stuck, or needs the user. Told at once, but never in the middle of something else."""
        if self.gone():
            return
        self.tidings = [x for x in self.tidings if x is not p]+[p]
        self.tell_tidings()

    def tell_tidings(self):
        if not self.tidings or self.active or self.interrupting() or aloud.speaking.is_set():
            return
        rows,self.tidings = self.tidings,[]
        words = "\n\n".join(self.projects.told(p) for p in rows)
        for p in rows:
            self.phone.news(p,self.projects.told(p))
        self.panel.tuck(False)
        self.panel.bloom.v += 9
        self.overlay.answers.show(words[:1500],"Projects",pinned=True)
        self.chat = [*self.chat[-11:],(manners.NEWS,words[:1200])]
        if notes.load()["aloud"]!="never" and not system.locked():
            aloud.say(aloud.gist(words))
        else:
            self.root.bell()

    def from_phone(self,text):
        """A message from the user's own phone. It is a request like any other, and the answer goes back."""
        self.overlay.answers.latest = ""
        busy = isinstance(self.turn,Agent)
        self.tell(text)
        if isinstance(self.turn,Agent):
            self.away_from = self.turn
            if busy:
                self.phone.send("I'm in the middle of something, so I've added that to it.")
            return
        self.phone.send(self.overlay.answers.latest or "Done.")      # A timer or a sum needs no thinking, so it is done already.

    def do_away(self,asked,lines):
        """What can be done while the computer is locked."""
        said,did,unsure = [],[],[]
        own = " ".join([*(a for a,_ in self.chat[-6:] if a!=manners.NEWS),asked])
        for step in Agent.parse(lines):
            kind,title,text = step["do"],str(step.get("title") or ""),str(step.get("text") or "").strip()
            try:
                if kind=="say":
                    said.append(text)
                elif kind=="note":
                    crew.keep(title,text)
                    did.append("Wrote a note")
                elif kind=="remind":
                    alarms.add(alarms.when(step),text[:300] or "Reminder")
                    did.append("Set a reminder")
                elif kind=="project":
                    if step.get("stop"):
                        there = self.projects.find(title)
                        if there:
                            self.projects.stop(there)
                    elif notes.load()["ask"]!="never" and notes.strange(text,own,0) or not past.words(own)&past.words(title+" "+text):
                        unsure.append((title,text))     # Not all theirs, so they see it first. With nothing of theirs in it, whatever they chose.
                        continue
                    else:
                        self.work_on(title,text)
                    did.append("Worked on projects")
            except (ValueError,OSError,RuntimeError) as exc:
                said.append(str(exc) if type(exc) is ValueError else "Something in that didn't work.")
        if unsure:
            said = ["I only need your yes first."] if not did else [*said,"The rest needs your yes first."]
        words = " ".join(x for x in said if x) or ("Done." if did else "I didn't get that. Could you put it another way?")
        self.phone.send(words)
        self.chat = [*self.chat[-11:],(asked[:1500],words[:1200])]
        POOL.submit(past.keep,asked,words,did)
        for title,text in unsure:
            self.wonder(title,text)         # One question each, with all of it.

    def work_on(self,title,text):
        there = self.projects.find(title) if title else None
        if there and (jobs.plainly(there["title"])==jobs.plainly(title) or there["state"]=="asking"):
            self.projects.add(there,text)
        else:
            self.projects.begin(title,text)

    def wonder(self,title,text):
        """Asks on the phone before something is worked on that they did not say in these words."""
        q = Question(SimpleNamespace(halt=threading.Event()),TITLES["build"],f"Work by itself on “{title}”: {text}",False)
        self.phone.question(q)
        def look(left=600):
            if self.gone():
                return
            if q.reply is None and left:
                self.root.after(1000,look,left-1)
                return
            if not q.reply:
                q.reply = False
                return
            try:
                self.work_on(title,text)
                self.phone.send("It's being worked on.")
            except (ValueError,OSError,RuntimeError) as exc:
                self.phone.send(str(exc) if type(exc) is ValueError else "That didn't work.")
        look()

    def written(self,sound):
        """The words of a voice message, which comes as an Ogg file."""
        found = self.session.hosts()
        if not found:
            return ""
        service,authorize = found
        wire = Wire(authorize,service=service)
        try:
            return wire.transcribe(sound,service.hears,notes.load()["language"],"",made="ogg")
        finally:
            wire.drop()

    def ticking(self):
        self.ring()
        self.projects.turn()
        self.projects.awake()
        self.tell_tidings()
        self.root.after(5000,self.ticking)

    def mouth(self):
        """Who says answers out loud: (service, key holder, voice), or None for Windows."""
        voice = notes.load()["voice"]
        if voice=="windows":
            return None
        if voice in lips.VOICES and lips.ready():
            return lips.me(voice)
        found = self.session.mouth()
        return (*found,"daniel" if voice in lips.VOICES else voice) if found else lips.me() if lips.ready() else None

    def speaks(self,agent):
        how = notes.load()["aloud"]
        return how=="always" or how=="talk" and bool(getattr(agent,"spoken",False))

    def nod(self,agent):
        """A word at once, the way a person would, so nobody wonders whether they were heard. The thinking goes on meanwhile."""
        if not agent.spoken or not agent.aloud or agent.said or agent.count or agent.question or aloud.speaking.is_set():
            agent.nodded = True
            return
        if time.monotonic()-self.voice.last<manners.patience(agent.words) or not manners.finished(agent.words):
            return                              # They may only be taking a breath.
        agent.nodded = True
        language = notes.load()["language"]
        if language or re.search(r"\b(?:the|my|is|what|open|you|to|it|please|can|me)\b",agent.words,re.I):
            word = manners.nod(agent.words,language or "en",self.nodded)
            if aloud.lead(word):
                self.nodded = word

    def polite(self,text,over=True,begins=0,key=None):
        """Say it, but never over the user. What is ready while they are still speaking waits, and is then said in one go."""
        if self.later or self.interrupting():
            if not self.later:
                self.since_later = time.monotonic()
            kept = self.later or []
            if kept and kept[-1][3]==key and key is not None:
                kept.pop()                      # The same statement, now longer.
            self.later = [*(x for x in kept if key is not None and x[3] is not None and x[3][0]==key[0]),(text,over,begins,key)]
        else:
            aloud.grow(text,over,begins,key)

    def interrupting(self):
        return bool(self.voice.recorder) and (self.voice.talking is True or time.monotonic()-self.voice.last<.35)

    def catch_up(self):
        """They have finished speaking, so now it is Zenglide's turn."""
        # A television that never stops must not keep it silent for good.
        if self.later and (not self.interrupting() or time.monotonic()-self.since_later>9):
            kept,self.later = self.later,[]
            text,over,begins,key = kept[-1]
            for old,_,start,_ in kept[:-1]:
                if not aloud.PASSING.match(old[start:]) and text.startswith(old):
                    begins = min(begins,start)  # "Opening your mail now" is old news by then. A result is not.
            aloud.grow(text,over,begins,key)

    def missed(self):
        """What was ready to be said when the user went on with something new."""
        kept,self.later = self.later,[]
        return " ".join(x[0][x[2]:].strip() for x in kept if x[3] is not None)[-400:]

    idle,met,learning = 0.,False,None

    def stranger(self):
        """Somebody else spoke. Say so once, so a wrong guess about the user is not a riddle."""
        if not self.met:
            self.met = True
            self.overlay.answers.show("I heard another voice and left it alone, because I only listen to you. If that was you: Settings, Voice, Who it listens to.")

    def know_me(self,again=False):
        """Only the user's own voice counts from now on. It learns that voice first."""
        show = lambda text:self.post(lambda:self.overlay.answers.show(text))
        if self.learning or who.fetch.busy:
            return
        if not local.engine():
            show("This copy of Zenglide came without the part that can do that. The download from GitHub has it.")
            return
        if who.ready() and who.known() and not again:
            notes.save(mine=True)
            who.helper.warm()
            show("Done. I only stop for your voice, and only listen to you.")
            return
        def learned(good):
            def after():
                self.learning = None
                if good:
                    notes.save(mine=True)
                    self.overlay.answers.show("Got it. From now on I only stop for your voice, and only listen to you.")
            self.post(after)
        def begin():
            if not who.ready():
                show(who.fetch.error or "The download stopped. Pick it again and it carries on.")
                return
            if self.voice.recorder:
                self.voice.stop()
            if self.waiting:
                self.waiting.stop()
                self.waiting = None
            aloud.hush()
            self.learning = who.Learn(show,learned)
        if who.ready():
            begin()
        else:
            show("One moment, I'm getting the part that knows voices (29 MB). It stays on this PC.")
            who.fetch.start(lambda:self.post(begin))

    waiting = None                              # what waits to be called, while the user wants that
    trying = 0.                                 # it was just switched on, and the user is trying it out

    def wake_by(self,way):
        """Switch waking on or off, and try it out at once, so nobody has to guess whether it works."""
        show = self.overlay.answers.show
        if way in ("name","both") and not local.ready():
            why = hearing.missing()
            if way=="name":
                show(why or "To hear its name, Zenglide first needs the free listening part on this PC. Clapping works without it.")
                if not why:
                    hearing.show(self)
                return
            way = "clap"
        notes.save(wake=way)
        if self.waiting:
            self.waiting.stop()
            self.waiting = None
        self.trying = 0.
        if not way:
            show("Off. Click the circle or press the shortcut to open me.")
            return
        if self.voice.recorder:
            self.voice.stop()                   # It can only wait to be called while it is not listening already.
        def ready():
            self.trying = time.monotonic()
            show({"name":"It's on. Try it now: say “Hey Zen”.","clap":"It's on. Try it now: clap twice, not too fast.","both":"It's on. Try it now: say “Hey Zen”, or clap twice."}[way])
        if way=="clap":
            return ready()
        def warm():
            try:
                local.ears.hear(bytes(32000))
            except (RuntimeError,OSError) as exc:
                return self.post(lambda text=str(exc):show(text))
            self.post(lambda:ready() if notes.load()["wake"]==way else None)
        show("One moment, I'm getting my ears ready…")
        POOL.submit(warm)

    def tried(self):
        """Nothing came of it. Say what was heard, so the user knows what to change."""
        self.trying = 0.
        w = self.waiting
        if not w or w.trouble:
            text = "I can't get to a microphone. Check that one is plugged in, and that Windows Settings, Privacy, Microphone lets desktop apps use it."
        elif w.top<250:
            text = "I'm getting almost no sound. In Windows Settings, Sound, check that the right microphone is chosen and turn its volume up."
        elif w.heard:
            text = f"I heard “{' '.join(w.heard.split()[:8])}”. Say “Hey Zen” first, with a tiny pause before it."
        else:
            text = "I hear the room, but nothing that called me yet. It stays on: come a little closer, or clap harder, with half a second between the two."
        self.overlay.answers.show(text)

    def attend(self):
        """Once a second: wait for a call when that is switched on, and let the microphone rest again after one."""
        voice = self.voice
        if voice.recorder and voice.guest and not self.active and not voice.talking and not aloud.speaking.is_set() and (
                time.monotonic()-max(voice.last,voice.opened,self.panel.settled)>12):
            voice.stop()
        way = notes.load()["wake"] if self.session.ready and not voice.recorder and not self.learning else ""
        if way in ("name","both") and not local.ready():
            way = "clap" if way=="both" else ""
        if self.waiting and (self.waiting.way!=way or not self.waiting.thread.is_alive()):
            self.waiting.stop()
            self.waiting = None
        if way and not self.waiting:
            self.waiting = wake.Wake(self,way)
        if self.trying and time.monotonic()-self.trying>15:
            self.tried()

    def woken(self,rest,mic,pieces):
        """Somebody called. Open up and listen, with anything they said right behind the name."""
        self.waiting = None
        if self.trying:
            self.trying = 0.
            self.overlay.answers.show("That works. I'm listening.")
        if self.voice.recorder or not self.session.ready or not self.session.ears():
            mic.close()
            return
        self.panel.tuck(False)
        self.panel.bloom.v += 9
        self.voice.start(mic,pieces)
        if rest:
            self.tell(rest,spoken=True)
        else:
            POOL.submit(wake.chime)

    def cut_off(self,got):
        """The user spoke up in the middle of an answer. Remember how far it had got: they never heard the rest."""
        if not got or not got[0] or not got[2]:
            return
        (who,_),_,rest = got
        self.unsaid = rest,time.monotonic()
        if isinstance(self.turn,Agent) and id(self.turn)==who:
            self.turn.cut = rest
        elif self.chat and self.spoke==who:
            self.chat[-1] = self.chat[-1][0],heard_only(self.chat[-1][1],rest)

    def go_on(self):
        """'Go on': the rest of what it was saying, from the start of that sentence's rest."""
        rest,self.unsaid = self.unsaid[0],None
        self.overlay.answers.show(rest)
        aloud.say(rest)
        if self.chat and self.chat[-1][1].endswith(CUT):
            self.chat[-1] = self.chat[-1][0],self.chat[-1][1][:-len(CUT)]+" "+rest

    def reply(self,agent,text,over=True,begins=0,key=None):
        """Show an answer in its box, and say it when the user is talking. It may still be growing."""
        if self.turn is not agent or not text or self.overlay.answers.waved(text):
            return
        loud = self.speaks(agent)
        if loud:
            self.polite(text[:begins]+aloud.gist(text[begins:]),over,begins,key)
        words = " ".join(agent.words.split())
        self.overlay.answers.reply(text,words[:1].upper()+words[1:],loud)

    def conclude(self,agent,error):
        """The agent finished by itself."""
        if self.turn is not agent:
            return
        self.turn = None
        if self.away_from is agent:
            self.away_from = None
            self.phone.send(" ".join(agent.said) or error or "Done.")
        did = [s[:140] for s in agent.steps if not s.startswith(("FAILED","Looked","The user","Those same","Not typed","Unknown","The connection"))]
        self.idle = time.monotonic()
        self.wasted = self.wasted+1 if agent.spoken and not who.on() and not did and not agent.said and not error else 0
        reply = " ".join(agent.said) or error or "Done"
        self.history.write(f"You · {agent.words}\n"+"".join(f"      {s}\n" for s in did[-20:])+f"Zenglide · {reply}")
        self.past.append(f"User: {agent.words[:300]}\nYou did: {'; '.join(agent.steps[-8:])[:500]}\nYou said: {reply[:300]}")
        if error and agent.words.strip():
            # What went wrong is worth knowing too, when they say "try again" or ask what happened.
            wrong = [s[:160] for s in agent.steps if s.startswith("FAILED")][-3:]
            POOL.submit(past.keep,agent.words,"It did not work: "+error,[*did[-6:],*wrong])
            self.chat = [*self.chat[-11:],(agent.words[:1500],"That did not work: "+error[:400])]
        if not error and (did or agent.said):
            POOL.submit(past.keep,agent.words,heard_only(" ".join(agent.said),agent.cut).replace(CUT,"") or "Done",did)
        if agent.said and not error:
            self.chat = [*self.chat[-11:],(agent.words[:1500],heard_only(reply[:1200],agent.cut))]
            self.spoke = id(agent)
        loud = bool(error) and self.speaks(agent)
        if error:
            self.overlay.answers.reply(error,agent.words,loud)
        late = "" if error else agent.unread.strip()
        self.finish(error or "Finished",hold=7000 if agent.pointed else 900,keep=True)
        if agent.spoken and agent.aloud and did and not agent.said and not error and not late and not self.interrupting():
            aloud.say("Done.")                  # Asked out loud, so it is told out loud, as on a phone.
        if loud:
            aloud.say(error)                    # Ending the request silences what was being said, so this comes after.
        if late:
            self.tell(late,self.voice.talking,spoken=agent.spoken)          # Said just as the last request ended.

    def hide_from_capture(self,on):
        """Keep the bar, pointer and cards out of the pictures the model sees, during a request only."""
        if on and not isinstance(self.turn,Agent):
            return
        self.unseen = system.unseen(on,self.unseen)

    def finish(self,msg,hold=None,keep=False):
        """End what is running. The microphone is the user's own switch, so it stays as it is.

        Phrases still being written down are dropped, unless keep says they were meant for what comes next."""
        turn,self.turn = self.turn,None
        self.overlay.answers.rest()
        self.panel.answered()
        if not msg.startswith("Finished"):
            self.later = []
            aloud.hush()
        if isinstance(turn,Agent):
            turn.cancel()
            if isinstance(turn,door.Guest) and self.way_in and not msg.startswith("Finished"):
                self.way_in.stop()
            if self.session.ready:
                self.warm()             # Stopping closed the connection. Have the next one waiting.
            self.history.write(f"You · {turn.words}\nZenglide · {msg}")
            self.past.append(f"User: {turn.words[:300]}\nYou did: {'; '.join(turn.steps[-8:])[:500]}\nThen it was stopped.")
        self.hide_from_capture(False)
        if not keep:
            self.voice.forget()
        self.active = False
        self.panel.settle()
        self.panel.done = msg.startswith("Finished")
        self.overlay.halo.hide()
        self.status.set(msg)
        if not msg.startswith("Finished"):
            self.overlay.answers.show(msg)
        # Leave a "right there" pointer up long enough to be seen.
        self.overlay.return_home(hold or 1900)

    def close(self):
        if self.active:
            self.finish("Stopped")
        if self.tray:
            self.tray.close()
        self.root.destroy()


def main():
    event = None
    if len(sys.argv)<2:
        event = summon.claim()
        if event is None:
            return                      # Already open. That copy has just been called up.
    system.aware()
    root = system.window()
    from PIL import ImageTk
    from mark import icon
    root.window_icon = ImageTk.PhotoImage(icon(64),master=root)
    root.iconphoto(True,root.window_icon)
    app = Desktop(root)
    if "--smoke" not in sys.argv:
        app.session.restore()
        if event:
            app.summon = summon.Summon(lambda what:app.post(lambda:app.called(what)),event,notes.load()["shortcut"])
            root.after(20000,app.look_for_news)
            root.after(3000,app.ticking)
            root.after(2000,app.phone.restore)
            root.after(1500,app.after_update)
            root.after(2500,lambda:system.permissions(app.overlay.answers.show))
            app.tray = tray.Tray(lambda what:app.post(lambda:app.called(what)),icon)
            root.after(4000,lambda:(hearing.resume(app),lips.resume(app)))
        try:
            app.doors(True)
        except OSError as exc:
            note(exc)
        if app.session.ready:
            app.enable_ai()
        elif not (app.way_in and notes.load()["seen"]):
            root.after(300,app.connect)
    else:
        def draw():
            app.overlay.draw("box",x=140,y=120,w=200,h=90)
            app.overlay.draw("arrow",x=110,y=280,x2=220,y2=210)
            app.overlay.point(240,190)
        draw()
        def check(again=3):
            ok = not app.active and app.overlay.ink.count==2 and bool(app.overlay.pointer.visible())
            if not ok and again and not app.overlay.ink.count:
                draw()                  # The screen changed meanwhile, such as a Dock that was still growing. That wipes them.
                root.after(1500,lambda:check(again-1))
                return
            print("overlay",ok,app.status.get(),*(() if ok else (app.active,app.overlay.ink.count,app.overlay.pointer.visible())))
            app.close()
            if not ok:
                raise SystemExit(1)
        root.after(1500,check)
    root.mainloop()
