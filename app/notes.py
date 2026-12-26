"""What the user told Zenglide to keep in mind, and their settings. A small file on this PC that only changes when they ask. Never a key."""
import json
from pathlib import Path
import re

FILE = Path.home()/".zenglide"/"notes.json"
MOST = 60


ASK = "never","matters","every"          # when to ask the user before acting
ALOUD = "talk","always","never"          # when replies are said out loud: only to somebody who was talking, or always
VOICES = "daniel","river","sarah","george","brian","theo","miles","nora","iris","windows"
LANGUAGES = (("en","English"),("","Any language"),("es","Spanish"),("fr","French"),("de","German"),("it","Italian"),("pt","Portuguese"),("nl","Dutch"),
             ("pl","Polish"),("hi","Hindi"),("ur","Urdu"),("ar","Arabic"),("zh","Chinese"),("ja","Japanese"))
SHORTCUT = "ctrl+shift+space"


def spot(got):
    """Where the user put the answer box: how far across and how far down the screen, both from 0 to 1."""
    fine = isinstance(got,list) and len(got)==2 and all(isinstance(v,(int,float)) and 0<=v<=1 for v in got)
    return [float(v) for v in got] if fine else [1.,1.]


def choices(got):
    """The settings, each with something sensible when it is missing or damaged."""
    known = got.get("known") if isinstance(got.get("known"),dict) else {}
    aloud = got.get("aloud")
    return {"aloud":"always" if aloud is True else aloud if isinstance(aloud,str) and aloud in ALOUD else "talk","voice":got.get("voice") if got.get("voice") in VOICES else VOICES[0],
            "ask":got.get("ask") if got.get("ask") in ASK else "matters" if "ask" in got else "never","language":got.get("language") if got.get("language") in dict(LANGUAGES) else "en",
            "shortcut":got.get("shortcut") if isinstance(got.get("shortcut"),str) else SHORTCUT,"updates":got.get("updates") is not False,"box":spot(got.get("box")),"watch":got.get("watch") is not False,
            "door":got.get("door") is True,"ears":got.get("ears") if got.get("ears") in ("own","online") else "","wake":got.get("wake") if got.get("wake") in ("name","clap","both") else "","mine":got.get("mine") is True,"seen":str(got.get("seen") or "")[:20],"ai":got.get("ai") if isinstance(got.get("ai"),str) else "",
            "known":{str(name):{k:str(v)[:300] for k,v in one.items() if k in ("quick","careful","hears","address")} for name,one in known.items() if isinstance(one,dict)}}


def load():
    try:
        got = json.loads(FILE.read_text(encoding="utf-8"))
        return {"about":[str(x)[:300] for x in got.get("about",[])][:MOST],"private":[str(x)[:60] for x in got.get("private",[]) if str(x).strip()],
                **choices(got)}
    except (OSError,ValueError,AttributeError,TypeError):
        return {"about":[],"private":[],**choices({"ask":"matters"})}      # What they chose can't be read, so the careful way.


def save(**new):
    got = {**load(),**new}
    FILE.parent.mkdir(exist_ok=True)
    spare = FILE.with_suffix(".new")
    spare.write_text(json.dumps(got,ensure_ascii=False,indent=1),encoding="utf-8")
    spare.replace(FILE)             # Never half a file, even if the PC goes off now.


def words(text):
    return re.findall(r"\w+",text.lower())


def said(text,request):
    """Most of this really came out of the user's mouth. A web page must never be able to plant a note."""
    mine,theirs = words(text),set(words(request))
    return bool(mine) and sum(x in theirs for x in mine)>=len(mine)*.6


ADDRESS = re.compile(r"https?:|www\.|\b[\w-]+\.[a-z]{2,}\b|[\w.+-]+@|[a-z]:[\\/]|\\\\|\\|(?<!\w)(?:[~/][\w.~/-]|[%$][a-z_{])|\b\d{1,3}(?:\.\d{1,3}){3}\b",re.I)


def strange(text,request,most=2):
    """The sentences of a job that did not come from the user: an address or place they never named, or more than a few other words."""
    from past import words as matter
    clean = lambda x:x.lower().strip(".,;:!?()[]{}\"'“”‘’<>")
    known,told = {clean(x) for x in request.split()},matter(request)
    rows = [x.strip() for x in re.split(r"(?<=[.!?;])\s+|\n+",text) if x.strip()]
    return [x for x in rows if words(x) and (not said(x,request) or len(matter(x)-told)>most or any(ADDRESS.search(y) and clean(y) not in known for y in re.sub(r"</[a-z][a-z0-9]*>"," ",x,flags=re.I).split()))]


def private(title):
    """The private app or site a window or tab belongs to, or None."""
    low = " ".join(title.lower().split())
    return next((p for p in load()["private"] if re.search(rf"(?<!\w){re.escape(p.lower())}(?!\w)",low)),None)
