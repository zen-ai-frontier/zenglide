"""Where Windows keeps the user's folders, moving files the way Explorer does, and its Recycle Bin."""
import ctypes as c
import os
from pathlib import Path
import struct
import system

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


def reveal(path):
    system.start("explorer.exe",f'/select,"{path}"')


class Operation(c.Structure):
    _fields_ = [("window",c.c_void_p),("what",c.c_uint),("source",c.c_wchar_p),("target",c.c_wchar_p),("flags",c.c_ushort),
                ("stopped",c.c_int),("names",c.c_void_p),("title",c.c_wchar_p)]


def carry(pairs):
    """Move each file to its own new place. Nothing is overwritten. Returns the pairs that went."""
    api = c.WinDLL("shell32").SHFileOperationW
    api.argtypes = [c.POINTER(Operation)]
    for i in range(0,len(pairs),200):
        some = pairs[i:i+200]
        job = Operation(what=1,source="\0".join(a for a,_ in some)+"\0",target="\0".join(b for _,b in some)+"\0",flags=0x1|0x40|0x10|0x8|0x400|0x4|0x200)
        api(c.byref(job))
    return [(a,b) for a,b in pairs if not os.path.lexists(a) and os.path.lexists(b)]


def discard(paths):
    """To the Recycle Bin."""
    api = c.WinDLL("shell32").SHFileOperationW
    api.argtypes = [c.POINTER(Operation)]
    for i in range(0,len(paths),200):
        # Undo kept, no questions. 0x4000 asks first if a file is too big for the bin.
        job = Operation(what=3,source="\0".join(paths[i:i+200])+"\0",flags=0x40|0x10|0x400|0x4|0x4000)
        api(c.byref(job))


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


def recover(paths):
    """Back out of the bin, to where each file was. Returns how many came."""
    bins,done = {},0
    for old in paths:
        drive = os.path.splitdrive(old)[0]
        if drive not in bins:
            bins[drive] = binned(drive)
        hit = bins[drive].get(old.lower())
        if not hit:
            continue
        try:
            Path(old).parent.mkdir(parents=True,exist_ok=True)
            os.rename(hit[2],old)
            os.unlink(hit[1])
            c.windll.shell32.SHChangeNotify(0x2,0x5,c.c_wchar_p(old),None)
            done += 1
        except OSError:
            continue
    return done
