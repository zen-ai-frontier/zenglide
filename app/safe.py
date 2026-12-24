"""Rules that hold whatever the AI, or a page it is reading, wants. Nothing here asks a model."""
import ctypes as c
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import unicodedata
import winreg

# ---- files that run ------------------------------------------------------------------

RUNS = {".exe",".msi",".bat",".cmd",".ps1",".psm1",".psd1",".vbs",".vbe",".js",".jse",".mjs",".cjs",".ts",".wsf",".wsh",".wsc",".sct",".scr",".com",".pif",
        ".reg",".hta",".lnk",".url",".website",".jar",".jnlp",".msix",".msixbundle",".appx",".appxbundle",".appinstaller",".cpl",".dll",".ocx",".sys",".py",".pyw",
        ".pyc",".pyz",".pyzw",".sh",".rb",".pl",".php",".lua",".ahk",".au3",".msc",".msp",".mst",".iso",".img",".vhd",".vhdx",".application",".appref-ms",".gadget",
        ".scf",".chm",".hlp",".inf",".diagcab",".diagcfg",".diagpkg",".settingcontent-ms",".search-ms",".searchconnector-ms",".library-ms",".theme",".themepack",
        ".deskthemepack",".rdp",".xll",".xla",".xlam",".wll",".ppam",".ppa",".dotm",".xltm",".docm",".xlsm",".pptm",".slk",".iqy",".mde",".accde",".ade",".printerexport",".job",
        ".command",".wim",".ps1xml",".cdxml"}
RUNNERS = {"cmd","powershell","pwsh","powershell_ise","wscript","cscript","mshta","rundll32","regsvr32","wsl","bash","sh","python","pythonw","py","pyw","node","java",
           "javaw","ruby","perl","php","certutil","bitsadmin","msiexec","curl","wget","reg","regedit","schtasks","sc","net","net1","netsh","shutdown","wmic","msdt",
           "forfiles","conhost","wt","ssh","ftp","autohotkey","installutil","regasm","regsvcs","msbuild","hh","control","start","format","diskpart","vssadmin","bcdedit",
           "takeown","icacls","del","erase","rd","rmdir","iex","invoke-expression","iwr","irm","start-process"}


STARTS = {".exe",".msi",".msix",".msixbundle",".appx",".appinstaller",".bat",".cmd",".ps1",".vbs",".vbe",".wsf",".scr",".pif",".hta",".lnk",".jar"}
PLAIN = {"control","start","format","net","reg","sc","hh","node","del","rd","sh","java","ruby","perl"}      # words people also just type


def starts(name):
    """The name of a program, for places where 'Node.js' and 'amazon.com' are only words."""
    return os.path.splitext(str(name).strip().rstrip(". "))[1].lower() in STARTS


def runs(name):
    """Opening this can start code, by our own list, by Windows' judgement, or because its app is a script runner."""
    end = os.path.splitext(str(name).strip().rstrip(". "))[1].lower()
    if not end:
        return False
    if end in RUNS or end in os.environ.get("PATHEXT","").lower().split(";"):
        return True
    try:
        if c.windll.shlwapi.AssocIsDangerous(c.c_wchar_p(end)):
            return True
        size,app = c.c_ulong(1024),c.create_unicode_buffer(1024)
        if c.windll.shlwapi.AssocQueryStringW(0,2,c.c_wchar_p(end),None,app,c.byref(size))==0:
            return Path(app.value).stem.lower() in RUNNERS
    except OSError:
        pass
    return False


def named(name,words):
    """The user said this name themselves."""
    name = " ".join(re.findall(r"\w+",name.lower()))
    return len(name)>1 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)"," ".join(re.findall(r"\w+",words.lower()))) is not None


def folders(hwnd):
    """The folders open in an Explorer window, one for each of its tabs. None when Windows does not say."""
    ask = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;(New-Object -ComObject Shell.Application).Windows()|"
           f"?{{$_.HWND -eq {int(hwnd)}}}|%{{$_.Document.Folder.Self.Path}}")
    try:
        got = subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",ask],capture_output=True,timeout=6,creationflags=0x08000000)
        return [x.strip() for x in got.stdout.decode("utf-8","replace").splitlines() if x.strip()] or None
    except (OSError,subprocess.SubprocessError):
        return None


