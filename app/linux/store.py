"""Where Linux keeps the user's folders, moving files, and its Trash."""
import datetime
import os
from pathlib import Path
import re
import shutil
import urllib.parse
import system
from bus import Bus

FOLDERS = {"Desktop":"DESKTOP","Documents":"DOCUMENTS","Downloads":"DOWNLOAD","Pictures":"PICTURES","Videos":"VIDEOS","Music":"MUSIC"}


def known(name):
    """People move these folders, and they are called something else in other languages."""
    home = Path.home()
    try:
        text = (Path(os.environ.get("XDG_CONFIG_HOME") or home/".config")/"user-dirs.dirs").read_text(encoding="utf-8")
        got = re.search(rf'^XDG_{FOLDERS[name]}_DIR="(.*)"',text,re.M)
        if got:
            where = Path(got[1].replace("$HOME",str(home)))
            if where!=home:
                return where
    except OSError:
        pass
    return home/name


def reveal(path):
    """Its folder, with the file marked where the file manager can do that."""
    try:
        bus = Bus()
        try:
            if bus.ask("org.freedesktop.FileManager1","/org/freedesktop/FileManager1","org.freedesktop.FileManager1","ShowItems","ass",[Path(path).as_uri()],""):
                return
        finally:
            bus.close()
    except OSError:
        pass
    system.start(str(Path(path).parent))


def carry(pairs):
    """Move each file to its own new place. Nothing is overwritten. Returns the pairs that went."""
    went = []
    for a,b in pairs:
        if os.path.lexists(b):
            continue
        try:
            shutil.move(a,b)
            went.append((a,b))
        except (OSError,shutil.Error):
            continue
    return went


def bin_():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"Trash"


def discard(paths):
    """To the Trash, with a note of where each came from."""
    files,notes = bin_()/"files",bin_()/"info"
    for d in (files,notes):
        d.mkdir(parents=True,exist_ok=True,mode=0o700)
    for path in paths:
        stem,end = os.path.splitext(os.path.basename(path.rstrip("/")))
        for n in range(1,10000):
            name = stem+end if n==1 else f"{stem}.{n}{end}"
            try:
                with open(notes/(name+".trashinfo"),"x",encoding="utf-8") as f:       # made first, so two programs never take the same name
                    f.write(f"[Trash Info]\nPath={urllib.parse.quote(os.path.abspath(path))}\nDeletionDate={datetime.datetime.now():%Y-%m-%dT%H:%M:%S}\n")
            except FileExistsError:
                continue
            except OSError:
                break
            try:
                if os.path.lexists(files/name):
                    raise FileExistsError
                shutil.move(path,files/name)
            except (OSError,shutil.Error):
                (notes/(name+".trashinfo")).unlink(missing_ok=True)
                if os.path.lexists(path) and os.path.lexists(files/name):
                    continue
            break


def recover(paths):
    """Back out of the Trash, to where each file was. Returns how many came."""
    found = {}
    for note in (bin_()/"info").glob("*.trashinfo"):
        try:
            text = note.read_text(encoding="utf-8")
        except OSError:
            continue
        old,when = (re.search(rf"^{k}=(.*)",text,re.M) for k in ("Path","DeletionDate"))
        file = bin_()/"files"/note.name.removesuffix(".trashinfo")
        if old and os.path.lexists(file):
            key = urllib.parse.unquote(old[1])
            if key not in found or (when and when[1]>found[key][0]):
                found[key] = when[1] if when else "",file,note
    done = 0
    for old in paths:
        hit = found.get(os.path.abspath(old))
        if not hit or os.path.lexists(old):
            continue
        try:
            Path(old).parent.mkdir(parents=True,exist_ok=True)
            shutil.move(hit[1],old)
            hit[2].unlink()
            done += 1
        except (OSError,shutil.Error):
            continue
    return done
