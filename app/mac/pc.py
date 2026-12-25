"""How the Mac is doing: space, memory, what is busy and what is big. Only looks, never changes anything."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from checkup import busy,folders

S = "x-apple.systempreferences:com.apple."
PRIVACY = "settings.PrivacySecurity.extension?Privacy"
PAGES = {"bluetooth":"BluetoothSettings","wifi":"wifi-settings-extension","internet":"Network-Settings.extension","vpn":"NetworkExtensionSettingsUI.NESettingsUIExtension","hotspot":"Sharing-Settings.extension",
         "display":"Displays-Settings.extension","brightness":"Displays-Settings.extension","screen":"Displays-Settings.extension","night light":"Displays-Settings.extension","sound":"Sound-Settings.extension",
         "microphone":PRIVACY+"_Microphone","camera":PRIVACY+"_Camera","location":PRIVACY+"_LocationServices","accessibility":"Accessibility-Settings.extension","notifications":"Notifications-Settings.extension",
         "focus":"Focus-Settings.extension","battery":"Battery-Settings.extension","power":"Battery-Settings.extension","sleep":"Lock-Screen-Settings.extension","storage":"settings.Storage","startup":"LoginItems-Settings.extension",
         "update":"Software-Update-Settings.extension","date and time":"Date-Time-Settings.extension","language":"Localization-Settings.extension","keyboard":"Keyboard-Settings.extension",
         "mouse":"Mouse-Settings.extension","touchpad":"Trackpad-Settings.extension","trackpad":"Trackpad-Settings.extension","printers":"Print-Scan-Settings.extension","background":"Wallpaper-Settings.extension",
         "colours":"Appearance-Settings.extension","dark mode":"Appearance-Settings.extension","themes":"Appearance-Settings.extension","lock screen":"Lock-Screen-Settings.extension","dock":"Desktop-Settings.extension",
         "multitasking":"Desktop-Settings.extension","default apps":"Desktop-Settings.extension","text size":"Accessibility-Settings.extension","privacy":"settings.PrivacySecurity.extension","about":"SystemProfiler.AboutExtension",
         "users":"Users-Groups-Settings.extension","sharing":"Sharing-Settings.extension"}


def setting(name):
    """The address of a settings page, or of the front page when there is no such one."""
    low = " ".join(str(name or "").lower().replace("-","").replace("settings","").split())
    page = PAGES.get(low) or next((v for n,v in PAGES.items() if low and (n in low or len(low)>3 and low in n)),"")
    return S+page if page else "x-apple.systempreferences:"


def tell(*args):
    try:
        return subprocess.run(args,capture_output=True,text=True,timeout=8).stdout
    except (OSError,subprocess.SubprocessError):
        return ""


def running():
    """{program: [memory, processor time so far]} for everything."""
    found = {}
    for line in tell("ps","-axo","rss=,time=,comm=").splitlines():
        m = re.match(r"\s*(\d+)\s+([\d:.]+)\s+(.+)",line)
        if not m:
            continue
        app = re.search(r"/([^/]+)\.app/",m[3])
        one = found.setdefault(app[1] if app else os.path.basename(m[3]),[0,0.])
        one[0] += int(m[1])*1024
        one[1] += sum(float(v)*60**i for i,v in enumerate(reversed(m[2].split(":"))))
    return found


def report(pause=time.sleep):
    use = shutil.disk_usage(Path.home())
    out = [f"Disk: {use.free/1e9:.0f} GB free of {use.total/1e9:.0f} GB"]
    for place in Path("/Volumes").iterdir():
        if not place.is_symlink():
            try:
                u = shutil.disk_usage(place)
                out.append(f"Drive {place.name}: {u.free/1e9:.0f} GB free of {u.total/1e9:.0f} GB")
            except OSError:
                pass
    m = re.search(r"free percentage: (\d+)%",tell("memory_pressure","-Q"))
    out.append(f"Memory: {os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')/2**30:.0f} GB"+(f", {m[1]}% of it free or easy to free" if m else ""))
    b = re.search(r"(\d+)%; ([^;]+)",tell("pmset","-g","batt"))
    if b:
        out.append(f"Battery: {b[1]}%, {b[2]}")
    up = re.search(r"sec = (\d+)",tell("sysctl","-n","kern.boottime"))
    if up:
        out.append(f"On since the last restart: {(time.time()-int(up[1]))/3600:.0f} hours")
    first,at = running(),time.monotonic()
    pause(.7)
    starts = sorted({p.stem for d in (Path.home()/"Library/LaunchAgents",Path("/Library/LaunchAgents")) if d.is_dir() for p in d.glob("*.plist")})
    return "\n".join(out+busy(first,running(),time.monotonic()-at)+["Opens or runs from login: "+(", ".join(starts[:25]) or "nothing listed")]+folders(tempfile.gettempdir()))
