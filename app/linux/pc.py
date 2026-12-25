"""How the computer is doing: space, memory, what is busy and what is big. Only looks, never changes anything."""
import os
from pathlib import Path
import shutil
import time
import shortcut
from checkup import busy,folders

# Pages of the settings: what GNOME calls them, then KDE.
PAGES = {"bluetooth":"bluetooth|kcm_bluetooth","wifi":"wifi|kcm_networkmanagement","internet":"network|kcm_networkmanagement","vpn":"network|kcm_networkmanagement","display":"display|kcm_kscreen",
         "brightness":"display|kcm_kscreen","screen":"display|kcm_kscreen","night light":"display|kcm_nightlight","sound":"sound|kcm_pulseaudio","microphone":"sound|kcm_pulseaudio","notifications":"notifications|kcm_notifications",
         "battery":"power|kcm_powerdevilprofilesconfig","power":"power|kcm_powerdevilprofilesconfig","sleep":"power|kcm_powerdevilprofilesconfig","keyboard":"keyboard|kcm_keyboard",
         "language":"system|kcm_regionandlang","mouse":"mouse|kcm_mouse","touchpad":"mouse|kcm_touchpad","printers":"printers|kcm_printer_manager","background":"background|kcm_wallpaper",
         "dark mode":"background|kcm_lookandfeel","colours":"background|kcm_colors","themes":"background|kcm_lookandfeel","users":"system|kcm_users","date and time":"system|kcm_clock",
         "default apps":"applications|kcm_componentchooser","apps":"applications|","privacy":"privacy|","about":"system|kcm_about-distro","accessibility":"universal-access|kcm_access",
         "text size":"universal-access|kcm_fonts","fonts":"universal-access|kcm_fonts","startup":"applications|kcm_autostart","multitasking":"multitasking|kcm_kwin_virtualdesktops","sharing":"sharing|"}


def setting(name):
    """The address of a settings page, or of the front page when there is no such one."""
    low = " ".join(str(name or "").lower().replace("-","").replace("settings","").split())
    page = PAGES.get(low) or next((v for n,v in PAGES.items() if low and (n in low or len(low)>3 and low in n)),"")
    return "settings:"+page


def running():
    """{program: [memory, processor time so far]} for everything."""
    found,page,tick = {},os.sysconf("SC_PAGE_SIZE"),os.sysconf("SC_CLK_TCK")
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            name,rest = (d/"stat").read_text(errors="replace").split("(",1)[1].rsplit(")",1)
            parts = rest.split()
        except (OSError,IndexError):
            continue
        one = found.setdefault(name,[0,0.])
        one[0] += int(parts[21])*page
        one[1] += (int(parts[11])+int(parts[12]))/tick
    return found


def startup():
    return sorted(f.stem for f in shortcut.startup().parent.glob("*.desktop")) if shortcut.startup().parent.is_dir() else []


def drives():
    seen,out = set(),[]
    for place in ("/",str(Path.home()),*(str(p) for p in Path("/media").glob("*/*")),*(str(p) for p in Path("/run/media").glob("*/*"))):
        try:
            what,use = os.stat(place).st_dev,shutil.disk_usage(place)
        except OSError:
            continue
        if what not in seen:
            seen.add(what)
            out.append(f"Drive {place}: {use.free/1e9:.0f} GB free of {use.total/1e9:.0f} GB")
    return out


def report(pause=time.sleep):
    out = drives()
    try:
        m = {k:int(v.split()[0])*1024 for k,v in (line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())}
        out.append(f"Memory: {100-100*m['MemAvailable']/m['MemTotal']:.0f}% used of {m['MemTotal']/1e9:.0f} GB")
        out.append(f"On since the last restart: {float(Path('/proc/uptime').read_text().split()[0])/3600:.0f} hours")
        for b in Path("/sys/class/power_supply").glob("BAT*"):
            out.append(f"Battery: {(b/'capacity').read_text().strip()}%, {(b/'status').read_text().strip().lower()}")
    except (OSError,KeyError,ValueError):
        pass
    first,at = running(),time.monotonic()
    pause(.7)
    return "\n".join(out+busy(first,running(),time.monotonic()-at)+["Starts when you sign in: "+(", ".join(startup()[:25]) or "nothing")]+folders("/tmp"))
