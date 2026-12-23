"""How the PC is doing: space, memory, what is busy and what is big. Only looks, never changes anything."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import string
import time
import winreg
import files

k = c.WinDLL("kernel32",use_last_error=True)
p = c.WinDLL("psapi")
k.OpenProcess.restype = w.HANDLE
k.CloseHandle.argtypes = [w.HANDLE]
k.QueryFullProcessImageNameW.argtypes = [w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
k.GetProcessTimes.argtypes = [w.HANDLE]+[c.POINTER(c.c_ulonglong)]*4
p.GetProcessMemoryInfo.argtypes = [w.HANDLE,c.c_void_p,w.DWORD]
k.GetTickCount64.restype = c.c_ulonglong
k.GetDriveTypeW.argtypes = [w.LPCWSTR]

# Windows Settings pages, by the words people use for them.
PAGES = {"bluetooth":"bluetooth","wifi":"network-wifi","internet":"network-status","vpn":"network-vpn","hotspot":"network-mobilehotspot",
         "airplane mode":"network-airplanemode","display":"display","brightness":"display","night light":"nightlight","sound":"sound",
         "microphone":"privacy-microphone","camera":"privacy-webcam","notifications":"notifications","focus":"quiethours","battery":"batterysaver",
         "power":"powersleep","sleep":"powersleep","storage":"storagesense","apps":"appsfeatures","uninstall":"appsfeatures",
         "default apps":"defaultapps","startup":"startupapps","update":"windowsupdate","date and time":"dateandtime","language":"regionlanguage",
         "keyboard":"typing","mouse":"mousetouchpad","touchpad":"devices-touchpad","printers":"printers","background":"personalization-background",
         "colours":"personalization-colors","dark mode":"personalization-colors","lock screen":"lockscreen","taskbar":"taskbar","themes":"themes",
         "text size":"easeofaccess-display","magnifier":"easeofaccess-magnifier","privacy":"privacy","about":"about","recovery":"recovery",
         "clipboard":"clipboard","screen":"display","multitasking":"multitasking","fonts":"fonts","location":"privacy-location"}


class Memory(c.Structure):
    _fields_ = [("size",w.DWORD),("load",w.DWORD)]+[(n,c.c_ulonglong) for n in ("total","free","a","b","c","d","e")]


class Used(c.Structure):
    _fields_ = [("size",w.DWORD),("faults",w.DWORD)]+[(n,c.c_size_t) for n in ("peak","now","a","b","d","e","f","g")]


class Power(c.Structure):
    _fields_ = [("plugged",c.c_ubyte),("flag",c.c_ubyte),("percent",c.c_ubyte),("saver",c.c_ubyte),("left",w.DWORD),("full",w.DWORD)]


def setting(name):
    """The address of a settings page, or of the front page when there is no such one."""
    low = " ".join(str(name or "").lower().replace("-","").replace("settings","").split())
    page = PAGES.get(low) or next((v for n,v in PAGES.items() if low and (n in low or len(low)>3 and low in n)),"")
    return "ms-settings:"+page


def running():
    """{program: [memory, processor time so far]} for everything this user may look at."""
    ids,got,found = (w.DWORD*4096)(),w.DWORD(),{}
    p.EnumProcesses(ids,c.sizeof(ids),c.byref(got))
    for pid in ids[:got.value//4]:
        h = pid and k.OpenProcess(0x1000,False,pid)
        if not h:
            continue
        try:
            path,size,m,t = c.create_unicode_buffer(600),w.DWORD(600),Used(size=c.sizeof(Used)),[c.c_ulonglong() for _ in range(4)]
            if k.QueryFullProcessImageNameW(h,0,path,c.byref(size)) and p.GetProcessMemoryInfo(h,c.byref(m),c.sizeof(m)):
                k.GetProcessTimes(h,*[c.byref(x) for x in t])
                one = found.setdefault(Path(path.value).stem,[0,0.])
                one[0] += m.now
                one[1] += (t[2].value+t[3].value)/1e7
        finally:
            k.CloseHandle(h)
    return found


def startup():
    """What starts with Windows and has not been switched off."""
    found = []
    base = r"Software\Microsoft\Windows\CurrentVersion"
    for root in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        off = set()
        try:
            with winreg.OpenKey(root,base+r"\Explorer\StartupApproved\Run") as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    name,value,_ = winreg.EnumValue(key,i)
                    if value and value[0]&1:
                        off.add(name)
        except OSError:
            pass
        try:
            with winreg.OpenKey(root,base+r"\Run") as key:
                found += [n for n in (winreg.EnumValue(key,i)[0] for i in range(winreg.QueryInfoKey(key)[1])) if n and n not in off]
        except OSError:
            pass
    return found


def weigh(place,until):
    """(bytes, finished) below a folder."""
    total,waiting = 0,[place]
    while waiting:
        if time.monotonic()>until:
            return total,False
        try:
            for e in os.scandir(waiting.pop()):
                info = e.stat(follow_symlinks=False)
                if e.is_dir(follow_symlinks=False) and not info.st_file_attributes&0x400:
                    waiting.append(e.path)
                elif not info.st_file_attributes&0x401000:      # files kept only online take no space
                    total += info.st_size
        except OSError:
            continue
    return total,True


def report(pause=time.sleep):
    out = []
    for letter in string.ascii_uppercase:
        root = letter+":\\"
        if k.GetDriveTypeW(root)==3:
            free,total = c.c_ulonglong(),c.c_ulonglong()
            if k.GetDiskFreeSpaceExW(root,None,c.byref(total),c.byref(free)):
                out.append(f"Drive {letter}: {free.value/1e9:.0f} GB free of {total.value/1e9:.0f} GB")
    m = Memory(size=c.sizeof(Memory))
    k.GlobalMemoryStatusEx(c.byref(m))
    out.append(f"Memory: {m.load}% used of {m.total/1e9:.0f} GB")
    b = Power()
    if k.GetSystemPowerStatus(c.byref(b)) and b.percent<=100:
        out.append(f"Battery: {b.percent}%, {'plugged in' if b.plugged==1 else 'not plugged in'}")
    out.append(f"On since the last restart: {k.GetTickCount64()/3.6e6:.0f} hours")
    first,at = running(),time.monotonic()
    pause(.7)
    now,cores = running(),os.cpu_count() or 1
    span = (time.monotonic()-at)*cores
    busy = sorted(((max(0,v[1]-first[n][1])/span*100,n) for n,v in now.items() if n in first),reverse=True)
    out.append("Using the processor most now: "+", ".join(f"{n} {x:.0f}%" for x,n in busy[:6] if x>=1 or n==busy[0][1]))
    out.append("Using the most memory: "+", ".join(f"{n} {v[0]/1e9:.1f} GB" for n,v in sorted(now.items(),key=lambda i:-i[1][0])[:8]))
    out.append("Starts with Windows: "+(", ".join(startup()[:25]) or "nothing"))
    until = time.monotonic()+4
    temp,whole = weigh(os.environ.get("TEMP") or str(Path.home()),min(until,time.monotonic()+1.2))
    out.append(f"Temporary files: {'' if whole else 'over '}{temp/1e9:.1f} GB")
    big = []
    for name in files.FOLDERS:
        found = [f for f in files.pick(files.known(name),deep=True,most=30000,until=until)]
        out.append(f"{name}: {sum(f[1] for f in found)/1e9:.1f} GB in files"+(" so far" if time.monotonic()>until else ""))
        big += found
    big.sort(key=lambda f:-f[1])
    out.append("Biggest files:\n"+"\n".join(f"  {f[1]/1e9:.2f} GB  {time.strftime('%Y-%m-%d',time.localtime(f[2]))}  {f[0]}" for f in big[:12] if f[1]>5e7))
    return "\n".join(out)
