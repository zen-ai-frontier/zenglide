"""Shortcuts from anywhere, through X."""
import ctypes as c
import threading
import time
import x

MODS = "ctrl","alt","shift","win"
BITS = {"shift":1,"ctrl":4,"alt":8,"win":64}
SYMS = {"pageup":"Prior","pagedown":"Next","`":"grave","space":"space","insert":"Insert","home":"Home","end":"End","up":"Up","down":"Down","left":"Left","right":"Right"}
PRINTED = {"win":"Super"}
TOGGLE = "Ctrl+Alt+Z"


def held():
    """Which of Ctrl, Alt, Shift and Super are down right now."""
    state = x.pointer()[2] if x.D else 0
    return {m for m,bit in BITS.items() if state&bit}


def named(code,sym):
    return sym


class Grab:
    """Its own connection, because waiting for keys must not hold up anything else."""
    def __init__(self,call):
        self.call,self.mine,self.done = call,{},False
        self.d = x.X.XOpenDisplay(None) if x.X is not None else None
        self.lock = threading.Lock()
        if self.d:
            threading.Thread(target=self.listen,daemon=True).start()

    def take(self,n,mods,name):
        if not self.d:
            return False
        sym = SYMS.get(name) or (name.upper() if name[1:].isdigit() and name[0]=="f" else name)
        code = x.X.XKeysymToKeycode(x.D,x.X.XStringToKeysym(sym.encode()))
        bits = sum(BITS[m] for m in mods)
        with self.lock,x.lock:
            before = len(x.complaints)
            for extra in (0,2,16,18):           # caps lock and num lock don't matter
                x.X.XGrabKey(self.d,code,bits|extra,x.ROOT,0,1,1)
            x.X.XSync(self.d,0)
            if not code or len(x.complaints)>before:
                self.free(code,bits)
                return False
            self.mine[n] = code,bits
            return True

    def free(self,code,bits):
        for extra in (0,2,16,18):
            x.X.XUngrabKey(self.d,code,bits|extra,x.ROOT)
        x.X.XSync(self.d,0)

    def drop(self,n):
        got = self.mine.pop(n,None)
        if got:
            with self.lock:
                self.free(*got)

    def listen(self):
        e = x.KeyEvent()
        while not self.done:
            hit = []
            with self.lock:
                while not self.done and x.X.XPending(self.d):
                    x.X.XNextEvent(self.d,c.byref(e))
                    if e.type==2:
                        hit += [n for n,(code,bits) in self.mine.items() if e.code==code and e.state&77==bits]
            for n in hit:
                self.call(n)
            time.sleep(.03)

    def close(self):
        self.done = True
        for n in list(self.mine):
            self.drop(n)
