"""Choosing how speech becomes words: free on this PC, or online with the user's key."""
from card import FAINT,FIELD,INK,LINE,SOFT,WARN,Card
from PIL import Image,ImageDraw,ImageTk
import local
import mark
import notes

SIZE = f"{round(local.WHOLE/1e6)} MB"
HERE = "Now what you say is turned into words on this PC, free. Click the circle and talk."


def missing():
    """Why it can't be done on this PC, in plain words, or nothing when it can."""
    language = notes.load()["language"]
    if not local.engine():
        return "This copy of Zenglide came without the part for that."
    if local.memory()<local.MEMORY:
        return "It needs a PC with 8 GB of memory or more."
    if language not in local.SPEAKS:
        return f"It doesn't understand {dict(notes.LANGUAGES)[language]} yet."
    return ""


def now(app):
    """In a word or two, for the menu."""
    if local.fetch.busy:
        return f"Getting it, {round(100*local.fetch.share)}%"
    ears = app.session.ears()
    return "Not set up" if not ears else "Online" if ears[0] is not local.HERE else "Free, on this PC"


def pick(app,way):
    notes.save(ears=way)
    app.voice.close()               # The next words go the new way.
    app.panel.settle()
    if way=="own" and not local.ready():
        fetch(app)
    elif way=="online":
        local.fetch.stop()
        local.ears.sleep()


def fetch(app):
    def done():
        if local.fetch.error:
            app.post(lambda:app.overlay.answers.show(local.fetch.error))
        elif local.own():
            app.post(lambda:(app.voice.close(),app.panel.settle(),app.overlay.answers.show(HERE)))
    local.fetch.start(done)


def rows(card,app,y,again,key,x=48,w=424):
    """The two ways, on any card. again: draw the page once more. key: open the page for adding a key."""
    got,why,online = notes.load()["ears"],missing(),app.session.hosts()
    own = not why and (got=="own" or not online and local.ready())
    def here():
        if not why:
            pick(app,"own")
            again()
    def there():
        if online:
            pick(app,"online")
            again()
        else:
            key()
    card.option("own","Free, on this PC",why or ("Nothing you say leaves it. Works without internet" if local.ready() else f"Nothing you say leaves it. One download, {SIZE}"),
                y,here,on=own,x=x,w=w,h=62,icon="\ue7f8",tint=.1)
    card.option("online","Online, small cost",f"Every language, using {online[0].name}. Around a cent a minute" if online else "Every language. Needs an OpenRouter, OpenAI, Gemini or Grok key",
                y+72,there,on=bool(online) and not own,x=x,w=w,h=62,icon="\ue774",tint=.7)
    if own and not local.ready():
        progress(card,app,y+146,again,x,w)


def progress(card,app,y,again,x,w):
    """How far the download is. It goes on when the window is closed."""
    page = card.leaf = object()
    f,p = local.fetch,card.px
    going = f.busy
    def stop():
        f.stop()
        notes.save(ears="")
        again()
    def put(im,y):
        card.shown.append(ImageTk.PhotoImage(im,master=card.win))
        card.canvas.create_image(p(x),p(y),image=card.shown[-1],anchor="nw",tags="got")
    def say(text,color):
        im = Image.new("RGBA",(p(w-64),p(24)))
        ImageDraw.Draw(im).text((0,im.height/2),text,font=card.font(12.5),fill=color,anchor="lm")
        put(im,y+14)
    def step():
        if not card.alive or card.leaf is not page:
            return
        if local.ready() or f.busy!=going:
            again()
            return
        card.canvas.delete("got")
        card.shown = []
        if not going:
            say(f.error or "The download isn't finished.",WARN if f.error else SOFT)
            return
        im = card.slab(w,7,3.5,FIELD,LINE)
        wide = round(im.width*f.share)
        full = Image.new("RGBA",im.size)
        d = ImageDraw.Draw(full)
        for i in range(wide):
            d.line((i,0,i,im.height),fill=mark.blend(i/im.width))
        shape = Image.new("L",im.size)
        ImageDraw.Draw(shape).rounded_rectangle((0,0,max(wide,im.height)-1,im.height-1),im.height/2,fill=255)
        im.paste(full,(0,0),shape if wide else Image.new("L",im.size))
        put(im,y+4)
        say(f"{round(f.have/1e6)} of {SIZE}. You can close this and carry on.",SOFT)
        card.root.after(300,step)
    if going:
        card.link("stop","Stop",y+14,stop,x=x+w-30)
    else:
        card.link("resume","Carry on",y+14,lambda:(fetch(app),again()),x=x+w-54)
    step()


def resume(app):
    """A download that a restart cut short goes on by itself."""
    if notes.load()["ears"]=="own" and not missing() and not local.ready():
        fetch(app)


def show(app):
    old = getattr(app,"hearing",None)
    if old and old.alive:
        old.close()
    card = app.hearing = Card(app.root,"Zenglide · How it hears you",520,340)
    def again():
        if not card.alive:
            return
        card.leaf = None
        card.clear()
        card.text("How should it hear you?",28,18,17,INK,True)
        card.text("Both are good in English. You can change this any time.",28,48,13,SOFT)
        rows(card,app,86,again,lambda:(card.close(),app.panel.ears()),28,464)
        if local.ready() and app.session.hosts() and notes.load()["ears"]!="own":
            card.link("remove",f"Remove the download and free {SIZE}",296,lambda:(local.remove(),again()),x=28)
        elif notes.load()["ears"]!="own" or local.ready():
            card.text("Typing always works too.",28,296,12.5,FAINT)
    again()
    card.open()
    return card
