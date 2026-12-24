"""What Zenglide keeps in mind, what it picked up by itself and what it must never look at, where the user can read and change all of it."""
import tkinter as tk
from card import FIELD,FAINT,INK,LINE,SOFT,Card
import habits
import notes


def show(app,learned=False):
    old = getattr(app,"kept",None)
    if old and old.alive:
        old.close()
    card = app.kept = Card(app.root,"Zenglide · What it remembers",520,540)
    card.boxes = []
    (noticed if learned else told)(card)
    card.open()
    if card.boxes:
        card.boxes[0][1].focus_set()
    return card


def pages(card,on):
    keep(card)
    card.clear()
    card.text("What it remembers",28,18,17,INK,True)
    card.button("told","You told it",28,58,226,lambda:told(card),h=38,on=on==0)
    card.button("noticed","It noticed",266,58,226,lambda:noticed(card),h=38,on=on==1)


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
        box = tk.Text(card.canvas,wrap="word",relief="flat",bd=0,bg=FIELD,fg=INK,font=("Segoe UI",-p(14)),spacing3=p(4),undo=True,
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
