"""Reminders that are still there tomorrow. They wait in a small file on this computer, so closing Zenglide or a restart doesn't lose them."""
import json
import time
import notes

YEAR = 366*86400


def place():
    return notes.FILE.with_name("reminders.json")


def load():
    """[[when, words]], the soonest first."""
    try:
        return sorted([float(at),str(text)[:300]] for at,text in json.loads(place().read_text(encoding="utf-8")))
    except (OSError,ValueError,TypeError):
        return []


def save(all_):
    file = place()
    file.parent.mkdir(exist_ok=True)
    spare = file.with_suffix(".new")
    spare.write_text(json.dumps(sorted(all_),ensure_ascii=False),encoding="utf-8")
    spare.replace(file)


def add(at,text):
    save([x for x in load() if x!=[at,text]][-199:]+[[at,text]])


def due(now=None):
    """The words of every reminder whose time has come, each only once. One that was missed says when it was for."""
    now = now or time.time()
    all_ = load()
    ready = [x for x in all_ if x[0]<=now]
    if ready:
        save([x for x in all_ if x[0]>now])
    return [text if now-at<600 else f"{text} (this was for {time.strftime('%A %H:%M',time.localtime(at))})" for at,text in ready]


def when(step,now=None):
    """The moment a step means: "minutes" from now, or "at" as 2026-12-28 17:00."""
    now = now or time.time()
    at = str(step.get("at") or "").strip().replace("T"," ")[:16]
    if at:
        try:
            moment = time.mktime(time.strptime(at if " " in at else at+" 09:00","%Y-%m-%d %H:%M"))
        except (ValueError,OverflowError):
            raise ValueError("Write at like 2026-12-28 17:00") from None
    else:
        moment = now+float(step.get("minutes") or 0)*60
    if not now+2<=moment<=now+YEAR:
        raise ValueError("That time has passed already, or is more than a year away")
    return moment
