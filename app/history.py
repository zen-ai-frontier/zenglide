"""What was asked and what was done, for this session only. Nothing is written to disk."""
import tkinter as tk
from card import BACK,FAINT,INK,SOFT,Card
import system

EMPTY = "Nothing yet. What you ask, and each thing Zenglide did for it, shows up here."


class History:
    def __init__(self,root):
        self.root = root
        self.entries = []
        self.card = self.log = None

    def write(self,text):
        self.entries = [*self.entries[-99:],text]
        self.fill()

    def clear(self):
        self.entries = []
        self.fill()

    def show(self):
        if not self.card or not self.card.alive:
            card = self.card = Card(self.root,"Zenglide · History",540,440)
            card.clear()
            card.text("History",28,18,17,INK,True)
            card.link("clear","Clear",397,self.clear,x=28)
            p = card.px
            self.log = tk.Text(card.canvas,wrap="word",relief="flat",bd=0,bg=BACK,fg=INK,font=(system.FACE,-p(13)),spacing1=p(3),
                               state="disabled",cursor="arrow",highlightthickness=0,selectbackground="#3a4152")
            self.log.tag_configure("you",font=(system.STRONG,-p(13)),spacing1=p(14))
            self.log.tag_configure("step",foreground=FAINT,lmargin1=p(14),lmargin2=p(14),font=(system.FACE,-p(12)))
            self.log.tag_configure("empty",foreground=SOFT)
            card.canvas.create_window(p(28),p(56),window=self.log,anchor="nw",width=p(490),height=p(332))
        self.fill()
        self.card.open()

    def fill(self):
        if not self.card or not self.card.alive:
            return
        log = self.log
        log.configure(state="normal")
        log.delete("1.0","end")
        for entry in self.entries:
            for line in entry.split("\n"):
                if line.startswith("You · "):
                    log.insert("end",line[6:]+"\n","you")
                elif line.startswith("      "):
                    log.insert("end",line.strip()+"\n","step")
                else:
                    log.insert("end",line.removeprefix("Zenglide · ")+"\n")
        if not self.entries:
            log.insert("end",EMPTY,"empty")
        log.see("end")
        log.configure(state="disabled")
