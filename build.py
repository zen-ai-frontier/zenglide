"""Builds dist/Zenglide.pyzw from the files next to this one. Fetches nothing.

python build.py              the app, for a PC that has Python
python build.py --shortcut   and a Start menu entry
python build.py --portable   and dist/Zenglide.zip, which runs on any 64-bit Windows 10 or 11 with nothing installed
"""
import hashlib
from pathlib import Path
import py_compile
import shutil
import sys
import tempfile
import zipfile

here = Path(__file__).resolve().parent
out = here/"dist"
sys.path.insert(0,str(here))
PARTS = ("agent","aloud","answers","bar","brain","bridge","card","connection","desktop","door","ears","faults","files","habits","halo","hands","history","ink","mark","memory","notes","microphone",
         "overlay","panel","pc","plan","pointer","research","shortcut","safe","safety","sense","spend","spoken","summon","uia","updates","vault","voice","wire")
MAIN = """import os
import sys
try:
    if os.environ.get('ZENGLIDE_BRIDGE') or '--bridge' in sys.argv:
        import bridge
        bridge.main()
    else:
        import desktop
        desktop.main()
except Exception as exc:
    if '--smoke' in sys.argv or os.environ.get('ZENGLIDE_BRIDGE'):
        raise
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,str(exc),'Zenglide',16)
"""


