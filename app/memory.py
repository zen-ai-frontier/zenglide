"""What Zenglide keeps in mind, what it picked up by itself and what it must never look at, where the user can read and change all of it."""
import tkinter as tk
from card import FIELD,FAINT,INK,LINE,SOFT,Card
import habits
import notes
import past
import system


def show(app,learned=False,talks=False):
    old = getattr(app,"kept",None)
    if old and old.alive:
        old.close()
    card = app.kept = Card(app.root,"Zenglide · What it remembers",520,540)
    card.boxes = []
    (before if talks else noticed if learned else told)(card)
    card.open()
    if card.boxes:
        card.boxes[0][1].focus_set()
    return card


def pages(card,on):
    keep(card)
    card.clear()
    card.text("What it remembers",28,18,17,INK,True)
    card.button("told","You told it",28,58,148,lambda:told(card),h=38,on=on==0)
    card.button("noticed","It noticed",186,58,148,lambda:noticed(card),h=38,on=on==1)
    card.button("before","Before",344,58,148,lambda:before(card),h=38,on=on==2)


def keep(card):
    """What was typed counts as soon as the page is left, so nothing is lost by looking at the other one."""
    if card.boxes:
        notes.save(**{name:list(dict.fromkeys(x for x in (" ".join(line.split()) for line in box.get("1.0","end").split("\n")) if x)) for name,box in card.boxes})
        card.boxes = []


def told(card):
    pages(card,0)
    got,p = notes.load(),card.px
    for title,name,y,h in (("Keep in mind, one thing on each line","about",112,190),("Apps and sites it must never look at","private",342,92)):
        card.text(title,28,y,13)
        card.picture(card.slab(464,h,13,FIELD,LINE),28,y+26)
        box = tk.Text(card.canvas,wrap="word",relief="flat",bd=0,bg=FIELD,fg=INK,font=(system.FACE,-p(14)),spacing3=p(4),undo=True,
                      insertbackground="#b9c4dc",highlightthickness=0,selectbackground="#3a4152")
        box.insert("1.0","\n".join(got[name]))
        card.canvas.create_window(p(42),p(y+36),window=box,anchor="nw",width=p(436),height=p(h-20))
        card.boxes.append((name,box))
    def save():
        keep(card)
        card.close()
    card.button("save","Save",28,480,464,save,main=True,h=42)


def noticed(card):
    pages(card,1)
    on = habits.load()["on"]
    def turn():
        habits.switch(not on)
        noticed(card)
    card.option("learn","Learn what I like","Apps and sites you open. Stays here, and your AI gets a short hint",112,turn,on=on,box=True,x=28,w=464)
    rows = habits.lines()[:7]
    if not rows:
        card.text("Nothing yet. Once you've opened the same things a few times, they show up here."if on else "It isn't learning anything.",28,204,13.5,SOFT)
    def drop(key):
        habits.forget(key)
        noticed(card)
    for i,(key,text) in enumerate(rows):
        y = 182+38*i
        card.text(text,34,y+6,14,INK if on else FAINT)
        card.link(f"drop{i}","Forget",y+6,lambda k=key:drop(k),x=440)
    if rows:
        card.link("all","Forget all of this",492,lambda:drop(None))


def before(card):
    """What it knows from earlier conversations."""
    pages(card,2)
    got = past.load()
    on = got["on"]
    def turn():
        past.switch(not on)
        before(card)
    card.option("recall","Remember our conversations","Also after a restart. Locked on this PC. Your AI only gets the lines that fit",112,turn,on=on,box=True,x=28,w=464)
    facts,talks = got["facts"][-3:],got["talks"][-3:]
    def drop(one):
        past.forget(lambda x:x is one)
        before(card)
    y = 182
    for i,(title,rows,words) in enumerate((("About you",facts,lambda x:x["text"][:1].upper()+x["text"][1:]),("Lately",talks,lambda x:x["asked"][:1].upper()+x["asked"][1:]))):
        if not rows:
            continue
        card.text(title,34,y+2,12.5,FAINT)
        y += 24
        for j,one in enumerate(reversed(rows)):
            text = words(one)
            card.text(text if len(text)<50 else text[:48].rstrip()+"…",34,y+4,14,INK if on else FAINT)
            card.link(f"gone{i}{j}","Forget",y+4,lambda o=one:drop(o),x=440)
            y += 34
        y += 10
    if not facts and not talks:
        card.text("Nothing yet. What you talk about and what you say about\nyourself is kept here." if on else "It forgets everything when it closes.",28,204,13.5,SOFT)
    else:
        more = len(got["facts"])+len(got["talks"])
        card.link("all",f"Forget all {more}" if more>1 else "Forget this",492,lambda:(past.forget(),before(card)))
