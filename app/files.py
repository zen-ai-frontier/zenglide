"""Finding, opening and reading the user's own files. Only in their normal folders, never system or hidden ones."""
import os
import stat
from pathlib import Path
import re
import time
import zipfile
from xml.etree import ElementTree
import safe
from store import carry,discard,known,recover,reveal
import system

FOLDERS = ("Desktop","Documents","Downloads","Pictures","Videos","Music")
SKIP = {"node_modules","__pycache__","venv","site-packages","appdata","$recycle.bin"}
TEXT = {".txt",".md",".csv",".json",".log",".xml",".html",".htm",".yaml",".yml",".ini",".tex",".rtf",".srt",".css",".sql"}
SECRET = re.compile(r"password|passwd|secret|credential|private.?key|\.env|\.pem|\.kdbx|\.key$|seed.?phrase|recovery.?(?:code|key)",re.I)


def roots():
    places = [known(f) for f in FOLDERS]
    for name in ("OneDrive","OneDriveConsumer","OneDriveCommercial"):
        if os.environ.get(name):
            places += [Path(os.environ[name])/f for f in FOLDERS]
    found = {}
    for place in places:
        if place.is_dir():
            found.setdefault(os.path.normcase(os.path.realpath(place)),place)
    return list(found.values())


def find(words,places=None,most=12,limit=3.5):
    """Files and folders whose names hold every word, best and newest first."""
    want = [w for w in re.split(r"[\s_\-.]+",words.lower()) if w and w not in ("the","my","a","file","folder","called","named")]
    if not want:
        raise ValueError("Say part of the file's name")
    hits,until = [],time.monotonic()+limit
    waiting = [(p,0) for p in (places or roots())]
    while waiting and time.monotonic()<until:
        place,deep = waiting.pop(0)     # Nearest folders first, so running out of time costs least.
        try:
            entries = list(os.scandir(place))
        except OSError:
            continue
        for e in entries:
            low = e.name.lower()
            if low.startswith((".","~$")) or low in SKIP:
                continue
            try:
                folder = e.is_dir(follow_symlinks=False)
                if all(w in low for w in want):
                    hits.append((sum(len(w) for w in want)/len(low),e.stat().st_mtime,e.path,folder))
            except OSError:
                continue
            if folder and deep<8:
                waiting.append((e.path,deep+1))
    hits.sort(key=lambda h:(round(h[0],1),h[1]),reverse=True)
    return [(path,when,folder) for _,when,path,folder in hits[:most]]


PARTS = (".crdownload",".part",".partial",".tmp",".download",".opdownload")


def arrivals():
    """Finished files in Downloads and their sizes. Ones still coming in are left out."""
    found = {}
    for place in {known("Downloads"),Path.home()/"Downloads"}:
        try:
            for e in os.scandir(place):
                if e.is_file() and not e.name.lower().endswith(PARTS) and not e.name.startswith("."):
                    found[e.path] = e.stat().st_size
        except OSError:
            continue
    return found


