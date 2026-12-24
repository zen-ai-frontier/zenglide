"""Zenglide's own circle: northern lights in a dark glass. It is also the dock where the pointer rests.

Drawn entirely in code. No logo, icon or artwork of any other product is used.
turn goes from 0 to 1 and joins up again.
"""
import math
from PIL import Image,ImageChops,ImageDraw,ImageFilter,ImageFont

STEPS = 72                      # pictures kept ready for one full turn
COLORS = (134,250,204),(158,146,255),(255,158,216)      # mint, lilac, rose
K = 3                           # drawn this much larger, then reduced


def icons(size):
    """Windows 11 calls its icon font one thing and Windows 10 another. The signs used are in both."""
    try:
        return ImageFont.truetype("SegoeIcons.ttf",size)
    except OSError:
        return ImageFont.truetype("segmdl2.ttf",size)


def chosen(w,h,r,line,face=(38,46,60),edge=235):
    """Glass with the aurora running along its edge. It marks what is chosen."""
    k = 4
    mask,inner = Image.new("L",(w*k,h*k)),Image.new("L",(w*k,h*k))
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w*k-1,h*k-1),r*k,fill=255)
    ImageDraw.Draw(inner).rounded_rectangle((line*k,line*k,(w-line)*k-1,(h-line)*k-1),(r-line)*k,fill=255)
    rim = ImageChops.subtract(mask,inner).resize((w,h),Image.Resampling.LANCZOS)
    mask = mask.resize((w,h),Image.Resampling.LANCZOS)
    colors = Image.new("RGB",(64,1))
    colors.putdata([tuple(blend(i/63)) for i in range(64)])
    colors = colors.resize((w,h),Image.Resampling.BILINEAR)
    out = Image.blend(Image.new("RGB",(w,h),face),colors,.10).convert("RGBA")
    out.putalpha(mask)
    colors = colors.convert("RGBA")
    colors.putalpha(rim.point(lambda v:round(v*edge/255)))
    out.alpha_composite(colors)
    return out


def blend(t,colors=COLORS):
    a,b = colors[:2] if t<.5 else colors[1:]
    t = t*2 if t<.5 else t*2-1
    return tuple(round(p+(q-p)*t) for p,q in zip(a,b))


def loop(t,colors=COLORS):
    """The colours out and back, so a full circle has no seam."""
    t %= 1
    return blend(1-abs(2*t-1),colors)


def lit(color,loud):
    """The colour, whiter as it gets louder."""
    return tuple(round(v+(255-v)*.5*loud) for v in color)


class Design:
    """Shared parts: a 62 unit square with the circle in the middle."""
    calm = .05                  # turns a second at rest
    pace = .3,.32               # and while listening, and working
    always = False              # drawn fresh every time, for motion too slow for ready-made steps
    def __init__(self,n):
        self.n,self.s,self.m = n,n*K,n*K/62

    def blank(self):
        return Image.new("RGBA",(self.s,self.s))

    def small(self,im):
        return im.resize((self.n,self.n),Image.Resampling.LANCZOS)

    def disc(self,r):
        mask = Image.new("L",(self.s,self.s))
        c,r = self.s/2,r*self.m
        ImageDraw.Draw(mask).ellipse((c-r,c-r,c+r,c+r),fill=255)
        return mask

    def hoop(self,r,wide):
        return ImageChops.subtract(self.disc(r+wide/2),self.disc(r-wide/2))

    def wheel(self,color,alpha=lambda t:255):
        """Colour and strength by angle, clockwise from the top."""
        im = self.blank()
        d = ImageDraw.Draw(im)
        box = (-self.s,-self.s,2*self.s,2*self.s)
        for i in range(240):
            d.pieslice(box,i*1.5-90,i*1.5-88.3,fill=(*color(i/240),round(alpha(i/240))))
        return im

    def cut(self,im,mask):
        im = im.copy()
        im.putalpha(ImageChops.multiply(im.getchannel("A"),mask))
        return im

    def spin(self,im,turn):
        return im.rotate(-360*turn,Image.Resampling.BILINEAR)

    def dot(self,im,x,y,r,fill):
        m = self.m
        ImageDraw.Draw(im).ellipse(((x-r)*m,(y-r)*m,(x+r)*m,(y+r)*m),fill=fill)

    def pool(self):
        """The dark middle the pointer rests on."""
        return self.small(self.dark(27))

    def live(self,turn,past,kick):
        """One picture that answers to the voice, or None when the ready-made ones will do.

        past(age) is how loud it was that many steps ago. kick(x) moves the water when the pointer leaves or lands."""
        return None

    def dark(self,r):
        deep = Image.radial_gradient("L").resize((self.s,self.s))
        body = Image.merge("RGB",[deep.point(lambda v,a=a,b=b:round(a+(b-a)*min(1,v/170))) for a,b in ((26,9),(38,12),(62,20))]).convert("RGBA")
        body.putalpha(self.disc(r))
        return body


