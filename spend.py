"""What each part of Zenglide cost, day by day, as OpenRouter reported it. Kept on this PC, amounts only."""
import json
from pathlib import Path
import threading
import time

FILE = Path.home()/".zenglide"/"spend.json"
KINDS = (("haiku","Doing things"),("sonnet","Talking and hard steps"),("transcribe","Listening"),("eleven","Speaking"),("tts","Speaking"),("sonar","Research"))
lock = threading.Lock()


def load():
    try:
        got = json.loads(FILE.read_text(encoding="utf-8"))
        return got if isinstance(got,dict) else {}
    except (OSError,ValueError):
        return {}


def add(model,usage):
    """Never gets in the way of an answer, whatever the numbers look like."""
    try:
        cost = float((usage or {}).get("cost") or 0)
        if cost<=0:
            return
        kind = next((name for part,name in KINDS if part in str(model)),"Other")
        with lock:
            days = load()
            day = days.setdefault(time.strftime("%Y-%m-%d"),{})
            one = day.setdefault(kind,[0.,0])
            one[0],one[1] = round(one[0]+cost,7),one[1]+1
            days = dict(sorted(days.items())[-60:])
            FILE.parent.mkdir(exist_ok=True)
            FILE.write_text(json.dumps(days),encoding="utf-8")
    except (OSError,ValueError,TypeError,AttributeError,KeyError,IndexError):
        pass


def today():
    """[(part, dollars)], the dearest first."""
    try:
        return sorted(((k,v[0]) for k,v in load().get(time.strftime("%Y-%m-%d"),{}).items()),key=lambda x:-x[1])
    except (TypeError,IndexError,AttributeError):
        return []
