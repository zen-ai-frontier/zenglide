"""Newer versions of Zenglide. Asks GitHub once a day and sends nothing but the question. When the user says so it fetches the new
one, compares it with the checksum GitHub gives, tries it out, and only then puts it in the place of the old one.

A program can't write over itself while it runs. So the new copy does that: it waits until the old one has closed, copies itself
into its folder and starts there. If anything goes wrong on the way, the old files are put back."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import zipfile
import system

VERSION = "1.4.0"
HOST,PATH = "api.github.com","/repos/zen-ai-frontier/zenglide/releases/latest"
PAGE = "https://github.com/zen-ai-frontier/zenglide/releases/latest"
DAY = 24*3600
MOST = 400_000_000
ASIDE = ".old"
FROM = re.compile(r"(?:github\.com|(?:[\w-]+\.)*githubusercontent\.com)",re.I)        # where GitHub keeps what people download


def number(text):
    return tuple(int(x) for x in re.findall(r"\d+",str(text))[:3])


def latest():
    """What GitHub says about the newest one, {} when it isn't newer, or None when nobody answered."""
    conn = http.client.HTTPSConnection(HOST,timeout=10)
    try:
        conn.request("GET",PATH,headers={"User-Agent":"Zenglide","Accept":"application/vnd.github+json"})
        reply = conn.getresponse()
        got = json.loads(reply.read(500_000))
        if reply.status!=200 or got.get("draft") or got.get("prerelease"):
            return None
        there = str(got.get("tag_name") or "").lstrip("v")
        return got if re.fullmatch(r"\d+(?:\.\d+){0,2}",there) and number(there)>number(VERSION) else {}
    except (OSError,ValueError,AttributeError,http.client.HTTPException):
        return None
    finally:
        conn.close()


def newer():
    """The version people can get now when it is newer than this one, "" when there is none, or None when nobody answered."""
    got = latest()
    return got and str(got["tag_name"]).lstrip("v") or (None if got is None else "")


def pack():
    """The name of the download for this computer."""
    if sys.platform=="win32":
        return "Zenglide.zip"
    if sys.platform=="darwin":
        return f"Zenglide-Mac-{'Apple-silicon' if platform.machine().lower() in ('arm64','aarch64') else 'Intel'}.zip"
    return f"Zenglide-Linux-{'arm64' if platform.machine().lower() in ('arm64','aarch64') else 'x64'}.tar.gz"


def home():
    """The folder (or the app, on a Mac) that this copy lives in, when it can be replaced. None for one run from its code."""
    exe = Path(sys.executable)
    if sys.platform=="win32":
        place = exe.parent if exe.stem.lower()=="zenglide" and exe.with_name("Zenglide.pyzw").exists() else None
    elif not getattr(sys,"frozen",False):
        place = None
    elif sys.platform=="darwin":
        place = next((p for p in exe.parents if p.suffix==".app"),None)
        if place and "/AppTranslocation/" in str(place):
            place = None                # The Mac runs a hidden copy of an app that was never moved out of Downloads.
    else:
        place = exe.parent
    return place if place and os.access(place,os.W_OK) and os.access(place.parent,os.W_OK) else None


def room():
    return Path.home()/".zenglide"/"update"


def reach(url,left=5):
    """The answer behind an address, only ever from GitHub's own places."""
    at = urllib.parse.urlsplit(url)
    if at.scheme!="https" or not FROM.fullmatch(at.hostname or "") or not left:
        raise ValueError("The download is not where it should be")
    conn = http.client.HTTPSConnection(at.hostname,timeout=30)
    conn.request("GET",at.path+("?"+at.query if at.query else ""),headers={"User-Agent":"Zenglide"})
    reply = conn.getresponse()
    if reply.status in (301,302,303,307,308):
        there = urllib.parse.urljoin(url,reply.getheader("Location") or "")
        conn.close()
        return reach(there,left-1)
    if reply.status!=200:
        conn.close()
        raise ValueError("GitHub didn't give the download")
    return conn,reply