THIS_PC = "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"
# Menu entries that never open what is selected.
QUIET = re.compile(r"\W*(?:copy|cut|paste|rename|delete|properties|new|sort|view|group|refresh|undo|redo|select|show more|pin|unpin|share|compress|add to|restore|details|"
                   r"kopieren|ausschneiden|einfügen|umbenennen|löschen|eigenschaften|neu|copier|couper|coller|renommer|supprimer|propriétés|copiar|cortar|pegar|cambiar nombre|"
                   r"eliminar|propiedades|copia|taglia|incolla|rinomina|elimina|proprietà|colar|renomear|excluir|propriedades)\b",re.I)


def program(label,places,desktop=False):
    """Would opening this item start a program? Explorer hides file endings, so look at the real files. Not knowing counts as yes."""
    if not places:
        return True
    found = False
    for place in places:
        if place.upper()==THIS_PC:
            found = True                # Only drives and folders in there.
            continue
        try:
            for f in list(os.scandir(place)):
                stem,end = os.path.splitext(f.name)
                if label.lower() not in (stem.lower(),f.name.lower()):
                    continue
                if f.is_dir():
                    found = found or label.lower()==f.name.lower()
                    continue
                found = True
                # What sits on the desktop as a shortcut was put there to be opened.
                if runs(f.name) and not (desktop and end.lower() in (".lnk",".url")):
                    return True
        except (OSError,ValueError):
            return True                 # Inside a zip, for one.
    # Not there under that name: Windows shows its own folders, and the Recycle Bin, under other names.
    home = [os.path.normcase(p) for p in places]==[os.path.normcase(str(Path.home()))]
    return not found and (runs(label) or not (desktop or home))


# ---- places that run what is typed ---------------------------------------------------

def command(text,words):
    """Text that would start something if entered in Start, Run or a folder's address bar, unless the user named it."""
    text = os.path.expandvars(text.strip())
    if not text:
        return False
    if re.match(r"(?:\\\\|//|file:|search-ms:|ms-[\w-]+:|shell:::)",text,re.I):
        return text.lower() not in words.lower()
    quoted = re.match(r'"([^"]+)"|(\S+)',text)
    first = (quoted[1] or quoted[2]) if quoted else text
    stem = os.path.splitext(re.split(r"[\\/]",first)[-1].lower())[0]
    # 'find the invoice' is a search. 'find /c x' is a command.
    coded = bool(re.search(r"\s[-/]\w|[|&<>;%$^]|://|\\|\s\S+\.\w{2,4}\b",text)) or first.lower()!=stem
    site = first.lower().endswith(".com") and not re.search(r"[\\/]",first)
    known = stem in RUNNERS or shutil.which(first) is not None or registered(stem)
    risky = stem in RUNNERS-PLAIN or known and coded or not site and (runs(first) or runs(text))
    return bool(risky) and not named(stem,words)


