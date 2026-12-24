"""Makes Tk count in screen dots on a Mac, as it does on Windows, and draws its pictures sharp.

Tk counts in points there, and one point is two dots on nearly every Mac. A picture would come out twice as large and soft. So numbers
are changed on their way in and out, and the pictures of a canvas are put together here and given to the Mac as one, over what Tk draws.
Where a text box sits, that picture has a hole."""
import math
import re
import tkinter as tk
from PIL import Image,ImageTk
from Quartz import CALayer
import quartz

REAL = ImageTk.PhotoImage
LENGTHS = {"spacing1","spacing2","spacing3","lmargin1","lmargin2","rmargin","padx","pady","insertwidth","bd","borderwidth","highlightthickness"}


class Photo:
    """Stands in for Tk's own picture. The canvas below draws it."""
    def __init__(self,image=None,master=None,**_):
        self.image = image
        self.looks = []

    def width(self):
        return self.image.width

    def height(self):
        return self.image.height

    def paste(self,image,box=None):
        self.image = image
        for canvas in self.looks:
            canvas.soon()


class Canvas(tk.Canvas):
    """Pictures and boxes only, which is all that Zenglide's cards hold."""
    def __init__(self,master=None,cnf={},**kw):
        k = self.k = quartz.dots()
        self.back = kw.get("bg") or kw.get("background") or "#000000"
        for side in ("width","height"):
            if side in kw:
                kw[side] = math.ceil(kw[side]/k)
        super().__init__(master,cnf,**kw)
        self.sheets,self.holes,self.next,self.due,self.layer = {},{},100000,None,None

    def create_image(self,x,y,image=None,anchor="center",tags="",**_):
        self.next += 1
        self.sheets[self.next] = [x,y,image,anchor,tags]
        image.looks.append(self)
        self.soon()
        return self.next

    def create_window(self,x,y,window=None,anchor="center",width=None,height=None,**kw):
        k = self.k
        item = super().create_window(x/k,y/k,window=window,anchor=anchor,width=round(width/k),height=round(height/k),**kw)
        self.holes[item] = round(x),round(y),round(x+width),round(y+height)
        self.soon()
        return item

    def itemconfigure(self,item,cnf=None,**kw):
        if item in self.sheets or isinstance(item,str) and any(s[4]==item for s in self.sheets.values()):
            for key,sheet in self.sheets.items():
                if key==item or sheet[4]==item:
                    if kw.get("image") is not None and kw["image"] is not sheet[2]:
                        sheet[2] = kw["image"]
                        sheet[2].looks.append(self)
                        self.soon()
            return None
        return super().itemconfigure(item,cnf,**kw)

    itemconfig = itemconfigure

    def delete(self,*items):
        for item in items:
            gone = [n for n,s in self.sheets.items() if item in ("all",n) or item==s[4]]
            for n in gone:
                del self.sheets[n]
            if item=="all":
                self.holes.clear()
            self.holes.pop(item,None)
        super().delete(*items)
        self.soon()

    def tag_lower(self,item,below=None):
        hit = {n:s for n,s in self.sheets.items() if n==item or s[4]==item}
        self.sheets = {**hit,**{n:s for n,s in self.sheets.items() if n not in hit}}
        self.soon()

    lower = tag_lower

    def soon(self):
        if self.due is None:
            self.due = self.after_idle(self.draw)

    def draw(self):
        from layers import behind,swap
        self.due = None
        size = round(self.winfo_width()),round(self.winfo_height())
        if size[0]<4:
            self.due = self.after(20,self.draw)
            return
        sheet = Image.new("RGBA",size,self.back)
        for x,y,photo,anchor,_ in list(self.sheets.values()):
            im = photo.image
            x -= im.width/2 if anchor in ("center","n","s") else im.width if "e" in anchor else 0
            y -= im.height/2 if anchor in ("center","e","w") else im.height if "s" in anchor else 0
            sheet.alpha_composite(im.convert("RGBA"),(max(0,round(x)),max(0,round(y))),(max(0,-round(x)),max(0,-round(y))))
        for hole in self.holes.values():
            sheet.paste((0,0,0,0),hole)
        if self.layer is None:
            self.ns = behind(self.winfo_toplevel())
            if self.ns is None:
                return
            view = self.ns.contentView()
            view.setWantsLayer_(True)
            self.layer = CALayer.layer()
            self.layer.setZPosition_(10)
            view.layer().addSublayer_(self.layer)
        swap(self.layer,sheet,size)


def put_in(root):
    """From here on every window counts in dots."""
    k = quartz.dots()
    number = lambda v:v/k if isinstance(v,(int,float)) and not isinstance(v,bool) else v
    geometry = tk.Wm.wm_geometry
    def sized(self,new=None):
        if new is None:
            return re.sub(r"\d+",lambda m:str(round(int(m[0])*k)),geometry(self))
        m = re.fullmatch(r"(?:(\d+)x(\d+))?(?:\+?(-?\d+)\+?(-?\d+))?",str(new).replace("+-","-"))
        if not m:
            return geometry(self,new)
        size = f"{math.ceil(int(m[1])/k)}x{math.ceil(int(m[2])/k)}" if m[1] else ""
        # A minus would mean "from the other side", so it needs its plus.
        return geometry(self,size+("" if m[3] is None else f"+{round(int(m[3])/k)}+{round(int(m[4])/k)}"))
    tk.Wm.wm_geometry = tk.Wm.geometry = sized
    for name in ("x","y","rootx","rooty","width","height","screenwidth","screenheight","reqwidth","reqheight","pointerx","pointery"):
        real = getattr(tk.Misc,"winfo_"+name)
        setattr(tk.Misc,"winfo_"+name,lambda self,real=real:round(real(self)*k))
    given = tk.Misc._substitute
    def event(self,*args):
        out = given(self,*args)
        e = out[0] if isinstance(out,tuple) and out else None
        for name in ("x","y","x_root","y_root"):
            v = getattr(e,name,None)
            if isinstance(v,(int,float)):
                setattr(e,name,round(v*k))
        return out
    tk.Misc._substitute = event
    options = tk.Misc._options
    def lengths(self,cnf,kw=None):
        both = tk._cnfmerge((cnf,kw)) if kw else tk._cnfmerge(cnf)
        both = dict(both or {})
        for name,v in list(both.items()):
            if name=="font" and isinstance(v,tuple) and len(v)>1 and isinstance(v[1],(int,float)) and v[1]<0:
                both[name] = (v[0],min(-1,round(v[1]/k)),*v[2:])
            elif name in LENGTHS:
                both[name] = number(v)
        return options(self,both)
    tk.Misc._options = lengths
    tk.Canvas = Canvas
    ImageTk.PhotoImage = Photo
    def sign(self,default=False,*photos):
        from AppKit import NSApp,NSImage
        im = photos[0].image
        NSApp().setApplicationIconImage_(NSImage.alloc().initWithCGImage_size_(quartz.drawn(im),(im.width,im.height)))
    tk.Wm.wm_iconphoto = tk.Wm.iconphoto = sign
