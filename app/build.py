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
PARTS = ("agent","aloud","manners","past","wake","who","answers","bar","brain","bridge","card","connection","desktop","door","ears","faults","files","habits","halo","hands","hearing","history","ink","lips","local","mark","memory","notes","microphone",
         "overlay","panel","pc","plan","pointer","research","shortcut","safe","safety","sense","spend","spoken","summon","tray","uia","updates","vault","voice","wire")
MAIN = """import os
import sys
try:
    if os.environ.get('ZENGLIDE_BRIDGE') or '--bridge' in sys.argv:
        import bridge
        bridge.main()
    elif os.environ.get('ZENGLIDE_EARS'):
        import local
        local.serve()
    else:
        import desktop
        desktop.main()
except Exception as exc:
    if '--smoke' in sys.argv or os.environ.get('ZENGLIDE_BRIDGE') or os.environ.get('ZENGLIDE_EARS'):
        raise
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,str(exc),'Zenglide',16)
"""


def engine(room):
    """What runs the speech model on the PC. Two files from the sherpa-onnx-core package, when that is installed."""
    from importlib import metadata
    try:
        pack = metadata.distribution("sherpa-onnx-core")
    except metadata.PackageNotFoundError:
        return False
    if pack.version!="2.0.4":
        raise SystemExit("Speech on the PC needs sherpa-onnx-core 2.0.4")
    room.mkdir(exist_ok=True)
    for name in ("sherpa-onnx-c-api.dll","onnxruntime.dll"):
        new = Path(pack.locate_file("sherpa_onnx/lib/"+name))
        if not (room/name).exists() or (room/name).stat().st_size!=new.stat().st_size:     # It may be in use.
            shutil.copyfile(new,room/name)
    return True


def app():
    out.mkdir(exist_ok=True)
    shutil.copyfile(next(p for p in (here/"LICENSE",here.parent/"LICENSE") if p.exists()),out/"LICENSE")
    with zipfile.ZipFile(out/"Zenglide.pyzw","w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py",MAIN)
        for name in PARTS:
            z.write(here/(name+".py"),name+".py")
    engine(out/"ears")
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
SPEECH = """Speech on your PC

The program that runs it is sherpa-onnx 2.0.4, https://github.com/k2-fsa/sherpa-onnx, Apache License 2.0
(https://www.apache.org/licenses/LICENSE-2.0), with ONNX Runtime, https://github.com/microsoft/onnxruntime, MIT License,
Copyright (c) Microsoft Corporation.

The model is not in this folder. Zenglide fetches it when you choose it: Parakeet TDT 0.6B v3 by NVIDIA,
https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3, made smaller for sherpa-onnx, under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/).
"""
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
    if not (out/"ears").exists():
        raise SystemExit("The download needs speech on the PC: pip install --no-deps sherpa-onnx-core==2.0.4")
    shutil.copytree(out/"ears",room/"ears")
    (room/"READ ME.txt").write_text(READ,encoding="utf-8")
    (room/"licences").mkdir()
    shutil.copyfile(out/"LICENSE",room/"licences"/"Zenglide.txt")
    shutil.copyfile(base/"LICENSE.txt",room/"licences"/"Python.txt")
    for file in pil.parent.glob("[Pp]illow-*.dist-info/**/LICENSE*"):
        if file.is_file():
            shutil.copyfile(file,room/"licences"/"Pillow.txt")
    (room/"licences"/"Speech.txt").write_text(SPEECH,encoding="utf-8")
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
