"""Reads replies out loud with the voice built into Windows. Nothing leaves the PC for it."""
import ctypes as c
from ctypes import wintypes as w
import queue
import threading
import time
from uia import GUID,Com,ole

speaking = threading.Event()        # The microphone ignores the room meanwhile, or it would answer itself.
jobs = queue.SimpleQueue()
started = []


class Status(c.Structure):
    _fields_ = [("stream",w.ULONG),("last",w.ULONG),("result",c.c_long),("state",w.DWORD)]+[(f"x{i}",c.c_ulonglong) for i in range(8)]


def run():
    voice = None
    while True:
        text = jobs.get()
        try:
            if voice is None:
                c.windll.ole32.CoInitializeEx(None,2)
                found,kind,face = c.c_void_p(),GUID("96749377-3391-11D2-9EE3-00C04F797396"),GUID("6C44DF74-72B9-4992-A1EC-EF996E0422D4")
                ole.CoCreateInstance(c.byref(kind),None,23,c.byref(face),c.byref(found))
                voice = Com(found.value)
            say = lambda words,how:voice.call(20,(w.LPCWSTR,w.DWORD,c.c_void_p),words,how,None)
            if not text:
                say(None,2)
                continue
            say(text,1|2|16)            # at once, instead of what was being said, as plain text
            began = time.monotonic()
            while time.monotonic()-began<120 and jobs.empty():
                now = Status()
                voice.call(22,(c.c_void_p,c.c_void_p),c.addressof(now),None)
                if now.state==1:
                    break
                time.sleep(.05)
            time.sleep(.25)             # the echo in the room
        except OSError:
            voice = None                # no speaker or no voice. The card still shows the words.
        finally:
            if jobs.empty():
                speaking.clear()


def say(text):
    if not started:
        started.append(threading.Thread(target=run,daemon=True))
        started[0].start()
    speaking.set()
    jobs.put(text)


def hush():
    if speaking.is_set():
        jobs.put("")
