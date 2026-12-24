"""The small signs in the menus. Windows has them in a font."""
from PIL import ImageFont


def icons(size):
    """Windows 11 calls its icon font one thing and Windows 10 another. The signs used are in both."""
    try:
        return ImageFont.truetype("SegoeIcons.ttf",size)
    except OSError:
        return ImageFont.truetype("segmdl2.ttf",size)


def glyph(draw,middle,sign,font,fill):
    """One sign, around the middle of a square picture."""
    draw.text((middle,middle),sign,font=font,fill=fill,anchor="mm")
