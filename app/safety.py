"""What Zenglide may do, what leaves the PC, and a way to take everything back. In one window, in plain words."""
from pathlib import Path
from card import INK,SOFT,WARN,Card
from hands import browse
import brain
import door
import lips
import local
import notes
import past
import plan
import shutil
import shortcut
import vault
import who

HOME = "https://github.com/zen-ai-frontier/zenglide"
RULES = {"matters":"It asks you before it pays, sends, deletes, installs or runs something.","every":"It asks you before every step.",
         "never":"It never asks first. You chose that, and can change it under Ask before."}


def show(app):
    old = getattr(app,"safety",None)
    if old and old.alive:
        old.close()
    card = app.safety = Card(app.root,"Zenglide · Safety and privacy",520,520)
    card.sure = False
    draw(app,card)
    card.open()
    return card


def draw(app,card):
    card.clear()
    ready = app.session.ready
    who = app.session.service.name if ready else "the app you let in" if app.way_in else "the AI you choose"
    who = {"Your server":"your server","your ChatGPT plan":"OpenAI"}.get(who,who)
    card.text("Safety and privacy",28,18,17,INK,True)
    y = 66
    for i,(sign,title,text) in enumerate((
            ("\uea18","You stay in charge",RULES[notes.load()["ask"]]+" Esc stops it at any moment."),
            ("\ue724","What leaves your PC",f"Your request and what is in the windows it uses go to {who}. Nothing goes to Zenglide's makers."),
            ("\ue72e","Your sign-ins","Windows keeps them locked on this PC. What is in password boxes is never read or sent."),
            ("\ue943","Nothing hidden","All of its code is public, so anyone can check that this is true."))):
        card.sign(sign,28,y+2,i/3)
        card.text(title,78,y-2,14.5,INK,True)
        y = max(y+58,card.text(text,78,y+20,13,SOFT,wide=410))+16
    card.button("leaves","What leaves my PC",28,y+4,226,lambda:browse(HOME+"/blob/main/PRIVACY.md"),h=42)
    card.button("code","See the code",266,y+4,226,lambda:browse(HOME),h=42)
    def wipe():
        if not card.sure:
            card.sure = True
            draw(app,card)
            return
        left = erase(app)
        card.close()
        app.overlay.answers.show("Everything Zenglide kept is gone. Quit it and delete its folder to remove it completely."+
                                 (" I couldn't change "+" or ".join(left)+"." if left else ""),pinned=True)
    if card.sure:
        card.text("This signs you out and deletes your keys, settings, what it remembers and the safe copies of folders it worked in. It can't be undone.",28,y+60,12.5,WARN,center=True)
        card.button("wipe","Yes, delete it all",28,y+102,226,wipe,h=42)
        card.button("keep","Keep it",266,y+102,226,lambda:(setattr(card,"sure",False),draw(app,card)),main=True,h=42)
    else:
        card.link("wipe","Remove everything Zenglide keeps",y+72,wipe)


def erase(app):
    """Take back all it ever wrote outside its own folder. Returns what could not be changed."""
    left = []
    for name,label in (("claude","the Claude app's settings"),("codex","the ChatGPT app's settings")):
        try:
            if door.joined(name):
                door.join(name,False)
        except brain.Refused:
            left.append(label)
    if app.way_in:
        app.way_in.close()
        app.way_in = None
    if plan.FILE.exists() and not plan.Plan().leave():
        left.append("OpenAI's list of connected apps")
    app.sign_out()
    for name in brain.ALL:
        vault.delete(vault.label(name))
    for link in (shortcut.place(),shortcut.startup()):
        try:
            link.unlink(missing_ok=True)
        except OSError:
            left.append("the Start menu")
    app.panel.record(False)
    try:
        local.fetch.stop()
        lips.fetch.stop()
        local.remove()
        who.remove()
        lips.remove()
    except OSError:
        left.append("the speech model")
    try:
        left += app.projects.forget()
        app.phone.forget()
    except OSError:
        left.append("the phone or the projects list")
    past.close()
    folder = Path(notes.FILE).parent
    for name in ("notes.json","habits.json","past.bin","voice.bin","myvoice.bin","spend.json","errors.txt","chatgpt.bin","door.json","reminders.json","phone.bin"):      # Only what is ours, by name.
        try:
            (folder/name).unlink(missing_ok=True)
        except OSError:
            left.append(name)
    shutil.rmtree(folder/"update",ignore_errors=True)
    return left