def changed(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.


def show(path):
    """Open with its normal app. Programs and scripts are only shown in their folder, never run."""
    if safe.runs(path):
        reveal(path)
        return False
    if not system.start(path):
        raise RuntimeError("Windows could not open that file")
    return True


def read(path,most=15000):
    file = Path(path)
    if SECRET.search(file.name):
        raise ValueError("That looks like a file of passwords or keys, so it stays private")
    kind = file.suffix.lower()
    if kind==".docx":
        try:
            with zipfile.ZipFile(file) as z:
                info = z.getinfo("word/document.xml")
                if info.file_size>20_000_000:
                    raise ValueError("That document is too big to read")
                raw = z.read(info)
            if b"<!DOCTYPE" in raw[:2000]:
                raise ValueError("That document could not be read")
            tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            return "\n".join("".join(t.text or "" for t in p.iter(tag+"t")) for p in ElementTree.fromstring(raw).iter(tag+"p"))[:most]
        except (KeyError,zipfile.BadZipFile,ElementTree.ParseError):
            raise ValueError("That document could not be read") from None
    if kind not in TEXT:
        raise ValueError("That kind of file has to be opened to be read")
    with file.open("rb") as f:
        raw = f.read(most*4)
    if raw[:2] in (b"\xff\xfe",b"\xfe\xff"):
        return raw.decode("utf-16","replace")[:most]
    return raw.decode("utf-8-sig","replace")[:most]


# ---- many files at once ------------------------------------------------------------

KINDS = {"picture":{".jpg",".jpeg",".png",".gif",".webp",".heic",".bmp",".tif",".tiff"},"video":{".mp4",".mov",".mkv",".avi",".webm",".m4v"},
         "music":{".mp3",".wav",".flac",".m4a",".ogg",".aac"},"document":{".pdf",".doc",".docx",".txt",".rtf",".odt",".md"},
         "sheet":{".xls",".xlsx",".csv",".ods"},"slides":{".ppt",".pptx",".odp"},"archive":{".zip",".rar",".7z",".tar",".gz"},
         "installer":{".exe",".msi",".msix",".dmg",".pkg",".deb",".rpm",".appimage",".flatpakref"}}


def folder(name):
    """One of the user's folders, by its everyday name or its full path. Never anywhere else on the PC."""
    name = str(name or "Downloads").strip()
    if os.sep=="/":
        name = name.replace("\\","/")
        if name[1:2]==":":
            raise ValueError("There are no drive letters here. Give one of the folders by name")
    for f in FOLDERS:
        if name.lower().rstrip("s")==f.lower().rstrip("s"):
            return known(f)
    place = Path(name)
    if not place.is_absolute():
        # 'Downloads/Invoices', or a folder by name inside one of them.
        head,*rest = place.parts or ("",)
        for f in FOLDERS:
            if head.lower()==f.lower():
                place = known(f).joinpath(*rest)
                break
        else:
            place = next((r/name for r in roots() if (r/name).is_dir()),known("Documents")/name)
    real = Path(os.path.realpath(place))
    if not any(real==Path(os.path.realpath(r)) or Path(os.path.realpath(r)) in real.parents for r in roots()):
        raise ValueError("Only the user's own folders can be tidied: "+", ".join(FOLDERS))
    return real


def apart(info):
    """'hidden' for what belongs to the system or leads somewhere else, 'online' for what is kept only online."""
    windows,mac = getattr(info,"st_file_attributes",0),getattr(info,"st_flags",0)
    return "hidden" if windows&0x406 or mac&0x8000 or stat.S_ISLNK(info.st_mode) else "online" if windows&0x401000 or mac&0x40000000 else ""


def pick(place,has=(),kinds=(),older=0,deep=False,most=5000,until=None):
    """[(path, size, changed)] of the files in a folder that fit."""
    ends = set()
    for k in kinds:
        k = str(k).lower().strip()
        ends |= next((v for n,v in KINDS.items() if k.rstrip("s")==n.rstrip("s")),{"."+k.lstrip(".")})
    has,limit,found = [h.lower() for h in has],time.time()-older*86400,[]
    waiting = [Path(place)]
    while waiting and len(found)<most and not (until and time.monotonic()>until):
        try:
            entries = list(os.scandir(waiting.pop()))
        except OSError:
            continue
        for e in entries:
            low = e.name.lower()
            if low.startswith((".","~$")) or low=="desktop.ini" or low in SKIP:
                continue
            try:
                info = e.stat(follow_symlinks=False)
                if until and apart(info)=='online':
                    continue                             # weighing: kept only online, so it takes no space here
                if apart(info)=='hidden':       # hidden, system, or a link to somewhere else
                    continue
                if e.is_dir(follow_symlinks=False):
                    if deep:
                        waiting.append(Path(e.path))
                elif (not has or any(h in low for h in has)) and (not ends or os.path.splitext(low)[1] in ends) and (not older or info.st_mtime<=limit):
                    found.append((e.path,info.st_size,info.st_mtime))
            except OSError:
                continue
    return sorted(found,key=lambda f:f[2],reverse=True)


def free(place,name,taken):
    """A name nothing in the folder has yet: 'cat.jpg', then 'cat (2).jpg'."""
    stem,end = os.path.splitext(name)
    n,path = 1,os.path.join(place,name)
    while os.path.lexists(path) or path.lower() in taken:
        n += 1
        path = os.path.join(place,f"{stem} ({n}){end}")
    taken.add(path.lower())
    return path


def shift(paths,target=None):
    """Move files to a folder, or to the Recycle Bin. Nothing is overwritten or lost for good. Returns [(old, new)] of those that went."""
    if target:
        Path(target).mkdir(parents=True,exist_ok=True)
        taken = set()
        return carry([(p,free(str(target),os.path.basename(p),taken)) for p in paths])
    discard(paths)
    return [(p,None) for p in paths if not os.path.lexists(p)]


past = []           # what shift() did lately, newest last, so it can be undone


def back(went):
    """Undo a shift(). Files go back where they were, unless something else has that name now. Returns how many came back."""
    pairs = [(new,old) for old,new in went if new and os.path.lexists(new) and not os.path.lexists(old)]
    return len(carry(pairs))+recover([old for old,new in went if new is None and not os.path.lexists(old)])
