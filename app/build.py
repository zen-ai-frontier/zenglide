"""Builds dist/Zenglide.pyzw from the files next to this one, for the system it runs on. Fetches nothing.

The files here are the app. A file of the same name in mac, linux or unix (both of them) takes the place of the Windows one there.

python build.py              the app, for a PC that has Python
python build.py --shortcut   and a Start menu entry
python build.py --portable   and what people download: a zip for Windows 10 and 11, Zenglide.app in a zip for a Mac, a tar.gz for Linux. Nothing has to be installed for them
python build.py --for linux  the first file only, for another system
"""
import hashlib
from pathlib import Path
import py_compile
import shutil
import sys
import tempfile
import zipfile
import wording

here = Path(__file__).resolve().parent
out = here/"dist"
sys.path.insert(0,str(here))
PARTS = ("agent","alarms","apps","aloud","manners","past","wake","who","answers","bar","brain","bridge","card","connection","crew","desktop","door","ears","faults","files","habits","halo","hands","hotkey","layers","store","hearing","history","ink","jobs","knowhow","lips","local","loud","mark","memory","notes","microphone",
         "overlay","panel","pc","phone","plan","pointer","projects","research","shortcut","safe","safety","sense","signs","system","spend","spoken","summon","tray","uia","updates","vault","voice","wire")
TARGET = sys.argv[sys.argv.index("--for")+1] if "--for" in sys.argv else {"win32":"windows","darwin":"mac"}.get(sys.platform,"linux")
PLACES = {"windows":(),"mac":("mac","unix"),"linux":("linux","unix")}[TARGET]


def source(name):
    """The file for this system, with its words."""
    for place in PLACES:
        if (here/place/(name+".py")).exists():
            return (here/place/(name+".py")).read_text(encoding="utf-8")
    return wording.swap((here/(name+".py")).read_text(encoding="utf-8"),TARGET)


def parts():
    """{file: text} of everything the app is made of."""
    names = {*PARTS,*(f.stem for place in PLACES for f in (here/place).glob("*.py"))}
    out = {name+".py":source(name) for name in sorted(names)}
    left = [f"{name} {line}" for name,text in out.items() if not any((here/place/name).exists() for place in PLACES) for line in wording.forgotten(text)] if PLACES else []
    if left:
        raise SystemExit("These sentences still speak of Windows. Add them to wording.py:\n"+"\n".join(left))
    return out


