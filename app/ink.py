"""Supersampled local patches composited onto one click-through alpha surface."""
import math
from PIL import Image,ImageDraw
from layers import Layer
import system

BLUE = "#a99bff"


class Ink:
    def __init__(self,root,w,h):
        self.root,self.size = root,(w,h)
        self.scale = system.scale(root)
        self.layer = None
        self.image = None
        self.count = 0

    def clear(self):
        if self.layer:
            self.layer.hide()
        self.image = None
        self.count = 0

    def fit(self,w,h):
        self.size = w,h
        self.layer = None               # The next mark makes one that covers the new display.

    def patch(self,bounds,paint):
        x,y,r,b = bounds
        x,y = max(0,int(x)-20),max(0,int(y)-20)
        w,h = min(self.size[0],int(r)+20)-x,min(self.size[1],int(b)+20)-y
        if min(w,h)<=0:
            return
        k = max(1,min(4,int(math.sqrt(12_000_000/(w*h)))))
        im = Image.new("RGBA",(w*k,h*k))
        paint(ImageDraw.Draw(im),lambda a,b:(round((a-x)*k),round((b-y)*k)),k)
        self.image.alpha_composite(im.resize((w,h),Image.Resampling.LANCZOS),(x,y))

    def draw(self,shape,x,y,x2=0,y2=0,w=0,h=0):
        """shape is box, circle or arrow."""
        if self.layer is None:
            self.layer = Layer(self.root,*self.size)
        if self.image is None:
            self.image = Image.new("RGBA",self.size)
        if shape=="arrow":
            def paint(d,at,k):
                weight = round(2.8*self.scale*k)
                (a,b),(c,e) = coords = [at(x,y),at(x2,y2)]
                angle,length = math.atan2(e-b,c-a),min(10*k*self.scale,math.hypot(e-b,c-a)*.5)
                ends = [(c-length*math.cos(t),e-length*math.sin(t)) for t in (angle-.58,angle+.58)]
                d.line(coords,fill=BLUE,width=weight,joint="curve")
                d.line([ends[0],(c,e),ends[1]],fill=BLUE,width=weight,joint="curve")
                for a,b in coords+ends:
                    d.ellipse((a-weight/2,b-weight/2,a+weight/2,b+weight/2),fill=BLUE)
            self.patch((min(x,x2),min(y,y2),max(x,x2),max(y,y2)),paint)
        else:
            def paint(d,at,k):
                look = dict(outline=BLUE,width=round(2.7*k*self.scale))
                if shape=="circle":
                    d.ellipse(at(x,y)+at(x+w,y+h),**look)
                else:
                    d.rounded_rectangle(at(x,y)+at(x+w,y+h),round(7*k*self.scale),**look)
            self.patch((x,y,x+w,y+h),paint)
        self.layer.upload(self.image)
        self.layer.show(0,0)
        self.count += 1