class Aurora(Design):
    """Northern lights: soft curtains hanging in the dark. The voice makes them taller and brighter."""
    name = "Aurora"
    calm,pace,always = .045,(.09,.1),True
    FINE = 4                            # steps to a unit, up and down
    def __init__(self,n):
        super().__init__(n)
        q = 2
        size = n*q,n*q
        fit = lambda im:im.resize(size,Image.Resampling.LANCZOS)
        self.edge,self.inside = fit(self.cut(self.wheel(loop),self.hoop(26.6,1.7))),fit(self.disc(25.6))
        ramp = Image.new("RGB",(1,62))
        for y in range(62):
            ramp.putpixel((0,y),blend(min(1,max(0,(47-y)/34))))
        self.tint = ramp.resize(size,Image.Resampling.BICUBIC).convert("RGBA")
        self.heat = [min(255,round(max(0,v-120)*1.1)) for v in range(256)]
        # One ray for each height: a crisp foot, then fading upwards.
        self.rays = []
        for tall in range(1,42*self.FINE):
            foot = [round(255*(i/9)**1.5) for i in range(9,0,-1)]
            self.rays.append(bytes(round(255*(i/tall)**1.7) for i in range(1,tall+1))+bytes(foot))

    def frame(self,turn):
        return self.live(turn,lambda age:0.,lambda x:0.)

    def live(self,turn,past,kick):
        f,size = self.FINE,self.edge.size
        long = 62*f
        out = Image.new("RGBA",size)
        w = math.tau*turn
        for back in (1,0):
            rows,strong = [],bytearray()
            for x in range(62):
                far = abs(x-31)
                loud = (past(far*.5)+past(far*.5+4))/2
                foot = (34.5 if back else 43)+2.6*math.sin(x*.105+w+back*2.1)+1.3*math.sin(x*.23-w*2+back)-kick(x)*.7
                fold = .5+.5*math.sin(x*.42+w*3+back*1.7+1.2*math.sin(x*.13-w))
                tall = (12+9*fold)*(.8 if back else 1)*(1+.75*loud)
                ray = self.rays[max(1,min(len(self.rays)-1,round(tall*f)))]
                start = round(foot*f)-len(ray)+9
                if start<0:
                    ray,start = ray[-start:],0
                rows.append((bytes(start)+ray+bytes(long))[:long])
                strong.append(min(255,round((150 if back else 235)*(.6+.4*fold)*(1+.6*loud))))
            # Built lying down, one ray to a row, then stood up.
            veil = Image.frombytes("L",(long,62),b"".join(rows)).transpose(Image.Transpose.TRANSPOSE)
            veil = veil.resize(size,Image.Resampling.BILINEAR,reducing_gap=1.5)
            veil = ImageChops.multiply(veil,Image.frombytes("L",(62,1),bytes(strong)).resize(size,Image.Resampling.BICUBIC))
            sheet = self.tint.copy()
            sheet.putalpha(ImageChops.multiply(veil,self.inside))
            out = Image.alpha_composite(out,sheet)
            if not back:
                # The foot of the front curtain glows.
                hot = Image.new("RGBA",size,(232,255,246,0))
                hot.putalpha(ImageChops.multiply(veil.point(self.heat),self.inside))
                out = Image.alpha_composite(out,hot)
        return Image.alpha_composite(out,self.edge).resize((self.n,self.n),Image.Resampling.BOX)