MAIN = """import os
import sys
try:
    if os.environ.get('ZENGLIDE_BRIDGE') or '--bridge' in sys.argv:
        import bridge
        bridge.main()
    elif os.environ.get('ZENGLIDE_EARS'):
        import local
        local.serve()
    elif os.environ.get('ZENGLIDE_SWAP'):
        import updates
        updates.swap()
    else:
        import desktop
        desktop.main()
except Exception as exc:
    if '--smoke' in sys.argv or os.environ.get('ZENGLIDE_BRIDGE') or os.environ.get('ZENGLIDE_EARS'):
        raise
    import system
    system.alert(str(exc))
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
    for name in {"windows":("sherpa-onnx-c-api.dll","onnxruntime.dll"),"mac":("libsherpa-onnx-c-api.dylib","libonnxruntime.dylib"),"linux":("libsherpa-onnx-c-api.so","libonnxruntime.so")}[TARGET]:
        new = Path(pack.locate_file("sherpa_onnx/lib/"+name))
        if not (room/name).exists() or (room/name).stat().st_size!=new.stat().st_size:     # It may be in use.
            shutil.copyfile(new,room/name)
    return True


def app():
    out.mkdir(exist_ok=True)
    shutil.copyfile(next(p for p in (here/"LICENSE",here.parent/"LICENSE") if p.exists()),out/"LICENSE")
    with zipfile.ZipFile(out/"Zenglide.pyzw","w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py",MAIN)
        for name,text in parts().items():
            z.writestr(name,text)
    if (TARGET=="windows")!=(sys.platform=="win32"):
        return None                     # Only to look at. The rest is made on the system it is for.
    engine(out/"ears")
    sys.path[:0] = [str(here/place) for place in PLACES]
    from mark import icon
    if TARGET!="windows":
        icon(512).save(out/"Zenglide.png")
        return Path(sys.executable)
    icon(256).save(out/"Zenglide.ico",sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    (out/"Zenglide.cmd").write_text(f'@echo off\nchcp 65001 >nul\nstart "" "{pythonw}" -E -P "%~dp0Zenglide.pyzw"\n',encoding="utf-8")
    return pythonw


def bundle():
    """What people on a Mac or on Linux download, put together by PyInstaller: the app with its own Python inside."""
    import subprocess
    import platform
    from updates import VERSION
    work = Path(tempfile.mkdtemp(prefix="zenglide-"))
    code = work/"code"
    with zipfile.ZipFile(out/"Zenglide.pyzw") as z:
        z.extractall(code)
    (code/"__main__.py").rename(code/"zenglide_main.py")
    if not (out/"ears").exists():
        raise SystemExit("The download needs speech on the computer: pip install --no-deps sherpa-onnx-core==2.0.4")
    (work/"READ ME.txt").write_text(MAC if TARGET=="mac" else LINUX,encoding="utf-8")
    (work/"Speech.txt").write_text(SPEECH,encoding="utf-8")
    names = [f.stem for f in code.glob("*.py") if f.stem!="zenglide_main"]
    args = [sys.executable,"-m","PyInstaller","--noconfirm","--log-level","WARN","--name","Zenglide","--windowed","--paths",str(code),"--distpath",str(work/"dist"),"--workpath",str(work/"work"),"--specpath",str(work)]
    for name in names+["PIL._tkinter_finder"]:
        args += ["--hidden-import",name]
    # Programs of the system must not see these files, so they are data and we load them ourselves.
    for file,to in ((out/"ears","ears"),(out/"Zenglide.png","."),(out/"LICENSE","licences"),(work/"Speech.txt","licences")):
        args += ["--add-data",f"{file}:{to}"]
    for name in ("unittest","pydoc_data","test","sqlite3","multiprocessing","xmlrpc","setuptools","numpy","lib2to3"):
        args += ["--exclude-module",name]
    if TARGET=="mac":
        from mark import icon
        room = work/"Zenglide.iconset"
        room.mkdir()
        for n in (16,32,128,256,512):
            icon(n).save(room/f"icon_{n}x{n}.png")
            icon(n*2).save(room/f"icon_{n}x{n}@2x.png")
        subprocess.run(["iconutil","-c","icns",str(room),"-o",str(work/"Zenglide.icns")],check=True)
        args += ["--icon",str(work/"Zenglide.icns"),"--osx-bundle-identifier","io.github.zen-ai-frontier.zenglide"]
    subprocess.run([*args,str(code/"zenglide_main.py")],check=True)
    kind = "arm64" if platform.machine().lower() in ("arm64","aarch64") else "x64"
    if TARGET=="mac":
        import plistlib
        app_ = work/"dist"/"Zenglide.app"
        facts = app_/"Contents"/"Info.plist"
        info = plistlib.loads(facts.read_bytes())
        info.update(CFBundleShortVersionString=VERSION,CFBundleVersion=VERSION,LSMinimumSystemVersion="12.0",NSHighResolutionCapable=True,
                    NSMicrophoneUsageDescription="Zenglide listens when you turn the microphone on, to do what you say.",
                    NSAppleEventsUsageDescription="Zenglide opens and arranges your apps when you ask for it.")
        facts.write_bytes(plistlib.dumps(info))
        # Changing the facts breaks PyInstaller's seal, and a Mac refuses an app with a broken one.
        subprocess.run(["codesign","--force","--deep","--sign","-",str(app_)],check=True)
        subprocess.run(["codesign","--verify","--deep","--strict",str(app_)],check=True)
        pack = out/f"Zenglide-Mac-{'Apple-silicon' if kind=='arm64' else 'Intel'}.zip"
        pack.unlink(missing_ok=True)
        room = work/"Zenglide"
        room.mkdir()
        app_.rename(room/"Zenglide.app")
        shutil.copyfile(work/"READ ME.txt",room/"READ ME.txt")
        subprocess.run(["ditto","-c","-k","--sequesterRsrc","--keepParent",str(room),str(pack)],check=True)
    else:
        room = work/"dist"/"Zenglide"
        shutil.copyfile(work/"READ ME.txt",room/"READ ME.txt")
        pack = out/f"Zenglide-Linux-{kind}.tar.gz"
        shutil.make_archive(str(pack).removesuffix(".tar.gz"),"gztar",room.parent,"Zenglide")
    (out/(pack.name+".sha256")).write_text(hashlib.sha256(pack.read_bytes()).hexdigest()+f"  {pack.name}\n",newline="\n")
    shutil.rmtree(work,ignore_errors=True)
    print(f"{pack}  {pack.stat().st_size/1e6:.1f} MB")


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


MAC = """ZENGLIDE for Mac

1. Drag Zenglide into your Applications folder and open it.
2. The first time, your Mac says it can't check who made it. Open System Settings, Privacy & Security, scroll down and choose
   Open Anyway. That is because Zenglide is not registered with Apple yet, which costs its maker money every year. Its code is
   open for anyone to read: https://github.com/zen-ai-frontier/zenglide
3. Your Mac asks for three things. Accessibility lets Zenglide click and type for you. Screen Recording lets it see your
   windows. The microphone lets it hear you. Switch them on, then quit Zenglide and open it again.
4. Follow the setup. Zenglide runs on an AI account of your own (OpenRouter, Claude, OpenAI, Gemini and others work).
5. Click the circle and talk, or type in the bar.

Control+Shift+Space   turns the microphone on from anywhere
Esc                   stops what it is doing
Control+Option+Z      hides it or brings it back

To remove it: menu, Settings, Your AI, Sign out, then menu, Quit. Then put Zenglide in the Trash, and the folder .zenglide in
your home folder too.
"""
LINUX = """ZENGLIDE for Linux

1. Unpack this folder and put it anywhere you like.
2. Open the file Zenglide in it.
3. Follow the setup. Zenglide runs on an AI account of your own (OpenRouter, Claude, OpenAI, Gemini and others work).
4. Click the circle and talk, or type in the bar.

It needs a desktop with X11 to work in your apps. Most systems now start with Wayland, which doesn't let one app click or
type in another. On the sign-in screen, the small gear often offers a session with X11 or Xorg. On Wayland Zenglide can
still talk, research and handle files.

Ctrl+Shift+Space   turns the microphone on from anywhere
Esc                stops what it is doing
Ctrl+Alt+Z         hides it or brings it back

To remove it: menu, Settings, Your AI, Sign out, then menu, Quit. Then delete this folder, and the folder .zenglide in your
home folder.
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
        portable() if TARGET=="windows" else bundle()
    if "--shortcut" in sys.argv:
        import shortcut
        shortcut.add(pythonw,f'-E -P "{out/"Zenglide.pyzw"}"',out/"Zenglide.ico")
        print("Added to the Start menu.")
