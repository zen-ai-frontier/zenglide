"""The one kind of window Zenglide has: a quiet dark card. Sign-in and History are both drawn with it."""
import ctypes as c
import tkinter as tk
from PIL import Image,ImageDraw,ImageFont,ImageTk
from mark import blend,icons,chosen

BACK,FIELD,LINE = "#12151b","#1b1f28","#262b36"
INK,SOFT,FAINT,WARN = "#eef2fb","#a3adc2","#7c879e","#f0a5a8"


class Card:
    def __init__(self,root,title,w,h):
        self.root,self.w,self.h = root,w,h
        self.scale = max(1,root.winfo_fpixels("1i")/96)
        win = self.win = tk.Toplevel(root)
        win.withdraw()
        win.title(title)
        win.overrideredirect(True)
        win.configure(bg=BACK)
        win.attributes("-topmost",True)
        p = self.px
        self.canvas = tk.Canvas(win,bg=BACK,width=p(w),height=p(h),highlightthickness=0)
        self.canvas.pack(fill="both",expand=True)
        self.pictures,self.fonts,self.spots = [],{},{}
        self.grip = None
        self.canvas.bind("<ButtonPress-1>",self.press)
        self.canvas.bind("<B1-Motion>",self.drag)
        self.canvas.bind("<ButtonRelease-1>",self.release)
        self.canvas.bind("<Motion>",self.hover)
        win.bind("<Escape>",lambda _:self.close())
        win.bind("<Alt-F4>",lambda _:self.close())

    def px(self,v):
        return round(v*self.scale)

    @property
    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def open(self):
        win = self.win
        if not win.winfo_viewable():
            win.geometry(f"+{(win.winfo_screenwidth()-self.px(self.w))//2}+{(win.winfo_screenheight()-self.px(self.h))*2//5}")
            win.deiconify()
            win.update_idletasks()
            hwnd = c.windll.user32.GetAncestor(win.winfo_id(),2)
            # Round corners and a soft shadow from Windows 11. Windows 10 ignores this and shows square ones.
            for key,value in ((33,2),(20,1),(34,0x362b26)):
                v = c.c_int(value)
                c.windll.dwmapi.DwmSetWindowAttribute(c.c_void_p(hwnd),key,c.byref(v),4)
            # A window without a frame has no taskbar button unless asked for, and people lose windows that have none.
            c.windll.user32.SetWindowLongW(c.c_void_p(hwnd),-20,c.windll.user32.GetWindowLongW(c.c_void_p(hwnd),-20)&~0x80|0x40000)
            win.withdraw()
            win.deiconify()
        win.lift()
        win.focus_force()

    def close(self):
        self.win.destroy()

    # ---- drawing ---------------------------------------------------------------

    def clear(self):
        self.canvas.delete("all")
        self.pictures,self.spots = [],{}
        self.cross()

    def font(self,size,bold=False):
        key = size,bold
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype("seguisb.ttf" if bold else "segoeui.ttf",round(size*self.scale))
        return self.fonts[key]

    def picture(self,image,x,y,anchor="nw",tag=""):
        photo = ImageTk.PhotoImage(image,master=self.win)
        self.pictures.append(photo)
        self.canvas.create_image(self.px(x),self.px(y),image=photo,anchor=anchor,tags=tag)
        return photo

    def wrap(self,text,font,wide):
        lines = []
        for part in text.split("\n"):
            line = ""
            for word in part.split():
                trial = (line+" "+word).strip()
                if line and font.getlength(trial)>self.px(wide):
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        return lines

    def text(self,text,x,y,size=13,color=SOFT,bold=False,wide=None,center=False,gap=1.5):
        """Draws and returns the y below it. Sizes are in ordinary pixels, whatever the display's scale."""
        font = self.font(size,bold)
        wide = wide or self.w-2*x
        lines = self.wrap(text,font,wide)
        step = round(size*gap*self.scale)
        im = Image.new("RGBA",(self.px(wide)+4,step*len(lines)+self.px(4)))
        d = ImageDraw.Draw(im)
        for i,line in enumerate(lines):
            d.text(((im.width-font.getlength(line))/2 if center else 0,i*step+step/2),line,font=font,fill=color,anchor="lm")
        self.picture(im,x,y)
        return y+step*len(lines)/self.scale

    def slab(self,w,h,r,fill,edge=None):
        k,p = 4,self.px
        im = Image.new("RGBA",(p(w)*k,p(h)*k))
        ImageDraw.Draw(im).rounded_rectangle((0,0,im.width-1,im.height-1),p(r)*k,fill=fill,outline=edge,width=k if edge else 0)
        return im.resize((p(w),p(h)),Image.Resampling.LANCZOS)

    def button(self,name,label,x,y,w,act,main=False,h=40,on=False):
        fills = ("#e6ebf7","#ffffff") if main else (FIELD,"#262c38")
        looks = []
        for fill in fills:
            im = self.slab(w,h,h/2 if main else 12,fill)
            if on:
                im = chosen(im.width,im.height,self.px(12),max(1,round(1.5*self.scale)))
            ImageDraw.Draw(im).text((im.width/2,im.height/2),label,font=self.font(14 if h>40 else 13.5,True),fill="#12151b" if main else INK,anchor="mm")
            looks.append(ImageTk.PhotoImage(im,master=self.win))
        self.spot(name,looks,x,y,w,h,act)

    def chip(self,icon,tint,hot=False):
        """A sign on its own small tile, in the colours of the circle."""
        n,color = self.px(32)*4,blend(tint)
        im = Image.new("RGBA",(n,n))
        ImageDraw.Draw(im).rounded_rectangle((0,0,n-1,n-1),n*.31,fill=(*color,255 if hot else 43))
        glyph = Image.new("RGBA",(n,n))
        ImageDraw.Draw(glyph).text((n/2,n/2),icon,font=icons(self.px(16)*4),fill="#12151b" if hot else color,anchor="mm")
        im.alpha_composite(glyph)
        return im.resize((n//4,n//4),Image.Resampling.LANCZOS)

    def sign(self,icon,x,y,tint):
        self.picture(self.chip(icon,tint),x,y)

    def option(self,name,title,text,y,act,on=None,box=False,x=70,w=380,h=54,icon=None,tint=0.):
        """A whole row to press: what it is, one line about it, and a mark when it can be on."""
        looks = []
        for fill in (FIELD,"#242a36"):
            im = self.slab(w,h,14,fill,LINE)
            if on and not box:
                im = chosen(im.width,im.height,self.px(14),max(1,round(1.5*self.scale)))
            d = ImageDraw.Draw(im)
            p = self.px
            left = p(18)
            if on is not None and box:
                k,n = 4,p(20)
                dot = Image.new("RGBA",(n*k,n*k))
                e = ImageDraw.Draw(dot)
                e.rounded_rectangle((k,k,n*k-k,n*k-k),n*k*.28,fill="#86facc" if on else None,outline=None if on else "#6b7690",width=round(1.6*k*self.scale))
                if on:
                    e.line((n*k*.27,n*k*.52,n*k*.44,n*k*.68,n*k*.74,n*k*.34),fill="#12151b",width=round(n*k*.11),joint="curve")
                im.alpha_composite(dot.resize((n,n),Image.Resampling.LANCZOS),(p(16),(im.height-n)//2))
                left = p(50)
            if icon:
                im.alpha_composite(self.chip(icon,tint,fill!=FIELD),(p(12),(im.height-p(32))//2))
                left = p(56)
            d.text((left,im.height*.34),title,font=self.font(14.5,True),fill=INK,anchor="lm")
            d.text((left,im.height*.70),text,font=self.font(12.5),fill=SOFT,anchor="lm")
            looks.append(ImageTk.PhotoImage(im,master=self.win))
        self.spot(name,looks,x,y,w,h,act)

    def link(self,name,label,y,act,x=None):
        font = self.font(12.5)
        wide = font.getlength(label)/self.scale+4
        looks = []
        for color in (FAINT,INK):
            im = Image.new("RGBA",(self.px(wide),self.px(24)))
            ImageDraw.Draw(im).text((2,im.height/2),label,font=font,fill=color,anchor="lm")
            looks.append(ImageTk.PhotoImage(im,master=self.win))
        self.spot(name,looks,(self.w-wide)/2 if x is None else x,y,wide,24,act)

    def cross(self):
        looks = []
        for color in (FAINT,INK):
            n = self.px(28)*4
            im = Image.new("RGBA",(n,n))
            a,b = n*.36,n*.64
            for ends in ((a,a,b,b),(a,b,b,a)):
                ImageDraw.Draw(im).line(ends,fill=color,width=round(n*.045))
            looks.append(ImageTk.PhotoImage(im.resize((n//4,n//4),Image.Resampling.LANCZOS),master=self.win))
        self.spot("close",looks,self.w-40,12,28,28,self.close)

    def spot(self,name,looks,x,y,w,h,act):
        p = self.px
        item = self.canvas.create_image(p(x),p(y),image=looks[0],anchor="nw")
        self.spots[name] = (p(x),p(y),p(x+w),p(y+h)),item,looks,act

    # ---- input -----------------------------------------------------------------

    def at(self,event):
        return next((n for n,(box,*_) in self.spots.items() if box[0]<=event.x<=box[2] and box[1]<=event.y<=box[3]),None)

    def hover(self,event):
        name = self.at(event)
        for n,(_,item,looks,_) in self.spots.items():
            self.canvas.itemconfigure(item,image=looks[n==name])
        self.canvas.configure(cursor="hand2" if name else "")

    def press(self,event):
        self.grip = self.at(event),event.x_root-self.win.winfo_x(),event.y_root-self.win.winfo_y()

    def drag(self,event):
        if self.grip and not self.grip[0]:
            self.win.geometry(f"+{event.x_root-self.grip[1]}+{event.y_root-self.grip[2]}")

    def release(self,event):
        grip,self.grip = self.grip,None
        if grip and grip[0] and self.at(event)==grip[0]:
            self.spots[grip[0]][3]()
