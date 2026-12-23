"""What the user told Zenglide to keep in mind, and their settings. A small file on this PC that only changes when they ask. Never a key."""
import json
from pathlib import Path
import re

FILE = Path.home()/".zenglide"/"notes.json"
MOST = 60


ASK = "never","matters","every"          # when to ask the user before acting
LANGUAGES = (("en","English"),("","Any language"),("es","Spanish"),("fr","French"),("de","German"),("it","Italian"),("pt","Portuguese"),("nl","Dutch"),
             ("pl","Polish"),("hi","Hindi"),("ur","Urdu"),("ar","Arabic"),("zh","Chinese"),("ja","Japanese"))
SHORTCUT = "ctrl+shift+space"


def choices(got):
    """The settings, each with something sensible when it is missing or damaged."""
    known = got.get("known") if isinstance(got.get("known"),dict) else {}
    return {"ask":got.get("ask") if got.get("ask") in ASK else "never","language":got.get("language") if got.get("language") in dict(LANGUAGES) else "en",
            "shortcut":got.get("shortcut") if isinstance(got.get("shortcut"),str) else SHORTCUT,"updates":got.get("updates") is not False,
            "door":got.get("door") is True,"seen":str(got.get("seen") or "")[:20],"ai":got.get("ai") if isinstance(got.get("ai"),str) else "",
            "known":{str(name):{k:str(v)[:300] for k,v in one.items() if k in ("quick","careful","hears","address")} for name,one in known.items() if isinstance(one,dict)}}


def load():
    try:
        got = json.loads(FILE.read_text(encoding="utf-8"))
        return {"about":[str(x)[:300] for x in got.get("about",[])][:MOST],"private":[str(x)[:60] for x in got.get("private",[]) if str(x).strip()],
                "aloud":bool(got.get("aloud")),**choices(got)}
    except (OSError,ValueError,AttributeError,TypeError):
        return {"about":[],"private":[],"aloud":False,**choices({})}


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


def private(title):
    """The private app or site a window or tab belongs to, or None."""
    low = " ".join(title.lower().split())
    return next((p for p in load()["private"] if re.search(rf"(?<!\w){re.escape(p.lower())}(?!\w)",low)),None)
