"""What the Mac parts share: how big a point is, what is on the screen, and permission."""
import functools
import objc
import Quartz as Q
import ApplicationServices as A
from AppKit import NSRunningApplication,NSScreen

Q_ALL = Q.kCGWindowListOptionOnScreenOnly|Q.kCGWindowListExcludeDesktopElements
objc.loadBundleFunctions(objc.loadBundle("HIServices",{},bundle_path="/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework"),globals(),
                         [("_AXUIElementGetWindow",b"i^{__AXUIElement=}o^I")])
number_of = globals().get("_AXUIElementGetWindow")


@functools.cache
def dots():
    """Screen dots in one point, 2 on nearly every Mac. The whole app counts in dots, as it does on Windows, and the Mac's own functions in points."""
    screen = NSScreen.screens()[0] if NSScreen.screens() else None
    return float(screen.backingScaleFactor()) if screen else 1.


def height():
    """Points from the top of the main screen to its bottom. The Mac counts windows from below."""
    return NSScreen.screens()[0].frame().size.height


def trusted():
    return bool(A.AXIsProcessTrusted())


def seeing():
    return bool(Q.CGPreflightScreenCaptureAccess())


@functools.lru_cache(256)
def app(pid):
    """(bundle id, name, path) of a running program."""
    a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if a is None:
        return "","",""
    url = a.bundleURL()
    return str(a.bundleIdentifier() or ""),str(a.localizedName() or ""),str(url.path()) if url else ""


def picture(image):
    """A CGImage as a PIL picture."""
    from PIL import Image
    w,h = Q.CGImageGetWidth(image),Q.CGImageGetHeight(image)
    if not w or not h:
        return None
    room = bytearray(w*h*4)
    ctx = Q.CGBitmapContextCreate(room,w,h,8,w*4,Q.CGColorSpaceCreateDeviceRGB(),Q.kCGImageAlphaPremultipliedLast)
    Q.CGContextDrawImage(ctx,Q.CGRectMake(0,0,w,h),image)
    del ctx
    return Image.frombytes("RGBA",(w,h),bytes(room)).convert("RGB")


def drawn(image):
    """A PIL picture as a CGImage."""
    from Foundation import NSData
    raw = image.convert("RGBa").tobytes()
    data = NSData.dataWithBytes_length_(raw,len(raw))
    return Q.CGImageCreate(image.width,image.height,8,32,image.width*4,Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB),Q.kCGImageAlphaPremultipliedLast,
                           Q.CGDataProviderCreateWithCFData(data),None,False,Q.kCGRenderingIntentDefault)
