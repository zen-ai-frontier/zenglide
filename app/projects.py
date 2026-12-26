"""The list of projects that go on in the background: how each one stands, what came out, and the buttons for it."""
from pathlib import Path
import time
import files
import jobs
import past
from card import FAINT,INK,LINE,SOFT,WARN,Card

SIGNS = {"done":("\ue73e",.45),"asking":("\ue897",.95),"failed":("\ue7ba",1.),"stopped":("\ue71a",.7),"limit":("\ue823",.8)}


def show(app,one=None):
    old = getattr(app,"board",None)
    if old and old.alive:
        old.close()
    card = app.board = Card(app.root,"Zenglide · Projects",520,540)
    card.page = one["id"] if one else None
    draw(app,card)
    card.open()
    watch(app,card)
    return card


def watch(app,card):
    """What is being done right now changes by itself."""
    if not card.alive:
        return
    now = seen(app)
    if now!=card.seen:
        draw(app,card)
    card.win.after(1000,lambda:watch(app,card))


def seen(app):
    return [(p["id"],app.projects.now(p),p["why"],len(p["reports"])) for p in app.projects.all]


def draw(app,card):
    card.seen = seen(app)
    one = next((p for p in app.projects.all if p["id"]==card.page),None)
    card.clear()
    (detail if one else rows)(app,card,*([one] if one else []))


def short(text,most):
    text = " ".join(str(text).split())
    return text if len(text)<=most else text[:most-1].rstrip()+"…"


def rows(app,card):
    card.page = None
    card.text("Projects",28,18,17,INK,True)
    all_ = sorted(app.projects.all,key=lambda p:-p["changed"])
    if not all_:
        there = jobs.engines()
        card.text("Say what you want made, like “make me a quiz app for my biology test”. It is built and tested in the background, checked against what you asked, and you hear when it's ready."
                  if there else "Projects are built by Claude Code or Codex, on the plan you already have. Neither is on this computer yet. Until then I can give the work to the Claude or ChatGPT app instead.",28,64,14,SOFT,wide=464)
        if there:
            card.text(f"Works with: {' and '.join(x.name for x in there)}",28,170,13,FAINT)
        else:
            card.button("get","How to get Claude Code",28,190,464,lambda:web("https://claude.com/claude-code"),main=True,h=42)
        return
    for i,p in enumerate(all_[:7]):
        icon,tint = SIGNS.get(p["state"],("\ue768",.2))
        def go(p=p):
            card.page = p["id"]
            draw(app,card)
        card.option(p["id"],short(p["title"],44),short(app.projects.now(p)+(" · "+p["reports"][-1]["summary"] if p["state"]=="done" and p["reports"] else ""),62),62+64*i,go,x=28,w=464,h=56,icon=icon,tint=tint)


def web(url):
    from hands import browse
    browse(url)


def detail(app,card,p):
    mine,last = app.projects,p["reports"][-1] if p["reports"] else {}
    def back():
        card.page = None
        draw(app,card)
    card.link("back","‹ All projects",20,back,x=28)
    y = card.text(short(p["title"],44),28,48,18,INK,True)
    y = card.text(f"{mine.now(p)} · {jobs.ENGINES[p['engine']].name} · {past.day(p['changed'])}",28,y+2,13,WARN if p["state"] in ("asking","failed") else FAINT)
    if p["why"]:
        y = card.text(short(p["why"],230),28,y+8,14,INK)
        if p["state"]=="asking":
            y = card.text(f"Tell me the answer, like “for {short(p['title'],24)}: …”, and it goes on.",28,y+6,13,FAINT)
    if last.get("summary"):
        y = card.text(short(last["summary"],260),28,y+10,14,SOFT)
    for title,name in (("Made and tested","done"),("Not done","left")):
        if last.get(name) and y<360:
            y = card.text(title,28,y+10,12.5,FAINT)
            for one in last[name][:3 if name=="done" else 2]:
                if y<390:
                    y = card.text("• "+short(one,120),28,y+2,13.5,INK)
    if not last:
        y = card.text("You asked: "+short(p["asked"][0],300),28,y+10,14,SOFT)
    result = Path(p["folder"])/last["open"] if last.get("open") else None
    def folder():
        files.show(Path(p["folder"]))
    wide = 464
    if result and inside(result,p["folder"]):
        card.button("open","Open the result",28,424,226,lambda:files.show(result),main=True,h=42)
        card.button("folder","Open its folder",266,424,226,folder,h=42)
    else:
        card.button("folder","Open its folder",28,424,wide,folder,main=True,h=42)
    if p["state"] in jobs.OPEN:
        card.link("stop","Stop working on it",484,lambda:(mine.stop(p),draw(app,card)),x=28)
    else:
        if p["state"]!="done":
            card.link("on","Carry on",484,lambda:(mine.add(p,""),draw(app,card)),x=28)
        def drop():
            mine.drop(p)
            back()
        card.link("drop","Take off the list (the folder stays)",484,drop,x=28 if p["state"]=="done" else 250)


def inside(path,folder):
    """A result has to be a file in the project's own folder, whatever the maker wrote."""
    try:
        real = path.resolve()
        return real.is_file() and Path(folder).resolve() in real.parents
    except OSError:
        return False
