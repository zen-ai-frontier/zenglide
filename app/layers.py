"""Pictures that float over everything, with soft edges, drawn by Windows itself."""
import ctypes as c
from ctypes import wintypes as w

u,g = c.windll.user32,c.windll.gdi32
P = c.c_void_p


class Layer:
    def __init__(self,root,width,height):
        self.size = w.SIZE(width,height)
        self.hwnd = self.window(root)
        if not self.hwnd:
            raise c.WinError()
        self.dc = g.CreateCompatibleDC(0)
        header = (c.c_int*10)(40,width,-height,0x200001,0,width*height*4,0,0,0,0)
        bits = P()
        self.bmp = g.CreateDIBSection(self.dc,c.byref(header),0,c.byref(bits),0,0)
        if not self.bmp or not bits.value:
            raise c.WinError()
        self.old = g.SelectObject(self.dc,self.bmp)
        self.bits = bits
        self.filled = 0
        root.bind("<Destroy>",lambda e:self.close() if e.widget is root else None,add="+")

    def window(self,_):
        return u.CreateWindowExW(0x080800A8,"STATIC","",0x80000000,0,0,self.size.cx,self.size.cy,0,0,0,None)

    def upload(self,image):
        """Copy pixels in. A shorter image fills the top rows and leaves the rest clear."""
        if image.width!=self.size.cx or image.height>self.size.cy:
            raise ValueError("Layer dimensions changed")
        data = image.convert("RGBa").tobytes("raw","BGRa")
        c.memmove(self.bits,data,len(data))
        if self.filled>len(data):
            c.memset(self.bits.value+len(data),0,self.filled-len(data))
        self.filled = len(data)

    def show(self,x,y,alpha=1.):
        self.place(x,y,alpha)
        if not u.IsWindowVisible(self.hwnd):
            u.ShowWindow(self.hwnd,8)
        if not u.SetWindowPos(self.hwnd,c.c_void_p(-1),0,0,0,0,0x53):
            raise c.WinError()

    def place(self,x,y,alpha=1.):
        dst = w.POINT(round(x),round(y))
        blend = c.c_uint(0x01000000|round(255*max(0,min(1,alpha)))<<16)
        if not u.UpdateLayeredWindow(self.hwnd,0,c.byref(dst),c.byref(self.size),self.dc,
                                     c.byref(w.POINT()),0,c.byref(blend),2):
            raise c.WinError()

    def reveal(self):
        """Without taking the keyboard."""
        u.ShowWindow(self.hwnd,8)

    def hide(self):
        u.ShowWindow(self.hwnd,0)

    def visible(self):
        return bool(u.IsWindowVisible(self.hwnd))

    def close(self):
        u.DestroyWindow(self.hwnd)
        g.SelectObject(self.dc,self.old)
        g.DeleteObject(self.bmp)
        g.DeleteDC(self.dc)



class Surface(Layer):
    """Draw a Tk toplevel with per-pixel alpha. Tk keeps its focus, mouse and key events."""
    def window(self,root):
        hwnd = u.GetAncestor(root.winfo_id(),2)
        style = u.GetWindowLongW(hwnd,-20)
        u.SetWindowLongW(hwnd,-20,style&~0x80000)
        u.SetWindowLongW(hwnd,-20,style|0x80088)
        return hwnd

    def move(self,x,y,alpha=1.):
        self.place(x,y,alpha)

    def close(self):
        # Tk destroys its own window.
        g.SelectObject(self.dc,self.old)
        g.DeleteObject(self.bmp)
        g.DeleteDC(self.dc)