def registered(stem):
    """An app Windows can start by this name alone."""
    for root in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:
            winreg.CloseKey(winreg.OpenKey(root,rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{stem}.exe"))
            return True
        except (OSError,ValueError):
            pass
    return False


# ---- boxes that send -----------------------------------------------------------------

COMPOSER = re.compile(r"\b(?:message|reply|comment|chat|dm|nachricht|antwort\w*|kommentar\w*|mensaje|mensagem|messaggio|commentaire|répondre|coment[aá]ri?o|bericht|reactie|"
                      r"wiadomoś\w*|сообщени\w*|коммент\w*|ответ\w*|رسالة|تعليق|mesaj|yorum)\b|消息|訊息|评论|回复|メッセージ|コメント|메시지|댓글",re.I)
# Enter only starts a new line in an e-mail, searches in a search box, and asks in the box of an AI.
HARMLESS = re.compile(r"\b(?:body|subject|search|find|filter|such\w*|buscar|cerca|recherch\w*|pesquis\w*|zoek\w*|szukaj|поиск|chatgpt|gpt|claude|gemini|copilot|grok|perplexity|"
                      r"deepseek|assistant|ai|prompt|commit)\b|搜索|検索|검색",re.I)


def sends(name):
    """Pressing Enter in a box with this name sends something to other people."""
    return bool(COMPOSER.search(name)) and not HARMLESS.search(name)


# ---- addresses -----------------------------------------------------------------------

FAKE = ipaddress.ip_network("198.18.0.0/15")      # what some VPN and proxy apps answer for every site


def outside(address):
    ip = ipaddress.ip_address(address.split("%")[0])
    ip = getattr(ip,"ipv4_mapped",None) or ip
    return ip.is_global or ip.version==4 and ip in FAKE


def inside(host):
    """This name or number leads to this PC or the network it is on, however it is written."""
    host = unicodedata.normalize("NFKC",host).replace("。",".").strip().rstrip(".").lower()
    if not host or re.fullmatch(r"[^.:]+|.*\.(?:local|localhost|internal|intranet|lan|home|corp|arpa)",host):
        return True
    try:
        return not outside(socket.inet_ntoa(socket.inet_aton(host)))     # 127.1, 0x7f000001 and 017700000001 too
    except (OSError,ValueError):
        pass
    try:
        return not all(outside(i[4][0]) for i in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM))
    except (OSError,UnicodeError):
        return False                    # It leads nowhere, and the browser will say so.


# ---- what may be kept ----------------------------------------------------------------

KEEP = re.compile(r"\b(?:remember\w*|memori[sz]e|from now on|always|never|keep in mind|note|make a note|don'?t forget|call me|my name|i(?:'m| am)|i (?:like|prefer|hate|love|want you)|"
                  r"merk\w*|vergiss|immer|nie|recuerda\w*|siempre|nunca|souviens|rappelle|retiens|toujours|jamais|ricorda\w*|sempre|mai|lembr\w*|onthoud|altijd|nooit|zapamiętaj|zawsze|"
                  r"nigdy|запомни\w*|всегда|никогда|تذكر|دائما|unutma|hatırla|her zaman|yaad)\b|记住|記住|覚え|기억",re.I)
GLUE = set("the a an user users user's s is are was be been has have had having their theirs they them he she his her it its and or that this to of in on for with at as by about named called who "
           "wants want likes like prefers prefer should must do does not don t me my i you your always never when will would".split())


def keepable(text,words):
    """Something the user asked to have kept, holding nothing they did not say."""
    if not KEEP.search(words):
        return False
    said = re.findall(r"\w+",words.lower())
    new = [x for x in re.findall(r"\w+",text.lower()) if x not in said and x not in GLUE
           and not (len(x)>3 and x.isalpha() and any(len(s)>3 and s[:4]==x[:4] and abs(len(s)-len(x))<4 for s in said))]
    where = re.findall(r"\S+@\S+|\S+://\S+|\b[\w-]+\.[a-z]{2,}\b",text.lower())
    return not new and all(x.strip(".,;") in words.lower() for x in where)


LIFT = re.compile(r"\b(?:again|no longer|not private|isn'?t private|un-?private|can (?:look|see|read|use|open)|may (?:look|see|read)|allow\w*|unblock\w*|stop (?:hiding|blocking)|"
                  r"okay to|ok to|fine to|remove|public|wieder|de nuevo|otra vez|à nouveau|di nuovo|de novo|weer|znowu|снова|مرة أخرى|tekrar)\b|再次|可以看|また|다시",re.I)
MOVE = re.compile(r"\b(?:mov\w*|put\w*|sort\w*|tid(?:y|ied)\w*|organi[sz]\w*|clean\w*|clear\w*|fil(?:e|ing)|archiv\w*|transfer\w*|shift\w*|drag\w*|plac(?:e|ing)|gather\w*|collect\w*|"
                  r"group\w*|separat\w*|declutter\w*|arrang\w*|stick|throw|dump|send|take|back ?up|verschieb\w*|sortier\w*|aufräum\w*|räum\w*|déplac\w*|rang\w*|tri\w*|muev\w*|orden\w*|"
                  r"spost\w*|ordin\w*|organiz\w*|verplaats\w*|opruim\w*|przenie\w*|uporządk\w*|перемест\w*|перенес\w*|انقل|رتب|taşı\w*|düzenle\w*)\b|移动|移動|整理|옮|정리",re.I)
EVERYTHING = re.compile(r"\b(?:all|every\w*|empty|clear|whole|entire|tidy|organi[sz]\w*|sort|contents|alles?|tout\w*|tod[oa]s?|tutt[oi]|wszystk\w*|все|كل|hepsi\w*)\b|全部|所有|全て|모두",re.I)
