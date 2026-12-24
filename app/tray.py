"""The small sign next to the clock. It says Zenglide is on, and a click brings it back when it is hidden."""
import ctypes as c
from ctypes import wintypes as w
import io
import threading

CALL,ID = 0x8064,1
u,shell,kernel = c.WinDLL("user32"),c.WinDLL("shell32"),c.WinDLL("kernel32")
Proc = c.WINFUNCTYPE(c.c_ssize_t,w.HWND,c.c_uint,w.WPARAM,w.LPARAM)
u.DefWindowProcW.argtypes,u.DefWindowProcW.restype = [w.HWND,c.c_uint,w.WPARAM,w.LPARAM],c.c_ssize_t
u.CreateWindowExW.argtypes = [w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,*[c.c_int]*4,w.HWND,w.HMENU,w.HINSTANCE,w.LPVOID]
u.CreateWindowExW.restype = w.HWND
u.CreateIconFromResourceEx.argtypes,u.CreateIconFromResourceEx.restype = [c.c_char_p,w.DWORD,w.BOOL,w.DWORD,c.c_int,c.c_int,c.c_uint],w.HICON
u.DestroyIcon.argtypes = [w.HICON]
u.PostMessageW.argtypes = [w.HWND,c.c_uint,w.WPARAM,w.LPARAM]
kernel.GetModuleHandleW.argtypes,kernel.GetModuleHandleW.restype = [w.LPCWSTR],w.HMODULE


class Class(c.Structure):
    _fields_ = [("style",c.c_uint),("proc",Proc),("extra",c.c_int),("more",c.c_int),("instance",w.HINSTANCE),("icon",w.HICON),
                ("cursor",w.HANDLE),("brush",w.HANDLE),("menu",w.LPCWSTR),("name",w.LPCWSTR)]


class Data(c.Structure):
    _fields_ = [("size",w.DWORD),("hwnd",w.HWND),("id",c.c_uint),("flags",c.c_uint),("call",c.c_uint),("icon",w.HICON),("tip",c.c_wchar*128),
                ("state",w.DWORD),("mask",w.DWORD),("info",c.c_wchar*256),("version",c.c_uint),("title",c.c_wchar*64),("kind",w.DWORD),
                ("guid",c.c_byte*16),("balloon",w.HICON)]


shell.Shell_NotifyIconW.argtypes = [w.DWORD,c.POINTER(Data)]


class Tray:
    """Lives on its own thread. call gets "show" for a click and "menu" for a right click."""
    def __init__(self,call,image,tip="Zenglide"):
        self.call,self.image,self.tip = call,image,tip
        self.hwnd,self.there,self.ready = None,False,threading.Event()
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        try:
            again = u.RegisterWindowMessageW("TaskbarCreated")          # Windows' own bar was started again, so the sign has to be put back.
            def answer(hwnd,message,a,b):
                if message==CALL and b&0xffff in (0x202,0x205):
                    self.call("show" if b&0xffff==0x202 else "menu")
                elif message==again:
                    self.put(data)
                elif message==0x10:
                    shell.Shell_NotifyIconW(2,c.byref(data))
                    self.there = False
                    u.DestroyWindow(w.HWND(hwnd))
                elif message==2:
                    u.PostQuitMessage(0)
                else:
                    return u.DefWindowProcW(hwnd,message,a,b)
                return 0
            self.proc = Proc(answer)                                    # Kept, or Windows would call into nothing.
            here = kernel.GetModuleHandleW(None)
            kind = Class(proc=self.proc,instance=here,name="Zenglide.Tray")
            u.RegisterClassW(c.byref(kind))
            hwnd = u.CreateWindowExW(0x80,"Zenglide.Tray","",0x80000000,0,0,0,0,None,None,here,None)
            if not hwnd:
                return
            size = max(16,u.GetSystemMetrics(49))
            keep = io.BytesIO()
            self.image(size).save(keep,"PNG")
            raw = keep.getvalue()
            icon = u.CreateIconFromResourceEx(raw,len(raw),True,0x30000,size,size,0)
            data = Data(size=c.sizeof(Data),hwnd=hwnd,id=ID,flags=7,call=CALL,icon=icon,tip=self.tip)
            self.put(data)
            self.hwnd = hwnd
            self.ready.set()
            message = w.MSG()
            while u.GetMessageW(c.byref(message),None,0,0)>0:
                u.DispatchMessageW(c.byref(message))
            u.DestroyIcon(icon)
            u.UnregisterClassW("Zenglide.Tray",w.HINSTANCE(here))
        finally:
            self.ready.set()

    def put(self,data):
        self.there = bool(shell.Shell_NotifyIconW(0,c.byref(data)))

    def close(self):
        self.ready.wait(2)
        if self.hwnd:
            u.PostMessageW(self.hwnd,0x10,0,0)
            self.thread.join(1)