class Veil:
    """Northern lights that hang from the bar into the open menu. Two curtains drift past each other, slowly."""
    LONG,TALL = 160,28
    def __init__(self):
        self.curtains = []
        for k in range(2):
            im = Image.new("L",(self.LONG,self.TALL))
            for x in range(self.LONG):
                a = math.tau*x/self.LONG                    # joins up with itself, so it can drift for ever
                fold = .5+.5*math.sin(5*a+k*2+1.6*math.sin(2*a+k))
                fine = .82+.18*math.sin(23*a+3*math.sin(3*a))
                tall = self.TALL*(.42+.5*fold)
                for y in range(self.TALL):
                    im.putpixel((x,y),round(255*min(1,(y+.3)/5)*max(0,1-y/tall)**1.3*(.35+.65*fold)*fine))
            twice = Image.new("L",(2*self.LONG,self.TALL))
            twice.paste(im,(0,0))
            twice.paste(im,(self.LONG,0))
            self.curtains.append(twice)
        self.sizes = {}

    def frame(self,w,h,turn,level):
        """w by h of light, brightest at the top."""
        if w not in self.sizes:
            colors = Image.new("RGB",(64,1))
            colors.putdata([blend(i/63) for i in range(64)])
            sides = Image.new("L",(64,1))
            sides.putdata([round(255*min(1,min(i,63-i)/5)) for i in range(64)])
            self.sizes = {w:(colors.resize((w,1),Image.Resampling.BICUBIC),sides.resize((self.LONG//2,1),Image.Resampling.BILINEAR))}
        colors,sides = self.sizes[w]
        half = self.LONG//2
        a,b = [im.resize((w//3,max(2,h//3)),Image.Resampling.BICUBIC,box=(at,0,at+half,self.TALL))         # any fraction of a step, so it never jumps
               for im,at in zip(self.curtains,(turn%1*self.LONG,(1-turn%1)*self.LONG))]
        light = ImageChops.multiply(ImageChops.screen(a,b),sides.resize(a.size)).point(lambda v:round(v*level))
        out = colors.resize((w,h)).convert("RGBA")
        out.putalpha(light.resize((w,h),Image.Resampling.BICUBIC))
        return out


class Rim:
    """Light on the edge of the circle: a soft glow for the voice, and one that runs round it while the pointer is out."""
    def __init__(self,n):
        self.n = n                      # the whole square. The circle itself is 62 of its 76 units.
        q = 3
        m,s = n*q/76,n*q
        c = s/2
        def arc(r,wide,alpha):
            im = Image.new("RGBA",(s,s),(90,190,255,0))
            d = ImageDraw.Draw(im)
            for i in range(240):
                v = alpha(i/240)
                if v>1:
                    d.arc((c-r*m,c-r*m,c+r*m,c+r*m),i*1.5-90,i*1.5-88,fill=(*loop(i/240),round(v)),width=max(1,round(wide*m)))
            return im
        small = lambda im:im.resize((n,n),Image.Resampling.LANCZOS)
        self.light = small(arc(29.5,4.5,lambda t:255).filter(ImageFilter.GaussianBlur(2.1*m)))
        tail = lambda t:255*max(0,(t-.45)/.55)**2.2
        run = Image.alpha_composite(arc(28.6,4.4,tail).filter(ImageFilter.GaussianBlur(1.7*m)),arc(27.8,2.3,tail))
        d = ImageDraw.Draw(run)
        d.ellipse((c-1.5*m,c-28.2*m,c+1.5*m,c-25.2*m),fill=(255,255,255,255))
        self.comet = small(run)

    def run(self,turn):
        return self.comet.rotate(-360*turn,Image.Resampling.BICUBIC)


def icon(n):
    """The app icon: the circle with the pointer at rest."""
    from pointer import artwork
    ring = Aurora(n)
    out = ring.pool()
    k = n/62
    out.alpha_composite(ring.frame(.1))
    out.alpha_composite(artwork(k),(round(n/2-17*k),round(n/2-17*k)))
    return out


class Sky:
    """The band of northern lights over the setup pages. They brighten with every step, and a glider crosses them to show how far along it is."""
    def __init__(self,w,h,glider=None,stops=0):
        self.w,self.h = w,h
        self.cols,self.rows = 96,40
        self.stops = stops
        self.night = Image.new("RGB",(1,h))
        for y in range(h):
            t = y/max(1,h-1)
            self.night.putpixel((0,y),tuple(round(a+(b-a)*t) for a,b in ((12,18),(14,21),(26,27))))
        self.night = self.night.resize((w,h)).convert("RGBA")
        d = ImageDraw.Draw(self.night)
        for i in range(46):                     # a few faint stars, always in the same places
            x,y = (i*7919%997)/997*w,(i*6101%983)/983*h*.8
            r = max(.5,h/300)*(1+(i%3==0)*.6)
            d.ellipse((x-r,y-r,x+r,y+r),fill=tuple(26+70*(i%5+1)//5+k for k in (0,4,16)))
        fade = Image.new("L",(1,h))
        for y in range(h):
            fade.putpixel((0,y),round(255*max(0,min(1,(h-y)/(h*.34)))**1.2))
        self.floor = Image.new("RGBA",(w,h),(18,21,27,255))
        self.floor.putalpha(ImageChops.invert(fade.resize((w,h))))
        tint = Image.new("RGB",(96,1))
        for x in range(96):
            tint.putpixel((x,0),blend(x/95))
        self.tint = tint.resize((w,h),Image.Resampling.BICUBIC)
        self.glider = glider

    def at(self,t):
        """Where the glider is after that part of the way: a long, shallow glide."""
        t = min(1,max(0,t))
        return self.w*(.12+.76*t),self.h*(.30+.30*(t**1.7)+.035*math.sin(t*9.5))

    def frame(self,turn,level=.5,way=None):
        out = self.night.copy()
        w = math.tau*turn
        for back in (1,0):
            data = bytearray(self.cols*self.rows)
            for x in range(self.cols):
                foot = (24 if back else 31)+3.4*math.sin(x*.075+w+back*2.2)+1.8*math.sin(x*.19-2*w+back)
                fold = .5+.5*math.sin(x*.31+3*w+back*1.7+1.4*math.sin(x*.09-w))
                tall = (15+13*fold)*(.75 if back else 1)
                bright = (90 if back else 165)*(.45+.55*fold)*(.35+.65*level)
                for y in range(max(0,int(foot-tall)),min(self.rows,int(foot)+3)):
                    k = (y-foot+tall)/tall if y<=foot else max(0,1-(y-foot)/2.5)
                    if k>0:
                        data[y*self.cols+x] = round(bright*min(1,k)**1.8)
            veil = Image.frombytes("L",(self.cols,self.rows),bytes(data)).resize((self.w,self.h),Image.Resampling.BICUBIC)
            sheet = self.tint.convert("RGBA")
            sheet.putalpha(veil)
            out.alpha_composite(sheet)
        out.alpha_composite(self.floor)
        if way is not None:
            self.path(out,way)
        return out

    def path(self,out,way):
        """The way flown so far is a line of light. What is left is dots."""
        k = 2
        layer = Image.new("RGBA",(self.w*k,self.h*k))
        d = ImageDraw.Draw(layer)
        unit = self.h/150*k
        spots = [tuple(v*k for v in self.at(i/120)) for i in range(121)]
        for i,(x,y) in enumerate(spots):
            t = i/120
            if t>way:
                if i%3==0:
                    r = .9*unit
                    d.ellipse((x-r,y-r,x+r,y+r),fill=(214,222,245,70))
            elif i:
                d.line((*spots[i-1],x,y),fill=(*lit(blend(t),.5),round(60+170*(t/max(way,.01))**1.5)),width=round(2*unit))
        for i in range(self.stops):
            t = i/max(1,self.stops-1)
            x,y = (v*k for v in self.at(t))
            r = (3.4 if t<=way+.01 else 2.6)*unit
            d.ellipse((x-r,y-r,x+r,y+r),fill=(*lit(blend(t),.6),255) if t<=way+.01 else (120,130,156,255))
        out.alpha_composite(layer.resize((self.w,self.h),Image.Resampling.LANCZOS))
        if self.glider:
            x,y = self.at(way)
            g = self.glider
            out.alpha_composite(g,(max(0,round(x-g.width*.5)),max(0,round(y-g.height*.5))))