def app():
    out.mkdir(exist_ok=True)
    shutil.copyfile(here/"LICENSE",out/"LICENSE")
    with zipfile.ZipFile(out/"Zenglide.pyzw","w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py",MAIN)
        for name in PARTS:
            z.write(here/(name+".py"),name+".py")
    from mark import icon
    icon(256).save(out/"Zenglide.ico",sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    (out/"Zenglide.cmd").write_text(f'@echo off\nchcp 65001 >nul\nstart "" "{pythonw}" -E -P "%~dp0Zenglide.pyzw"\n',encoding="utf-8")
    return pythonw


# What the app never touches, so a friend's download stays small.
SKIP = {"site-packages","unittest","test","tests","idlelib","turtledemo","ensurepip","lib2to3","pydoc_data","__pycache__","distutils","venv","msilib",
        "sqlite3","dbm","curses","wsgiref","xmlrpc","multiprocessing","asyncio"}
DLLS = ("_bz2","_ctypes","_decimal","_elementtree","_hashlib","_lzma","_queue","_socket","_ssl","_tkinter","_uuid","_wmi","pyexpat","select",
        "unicodedata","winsound")
READ = """ZENGLIDE

1. Unzip this folder and put it anywhere you like.
2. Open Zenglide.exe
3. Follow the setup. It takes about a minute. Zenglide runs on an AI account of your own (OpenRouter, Claude, OpenAI, Gemini
   and others work), so a few dollars of credit there is what it needs.
4. Click the circle and talk, or type in the bar.

Ctrl+Shift+Space   turns the microphone on from anywhere
Esc                stops what it is doing
Ctrl+Alt+Z         hides it or brings it back

You choose in Settings when it asks before it acts.
While the microphone is on, what it hears is sent to be turned into text. Click the circle again to turn it off.

To remove it: menu, Settings, Your AI, Sign out, then menu, Quit. Then delete this folder, and Zenglide in the Start menu if you added it.
The only other things are what you asked it to remember, what it cost and a short list of errors, in the folder .zenglide in your user folder. Delete that too.

Zenglide.exe is the ordinary signed Python program with a new name. The code it runs is in Zenglide.pyzw, which opens like a zip.
"""


def portable():
    """A folder that holds its own Python. Copied from the Python that runs this, so nothing is downloaded."""
    base = Path(sys.base_prefix)
    if sys.maxsize<2**32:
        raise SystemExit("Needs 64-bit Python")
    # Put together away from the project, because OneDrive and virus scanners hold on to files that come and go.
    with tempfile.TemporaryDirectory(prefix="zenglide-") as work:
        assemble(base,Path(work)/"Zenglide",Path(work)/"one.pyc")


def assemble(base,room,made):
    room.mkdir()
    tag = f"python{sys.version_info[0]}{sys.version_info[1]}"
    shutil.copyfile(base/"pythonw.exe",room/"Zenglide.exe")
    for name in (tag+".dll","python3.dll","vcruntime140.dll","vcruntime140_1.dll"):
        shutil.copyfile(base/name,room/name)
    for file in (base/"DLLs").iterdir():
        if file.stem in DLLS or file.suffix==".dll" and not file.stem.startswith("sqlite"):
            shutil.copyfile(file,room/file.name)
    with zipfile.ZipFile(room/(tag+".zip"),"w",zipfile.ZIP_DEFLATED) as z:
        for file in sorted((base/"Lib").rglob("*.py")):
            name = file.relative_to(base/"Lib")
            if not SKIP&set(name.parts[:-1]) and name.stem not in SKIP:
                py_compile.compile(str(file),cfile=str(made),dfile=str(name),doraise=True,optimize=0,
                                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                z.write(made,name.with_suffix(".pyc"))
    for name in ("tcl8","tcl8.6","tk8.6"):
        shutil.copytree(base/"tcl"/name,room/"tcl"/name,ignore=shutil.ignore_patterns("demos","tzdata","msgs","images"))
    import PIL
    pil = Path(PIL.__file__).parent
    shutil.copytree(pil,room/"PIL",ignore=shutil.ignore_patterns("__pycache__","*.pyi","_avif*","_webp*","_imagingcms*","py.typed"))
    # Python reads this list instead of the registry or any other Python on the PC.
    (room/(tag+"._pth")).write_text(f"{tag}.zip\n.\nZenglide.pyzw\nimport site\n")
    (room/"sitecustomize.py").write_text('''"""Started by Zenglide.exe. Runs the app in place of an empty Python."""
import os
import sys
folder = os.path.dirname(sys.executable)
os.environ["TCL_LIBRARY"] = os.path.join(folder,"tcl","tcl8.6")
os.environ["TK_LIBRARY"] = os.path.join(folder,"tcl","tk8.6")
app = os.path.join(folder,"Zenglide.pyzw")
sys.argv = [app]+(["--smoke"] if os.environ.get("ZENGLIDE_SMOKE") else [])      # Python has not set this yet.
code = 1
try:
    import runpy
    runpy.run_path(app,run_name="__main__")
    code = 0
finally:
    os._exit(code)
''')
    shutil.copyfile(out/"Zenglide.pyzw",room/"Zenglide.pyzw")
    shutil.copyfile(out/"Zenglide.ico",room/"Zenglide.ico")
    (room/"READ ME.txt").write_text(READ,encoding="utf-8")
    (room/"licences").mkdir()
    shutil.copyfile(out/"LICENSE",room/"licences"/"Zenglide.txt")
    shutil.copyfile(base/"LICENSE.txt",room/"licences"/"Python.txt")
    for file in pil.parent.glob("[Pp]illow-*.dist-info/**/LICENSE*"):
        if file.is_file():
            shutil.copyfile(file,room/"licences"/"Pillow.txt")
    for name in ("tcl8.6","tk8.6"):
        for file in (base/"tcl"/name).glob("license.terms"):
            shutil.copyfile(file,room/"licences"/(name+".txt"))
    pack = out/"Zenglide.zip"
    pack.unlink(missing_ok=True)
    with zipfile.ZipFile(pack,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for file in sorted(room.rglob("*")):
            if file.is_file():
                z.write(file,Path("Zenglide")/file.relative_to(room))
    # For anyone who wants to check that their download is the same file.
    (out/"Zenglide.zip.sha256").write_text(hashlib.sha256(pack.read_bytes()).hexdigest()+"  Zenglide.zip\n",newline="\n")
    print(f"{pack}  {pack.stat().st_size/1e6:.1f} MB")


if __name__=="__main__":
    pythonw = app()
    if "--portable" in sys.argv:
        portable()
    if "--shortcut" in sys.argv:
        import shortcut
        shortcut.add(pythonw,f'-E -P "{out/"Zenglide.pyzw"}"',out/"Zenglide.ico")
        print("Added to the Start menu.")