def fetch(got,share=lambda part:None,stop=lambda:False):
    """The new version, checked and unpacked in a place of its own. Raises ValueError with what to tell the user."""
    one = next((x for x in got.get("assets") or [] if x.get("name")==pack()),None)
    if not one:
        raise ValueError("There is no download of it for this computer yet")
    good = str(one.get("digest") or "")
    good = good[7:].lower() if good.startswith("sha256:") else ""
    if not good:
        note = next((x for x in got["assets"] if x.get("name")==pack()+".sha256"),None)
        if note:
            conn,reply = reach(note["browser_download_url"])
            good = reply.read(500).decode("ascii","replace").split()[0].lower()
            conn.close()
    if not re.fullmatch(r"[0-9a-f]{64}",good):
        raise ValueError("It came without a checksum, so I left it alone")
    size = int(one.get("size") or 0)
    if not 0<size<MOST:
        raise ValueError("The download has a strange size, so I left it alone")
    shutil.rmtree(room(),ignore_errors=True)
    room().mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(room()).free<size*8:
        raise ValueError("There isn't enough free space for it")
    file,sum_,have = room()/pack(),hashlib.sha256(),0
    conn,reply = reach(one["browser_download_url"])
    try:
        with file.open("wb") as out:
            while piece := reply.read(262_144):
                have += len(piece)
                if have>size or stop():
                    break
                sum_.update(piece)
                out.write(piece)
                share(have/size)
    finally:
        conn.close()
    if have!=size or sum_.hexdigest()!=good:
        file.unlink(missing_ok=True)
        raise ValueError("The download didn't arrive whole, so I left it alone")
    return unpack(file,room()/"new")


def unpack(file,to):
    """Nothing in it may land outside its own folder."""
    if sys.platform=="darwin":
        subprocess.run(["ditto","-x","-k",str(file),str(to)],check=True)
    elif file.suffix==".zip":
        with zipfile.ZipFile(file) as z:
            if any(x.startswith(("/","\\")) or ":" in x or ".." in Path(x).parts for x in z.namelist()):
                raise ValueError("The download is not what it should be")
            z.extractall(to)
    else:
        with tarfile.open(file) as t:
            t.extractall(to,filter="data")
    file.unlink(missing_ok=True)
    found = to/"Zenglide"/"Zenglide.app" if sys.platform=="darwin" else to/"Zenglide"
    if not program(found).exists():
        raise ValueError("The download is not what it should be")
    return found


def program(place):
    return place/("Contents/MacOS/Zenglide" if sys.platform=="darwin" else "Zenglide.exe" if sys.platform=="win32" else "Zenglide")


def clean(**more):
    """The surroundings of this program, without what it set for itself."""
    out = {k:v for k,v in os.environ.items() if not k.startswith(("ZENGLIDE_","TCL_LIBRARY","TK_LIBRARY","_PYI","_MEI"))}
    return {**out,**more}


