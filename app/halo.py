"""A soft light around the window being written in, so it is clear where the words are going."""
import math
from PIL import Image,ImageDraw,ImageFilter
from mark import blend
from layers import Layer
import system


def light(size,box,scale):
    """Drawn small and enlarged. It is a glow, so nothing is lost and it takes a few milliseconds."""
    q = 4
    w,h = max(1,size[0]//q),max(1,size[1]//q)
    a,b,r,d = [v/q for v in box]
    edge = Image.new("L",(w,h))
    ImageDraw.Draw(edge).rounded_rectangle((a,b,r-1,d-1),9*scale/q,outline=255,width=max(2,round(5*scale/q)))
    wide = edge.filter(ImageFilter.GaussianBlur(9*scale/q)).point(lambda v:min(255,round(v*2.3)))
    ramp = Image.new("RGB",(w,1))
    for x in range(w):
        ramp.putpixel((x,0),blend(min(1,max(0,(x-a)/max(1,r-a)))))
    out = ramp.resize((w,h)).convert("RGBA")
    out.putalpha(wide)
    out = out.resize(size,Image.Resampling.BILINEAR)
    line = Image.new("L",size)
    ImageDraw.Draw(line).rounded_rectangle((box[0]+1,box[1]+1,box[2]-2,box[3]-2),9*scale,outline=210,width=max(1,round(1.6*scale)))
    crisp = ramp.resize(size).convert("RGBA")
    crisp.putalpha(line)
    return Image.alpha_composite(out,crisp)


class Halo:
    def __init__(self,root,w,h):
        self.root,self.size = root,(w,h)
        self.scale = system.scale(root)
        self.layer = None
        self.alpha = self.goal = 0.
        self.ticking = False

    def show(self,image):
        if self.layer is None:
            self.layer = Layer(self.root,*self.size)
        self.layer.upload(image)
        self.fade(1.)

    def hide(self):
        if self.alpha or self.goal:
            self.fade(0.)

    def fade(self,goal):
        self.goal = goal
        if not self.ticking:
            self.ticking = True
            self.step()

    def step(self):
        gap = self.goal-self.alpha
        self.alpha = self.goal if abs(gap)<.02 else self.alpha+math.copysign(min(abs(gap),.12),gap)
        try:
            if self.alpha:
                self.layer.show(0,0,self.alpha)
            else:
                self.layer.hide()
        except OSError:
            self.alpha = self.goal
        if self.alpha!=self.goal:
            self.root.after(14,self.step)
        else:
            self.ticking = False
