"""Where a Mac keeps the user's folders, moving files, and its Trash."""
import os
from pathlib import Path
import shutil
import subprocess
from Foundation import NSFileManager,NSURL

PLACES = {"Desktop":"Desktop","Documents":"Documents","Downloads":"Downloads","Pictures":"Pictures","Videos":"Movies","Music":"Music"}
gone = {}                       # {where it was: where it lies in the Trash}, for undo


def known(name):
    """These have the same names on every Mac. Finder only shows them in the user's language."""
    return Path.home()/PLACES[name]


def reveal(path):
    subprocess.run(["open","-R","--",str(path)],capture_output=True,timeout=15)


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


def discard(paths):
    """To the Trash."""
    for path in paths:
        ok,where,_ = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(path),None,None)
        if ok and where is not None:
            gone[path] = str(where.path())


def recover(paths):
    """Back out of the Trash, to where each file was. Returns how many came."""
    done = 0
    for old in paths:
        file = gone.get(old)
        if not file or not os.path.lexists(file) or os.path.lexists(old):
            continue
        try:
            Path(old).parent.mkdir(parents=True,exist_ok=True)
            shutil.move(file,old)
            del gone[old]
            done += 1
        except (OSError,shutil.Error):
            continue
    return done
