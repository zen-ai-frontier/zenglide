"""Finding an app by what people call it."""
import difflib
import re
import threading

class Halt(Exception):
    """The user stopped the request."""


SPOKEN = {"file explorer":["explorer","files","my files","file manager"],"google chrome":["chrome"],
          "microsoft edge":["edge"],"visual studio code":["vs code","vscode","code"],"settings":["windows settings"],
          "calculator":["calc"],"command prompt":["cmd"],"windows powershell":["powershell"],
          "microsoft store":["store","app store"],"photos":["photo app"],"terminal":["windows terminal"]}


def plain(text):
    return " ".join(re.sub(r"[^\w+#. ]+"," ",text.lower()).split()).strip(". ")


class Known:
    """The apps on this computer, read once in the background. Each system adds how to list and start them."""
    def __init__(self,load=True):
        self.names = {}
        self.ready = threading.Event()
        if load:
            threading.Thread(target=self.load,daemon=True).start()

    def find(self,text,strict=False):
        """(name, id) for what the user called an app. strict accepts only a sure match."""
        want = plain(text)
        tight = want.replace(" ","")
        want = re.sub(r"^(?:the|my|a)\s+|\s+(?:app|application|program)$","",want)
        if not want:
            return None
        for name,others in SPOKEN.items():
            if want==name or want in others:
                if name in self.names:
                    return self.names[name]
        if want in self.names:
            return self.names[want]
        for name in self.names:
            if name.replace(" ","") in (tight,want.replace(" ","")) or re.fullmatch(re.escape(want)+r" (?:new|classic|desktop|preview)",name):
                return self.names[name]
        if strict:
            return None
        inside = [n for n in self.names if re.search(r"\b"+re.escape(want)+r"\b",n) and "uninstall" not in n]
        if inside:
            return self.names[min(inside,key=len)]
        # A slip of the tongue starts with the same letter. 'Gmail' is not a slip for Mail.
        near = difflib.get_close_matches(want,[n for n in self.names if n[:1]==want[:1]],1,.84) if len(want)>4 else []
        return self.names[near[0]] if near else None
