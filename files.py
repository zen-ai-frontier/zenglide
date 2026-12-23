"""Finding, opening and reading the user's own files. Only in their normal folders, never system or hidden ones."""
import ctypes as c
import os
from pathlib import Path
import re
import struct
import time
import zipfile
from xml.etree import ElementTree

FOLDERS = ("Desktop","Documents","Downloads","Pictures","Videos","Music")
SKIP = {"node_modules","__pycache__","venv","site-packages","appdata","$recycle.bin"}
RUNS = {".exe",".msi",".bat",".cmd",".ps1",".vbs",".js",".jse",".wsf",".scr",".com",".pif",".reg",".hta",".lnk",".url",".jar",".msix",
        ".appx",".appinstaller",".cpl",".dll",".py",".pyw",".pyz",".pyzw",".sh",".msc",".iso",".img",".vhd",".application",".gadget",".scf",".chm"}
TEXT = {".txt",".md",".csv",".json",".log",".xml",".html",".htm",".yaml",".yml",".ini",".tex",".rtf",".srt",".css",".sql"}
SECRET = re.compile(r"password|passwd|secret|credential|private.?key|\.env|\.pem|\.kdbx|\.key$|seed.?phrase|recovery.?(?:code|key)",re.I)


KNOWN = {"Desktop":"B4BFCC3A-DB2C-424C-B029-7FE99A87C641","Documents":"FDD39AD0-238F-46AF-ADB4-6C85480369C7",
         "Downloads":"374DE290-123F-4565-9164-39C4925E467B","Pictures":"33E28130-4E1E-4676-835A-98395C3BC3BB",
         "Videos":"18989B1D-99B5-455B-841C-AB7C74E4DDFC","Music":"4BD8D571-6D19-48D3-BE97-422220080E43"}


def known(name):
    """Where Windows keeps this folder. People move them to other drives, and OneDrive renames them in other languages."""
    code,where = (c.c_byte*16)(),c.c_wchar_p()
    try:
        c.oledll.ole32.CLSIDFromString("{"+KNOWN[name]+"}",c.byref(code))
        c.oledll.shell32.SHGetKnownFolderPath(c.byref(code),0,None,c.byref(where))
        return Path(where.value)
    except OSError:
        return Path.home()/name
    finally:
        c.windll.ole32.CoTaskMemFree(where)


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
    if Path(path).suffix.lower() in RUNS:
        reveal(path)
        return False
    if c.windll.shell32.ShellExecuteW(None,"open",path,None,None,1)<=32:
        raise RuntimeError("Windows could not open that file")
    return True


def reveal(path):
    c.windll.shell32.ShellExecuteW(None,"open","explorer.exe",f'/select,"{path}"',None,1)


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
         "installer":{".exe",".msi",".msix"}}


class Operation(c.Structure):
    _fields_ = [("window",c.c_void_p),("what",c.c_uint),("source",c.c_wchar_p),("target",c.c_wchar_p),("flags",c.c_ushort),
                ("stopped",c.c_int),("names",c.c_void_p),("title",c.c_wchar_p)]


def folder(name):
    """One of the user's folders, by its everyday name or its full path. Never anywhere else on the PC."""
    name = str(name or "Downloads").strip()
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
                if until and info.st_file_attributes&0x401000:
                    continue                             # weighing: kept only online, so it takes no space here
                if info.st_file_attributes&0x406:        # hidden, system, or a link to somewhere else
                    continue
                if e.is_dir(follow_symlinks=False):
                    if deep:
                        waiting.append(Path(e.path))
                elif (not has or any(h in low for h in has)) and (not ends or os.path.splitext(low)[1] in ends) and info.st_mtime<=limit:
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


def carry(pairs):
    """Move each file to its own new place. Nothing is overwritten. Returns the pairs that went."""
    api = c.WinDLL("shell32").SHFileOperationW
    api.argtypes = [c.POINTER(Operation)]
    for i in range(0,len(pairs),200):
        some = pairs[i:i+200]
        job = Operation(what=1,source="\0".join(a for a,_ in some)+"\0",target="\0".join(b for _,b in some)+"\0",flags=0x1|0x40|0x10|0x8|0x400|0x4|0x200)
        api(c.byref(job))
    return [(a,b) for a,b in pairs if not os.path.lexists(a) and os.path.lexists(b)]


def shift(paths,target=None):
    """Move files to a folder, or to the Recycle Bin. Nothing is overwritten or lost for good. Returns [(old, new)] of those that went."""
    if target:
        Path(target).mkdir(parents=True,exist_ok=True)
        taken = set()
        return carry([(p,free(str(target),os.path.basename(p),taken)) for p in paths])
    api = c.WinDLL("shell32").SHFileOperationW
    api.argtypes = [c.POINTER(Operation)]
    for i in range(0,len(paths),200):
        # Undo kept, no questions. 0x4000 asks first if a file is too big for the bin.
        job = Operation(what=3,source="\0".join(paths[i:i+200])+"\0",flags=0x40|0x10|0x400|0x4|0x4000)
        api(c.byref(job))
    return [(p,None) for p in paths if not os.path.lexists(p)]


def binned(drive):
    """{old path: (when, note, file)} of what lies in this user's Recycle Bin on a drive, the newest of each."""
    found = {}
    try:
        rooms = [e.path for e in os.scandir(drive+"\\$Recycle.Bin") if e.is_dir()]
    except OSError:
        return found
    for room in rooms:
        try:
            notes = [e.path for e in os.scandir(room) if e.name.startswith("$I")]
        except OSError:
            continue            # another person's
        for note in notes:
            try:
                raw = Path(note).read_bytes()
                kind,_,when = struct.unpack_from("<qqq",raw)
                old = raw[28 if kind==2 else 24:].decode("utf-16le").split("\0")[0]
            except (OSError,ValueError,struct.error):
                continue
            file = os.path.join(room,"$R"+os.path.basename(note)[2:])
            if os.path.lexists(file) and when>found.get(old.lower(),(0,))[0]:
                found[old.lower()] = when,note,file
    return found


past = []           # what shift() did lately, newest last, so it can be undone


def back(went):
    """Undo a shift(). Files go back where they were, unless something else has that name now. Returns how many came back."""
    pairs,notes,bins = [],{},{}
    for old,new in went:
        if os.path.lexists(old):
            continue
        if new is None:
            drive = os.path.splitdrive(old)[0]
            if drive not in bins:
                bins[drive] = binned(drive)
            hit = bins[drive].get(old.lower())
            if not hit:
                continue
            new = hit[2]
            notes[new] = hit[1]
        if os.path.lexists(new):
            pairs.append((new,old))
    if notes:
        done = []
        for new,old in pairs:
            try:
                Path(old).parent.mkdir(parents=True,exist_ok=True)
                os.rename(new,old)
                os.unlink(notes[new])
                c.windll.shell32.SHChangeNotify(0x2,0x5,c.c_wchar_p(old),None)
                done.append(old)
            except OSError:
                continue
        return len(done)
    return len(carry(pairs))
