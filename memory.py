"""What Zenglide keeps in mind and what it must never look at, in one place where the user can read and change it."""
import tkinter as tk
from card import FIELD,INK,LINE,Card
import notes


def show(app):
    old = getattr(app,"kept",None)
    if old and old.alive:
        old.close()
    card = app.kept = Card(app.root,"Zenglide · What it remembers",520,520)
    card.clear()
    card.text("What it remembers",28,18,17,INK,True)
    got,p = notes.load(),card.px
    boxes = []
    for title,name,y,h in (("Keep in mind, one thing on each line",  "about",62,216),("Apps and sites it must never look at","private",324,96)):
        card.text(title,28,y,13)
        card.picture(card.slab(464,h,13,FIELD,LINE),28,y+26)
        box = tk.Text(card.canvas,wrap="word",relief="flat",bd=0,bg=FIELD,fg=INK,font=("Segoe UI",-p(14)),spacing3=p(4),undo=True,
                      insertbackground="#b9c4dc",highlightthickness=0,selectbackground="#3a4152")
        box.insert("1.0","\n".join(got[name]))
        card.canvas.create_window(p(42),p(y+36),window=box,anchor="nw",width=p(436),height=p(h-20))
        boxes.append((name,box))
    def keep():
        notes.save(**{name:list(dict.fromkeys(x for x in (" ".join(line.split()) for line in box.get("1.0","end").split("\n")) if x)) for name,box in boxes})
        card.close()
    card.button("save","Save",28,464,464,keep,main=True,h=42)
    card.boxes = boxes
    card.open()
    boxes[0][1].focus_set()
    return card
