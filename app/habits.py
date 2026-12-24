"""What Zenglide picks up about its user by itself: which apps and sites they open, how, and when they put it right.

Only things the user asked for in their own words are counted, never anything a page or a message says. It stays in one small file on this PC."""
import json
import re
import threading
import time
import notes
import sense

ENOUGH = 3                      # times before it counts as a habit
MOST = 80
lock = threading.Lock()


def file():
    return notes.FILE.with_name("habits.json")


def load():
    try:
        got = json.loads(file().read_text(encoding="utf-8"))
        places = {str(k)[:60]:{"web":int(v.get("web",0)),"app":int(v.get("app",0)),"last":float(v.get("last",0)),"pick":v.get("pick") if v.get("pick") in ("web","app") else ""}
                  for k,v in got.get("places",{}).items() if isinstance(v,dict)}
        return {"on":got.get("on") is not False,"places":places,"uses":{str(k):str(v)[:60] for k,v in got.get("uses",{}).items() if k in sense.USES}}
    except (OSError,ValueError,AttributeError,TypeError):
        return {"on":True,"places":{},"uses":{}}


def save(got):
    try:
        file().parent.mkdir(exist_ok=True)
        spare = file().with_suffix(".new")
        spare.write_text(json.dumps(got,ensure_ascii=False,indent=1),encoding="utf-8")
        spare.replace(file())
    except OSError:
        pass                    # A habit missed is no reason to stop somebody's request.


def saw(name,way):
    """The user asked for this app or site, and it opened this way."""
    with lock:
        got = load()
        if not got["on"]:
            return
        one = got["places"].setdefault(name[:60],{"web":0,"app":0,"last":0.,"pick":""})
        one[way] += 1
        one["last"] = time.time()
        while len(got["places"])>MOST:
            del got["places"][min(got["places"],key=lambda k:got["places"][k]["last"])]
        save(got)


def put_right(name,way):
    """'No, in Chrome': said once is enough."""
    with lock:
        got = load()
        if not got["on"]:
            return
        one = got["places"].setdefault(name[:60],{"web":0,"app":0,"last":time.time(),"pick":""})
        one["pick"] = way
        save(got)


def way(name):
    """'web' or 'app' when the user has shown which they want for something that has both, else ''."""
    got = load()
    return got["places"].get(name,{}).get("pick","") if got["on"] else ""


def usual(kind):
    """The mail, music or calendar this user means, once that is clear."""
    got = load()
    if not got["on"]:
        return None
    if got["uses"].get(kind):
        return got["uses"][kind]
    seen = {k:v["web"]+v["app"] for k,v in got["places"].items() if k in sense.USES[kind]}
    best = max(seen,key=seen.get,default=None)
    return best if best and seen[best]>=ENOUGH and seen[best]>=2*sum(n for k,n in seen.items() if k!=best) else None


def lines():
    """[(key, sentence)] of what has been learned, for the user to read and take back."""
    got,out = load(),[]
    for kind in sense.USES:
        name = usual(kind)
        if name:
            out.append((("uses",kind),f"Your {kind} is {name}"))
    for name,one in sorted(got["places"].items(),key=lambda x:-(x[1]["web"]+x[1]["app"])):
        if one["pick"]:
            out.append((("places",name),f"Open {name} "+("on the web, not the app" if one["pick"]=="web" else "as the app, not the website")))
        elif one["web"]+one["app"]>=ENOUGH:
            out.append((("places",name),f"You often open {name}"))
    return out


def forget(key=None):
    with lock:
        got = load()
        if key is None:
            got["places"],got["uses"] = {},{}
        else:
            got[key[0]].pop(key[1],None)
            if key[0]=="uses":
                for name in sense.USES[key[1]]:
                    got["places"].pop(name,None)
        save(got)


def switch(on):
    with lock:
        save({**load(),"on":bool(on)})


def brief():
    """One line for the AI, so "my email" or "my music" needs no question."""
    got = load()
    if not got["on"]:
        return ""
    known = [f"{kind} is {usual(kind)}" for kind in sense.USES if usual(kind)]
    often = [k for k,v in sorted(got["places"].items(),key=lambda x:-(x[1]["web"]+x[1]["app"])) if v["web"]+v["app"]>=ENOUGH and re.fullmatch(r"[\w &+'()-]{1,40}",k)][:6]
    return "; ".join([*known,*(["often opened: "+", ".join(often)] if often else [])])