def works(place):
    """Whether the new one opens on this computer, with a user folder of its own so that it touches nothing."""
    with tempfile.TemporaryDirectory(prefix="zenglide-",ignore_cleanup_errors=True) as spare:
        try:
            return subprocess.run([str(program(place)),*([] if sys.platform=="win32" else ["--smoke"])],env=clean(ZENGLIDE_SMOKE="1",USERPROFILE=spare,HOME=spare if sys.platform=="linux" else os.environ.get("HOME","")),
                                  timeout=90,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        except (OSError,subprocess.SubprocessError):
            return False


def leave_to(place):
    """Let the new copy take over. This one has to close right after."""
    flags = {"creationflags":0x00000208} if sys.platform=="win32" else {"start_new_session":True}      # on its own, so it outlives this one
    subprocess.Popen([str(program(place))],env=clean(ZENGLIDE_SWAP=json.dumps([str(home()),os.getpid()])),cwd=str(room()),close_fds=True,
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)


def swap():
    """Runs in the new copy: takes the place of the old one, or leaves everything as it was."""
    old,process = json.loads(os.environ.pop("ZENGLIDE_SWAP"))
    old,mine = Path(old),next(p for p in Path(sys.executable).parents if p.name in ("Zenglide","Zenglide.app") and p.parent!=p)
    done = "failed"
    if system.gone(int(process),40):
        done = "done" if put(mine,old) else "failed"
    (room()/"result.txt").write_text(done,encoding="utf-8")
    subprocess.Popen([str(program(old))],env=clean(),cwd=str(old.parent),close_fds=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     **({"creationflags":0x00000208} if sys.platform=="win32" else {"start_new_session":True}))


busy = False                            # one at a time
share = 0.                              # how much of it has arrived


def install(say):
    """Get the newest one and make it ready. Returns its folder, or None after saying what is wrong."""
    global busy,share
    if busy:
        return None
    busy,share = True,0.
    try:
        got = latest()
        if not got:
            say("GitHub can't be reached right now. Try again in a while." if got is None else "This is the newest Zenglide already.")
            return None
        def part(x):
            global share
            share = x
        place = fetch(got,part)
        if not works(place):
            raise ValueError("The new version didn't open on this computer, so I kept this one")
        return place
    except (OSError,ValueError,KeyError,TypeError,IndexError,http.client.HTTPException,subprocess.SubprocessError,zipfile.BadZipFile,tarfile.TarError) as exc:
        shutil.rmtree(room(),ignore_errors=True)
        say((str(exc) if type(exc) is ValueError else "The update couldn't be fetched")+". Nothing was changed.")
        return None
    finally:
        busy = False


def put(new,old,tries=40):
    """Move the old one aside, copy the new one in, and undo that if it doesn't work."""
    return change(new,old,tries) if sys.platform=="win32" else replace(new,old,tries)


def patient(job,tries):
    """A virus scanner or a backup may have a file open for a moment."""
    for n in range(tries):
        try:
            return job()
        except OSError:
            if n==tries-1:
                raise
            time.sleep(.25)


def change(new,old,tries):
    """Windows won't move a folder that anything in it runs from, such as Zenglide's helper for the Claude app. It does let every file be moved."""
    aside,moved,added = old/ASIDE,[],[]
    shutil.rmtree(aside,ignore_errors=True)
    try:
        for file in sorted(x for x in new.rglob("*") if x.is_file()):
            name = file.relative_to(new)
            to = old/name
            if to.exists():
                spare = aside/str(time.time_ns())/name
                spare.parent.mkdir(parents=True,exist_ok=True)
                patient(lambda:to.rename(spare),tries)
                moved.append((spare,to))
            to.parent.mkdir(parents=True,exist_ok=True)
            added.append(to)
            patient(lambda:shutil.copy2(file,to),tries)
    except OSError:
        for to in added:
            to.unlink(missing_ok=True)
        for spare,to in reversed(moved):
            spare.replace(to)
        shutil.rmtree(aside,ignore_errors=True)
        return False
    shutil.rmtree(aside,ignore_errors=True)         # What still runs stays there until the next start.
    return True


def replace(new,old,tries):
    aside = old.with_name(old.name+".old")
    try:
        if aside.exists():
            shutil.rmtree(aside)
        patient(lambda:old.rename(aside),tries)
    except OSError:
        return False
    try:
        shutil.copytree(new,old,symlinks=True)
        for name in keep(aside,new):    # What the user put in that folder themselves.
            (shutil.copytree if (aside/name).is_dir() else shutil.copy2)(aside/name,old/name)
    except OSError:
        shutil.rmtree(old,ignore_errors=True)
        aside.rename(old)
        return False
    shutil.rmtree(aside,ignore_errors=True)
    return True


def keep(old,new):
    return [] if sys.platform=="darwin" else [x.name for x in old.iterdir() if not (new/x.name).exists() and x.name!="_internal" and not re.fullmatch(r".*\.so[.\d]*",x.name)]


def told():
    """How the last update went, once: "done", "failed" or "". Clears up after it."""
    if home() and (home()/ASIDE).exists():
        shutil.rmtree(home()/ASIDE,ignore_errors=True)
    try:
        file = room()/"result.txt"
        text = file.read_text(encoding="utf-8")
    except OSError:
        return ""
    for _ in range(20):                 # The copy that did it may be closing just now.
        try:
            shutil.rmtree(room())
            break
        except OSError:
            time.sleep(.3)
    return text if text in ("done","failed") else ""
