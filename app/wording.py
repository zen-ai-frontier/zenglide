"""What people read, for each system. The app is written once with Windows' words, and build.py swaps them here for a Mac or for Linux.

It also refuses to build while a sentence still says Windows somewhere, so a new sentence can't be forgotten."""
import ast
import re

# Windows, Mac, Linux. The first that fits wins, so whole phrases stand above single words.
SAME = (
    ("Windows Settings, Privacy, Microphone, lets desktop apps use it","System Settings, Privacy & Security, Microphone, lets Zenglide use it","your sound settings, Input, shows the right one"),
    ("that Windows Settings, Privacy, Microphone lets desktop apps use it","that System Settings, Privacy & Security, Microphone has Zenglide switched on","that your sound settings show the right one under Input"),
    ("blocked in Windows Settings, Privacy, Microphone","blocked in System Settings, Privacy & Security, Microphone","switched off in your sound settings"),
    ("allow it in Windows Settings, Privacy, Microphone","allow it in System Settings, Privacy & Security, Microphone","choose it in your sound settings, Input"),
    ("In Windows Settings, Sound,","In System Settings, Sound,","In your sound settings,"),
    ("in Windows Settings, Sound,","in System Settings, Sound,","in your sound settings,"),
    ("Windows Settings did not open","System Settings did not open","The system's settings did not open"),
    ("a page of Windows Settings","a page of System Settings","a page of the system's settings"),
    ("or Windows setting","or system setting","or system setting"),
    ("Windows keeps it for you","Your Mac's Keychain keeps it for you","Your keyring keeps it for you"),
    ("Windows keeps them locked on this PC","Your Mac's Keychain keeps them locked","Your desktop's keyring keeps them locked on this computer"),
    ("Windows couldn't save","Your Mac couldn't save","Your keyring couldn't save"),
    ("Hold Ctrl, Alt or Windows","Hold Control, Option or Command","Hold Ctrl, Alt or Super"),
    ("Open when Windows starts","Open when you sign in","Open when you sign in"),
    ("Open with Windows","Open at login","Open at login"),
    ("what starts with Windows","what opens at login","what starts at login"),
    ("Show in the Start menu","Keep in Applications","Show in the apps menu"),
    ("Added. You'll find Zenglide in the Start menu.","Added. You'll find Zenglide in Applications.","Added. You'll find Zenglide in your apps menu."),
    ("Add to Start menu","Add to Applications","Add to apps menu"),
    ("Start menu, search or system panel","Menu or system panel","Menu or system panel"),
    ("search box, Start menu (key \"win\", then type)","search box, the menu bar, Spotlight (key win+space, then type)","search box, the apps overview (key \"win\", then type)"),
    ("Try the Start menu or the web","Try Spotlight (win+space) or the web","Try the apps overview (key win) or the web"),
    ("the Start menu","Applications","the apps menu"),
    ("The voice in Windows","The voice in your Mac","The plain voice in Linux"),
    ("Windows voice","Mac voice","System voice"),
    ("window in use: key alt+f4","window in use: key ctrl+w (alt+f4 quits the whole app)","window in use: key alt+f4"),
    ("lists the taskbar","lists the Dock","lists the panel"),("and the taskbar","and the Dock","and the panel"),("Taskbar","Dock","Panel"),
    ("(Recycle Bin)","(Trash)","(Trash)"),("in the Recycle Bin","in the Trash","in the Trash"),
    ("Write a poem in Notepad","Write a poem in Notes","Write a poem in Text Editor"),
    ("Notepad","Notes","Text Editor"),
    ("in Explorer","in Finder","in the file manager"),
    ("operate the user's Windows laptop","operate the user's Mac","operate the user's Linux computer"),
    ("the user's own Windows PC","the user's own Mac","the user's own Linux computer"),
    ("on the user's Windows PC","on the user's Mac","on the user's Linux computer"),
    ("Windows didn't","Your Mac didn't","Your system didn't"),("Windows would not","The Mac would not","The system would not"),("Windows could not","The Mac could not","The system could not"),
    ("This PC","This Mac","This computer"),("PC","Mac","computer"),
)
LEFT = re.compile(r"Windows|Explorer|Recycle Bin|[Tt]askbar|Start [Mm]enu|\bPCs?\b|Notepad")
WAYS = {"mac":1,"linux":2}


def spoken(tree):
    """The strings of a program that are not notes to its readers."""
    notes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n,(ast.Module,ast.FunctionDef,ast.ClassDef)) and n.body and isinstance(n.body[0],ast.Expr)}
    return [n for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and id(n) not in notes]


def swap(text,target):
    """One file, with its words for a system."""
    if target=="windows":
        return text
    for row in SAME:
        new = row[WAYS[target]]
        text = re.sub(r"\bPC\b",new,text) if row[0]=="PC" else text.replace(row[0].replace('"','\\"'),new.replace('"','\\"')).replace(row[0],new)
    return text


def forgotten(text):
    return [f"{n.lineno}: …{n.value[max(0,m.start()-60):m.end()+60]!r}" for n in spoken(ast.parse(text)) for m in LEFT.finditer(n.value)]
