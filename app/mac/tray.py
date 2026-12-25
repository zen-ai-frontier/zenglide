"""The small sign in the menu bar. It says Zenglide is on, and a click brings it back when it is hidden."""
import tkinter
import objc
from AppKit import NSApp,NSImage,NSStatusBar
from Foundation import NSObject
import quartz


class Listener(NSObject):
    def pressed_(self,_):
        event = NSApp().currentEvent()
        self.call("menu" if event is not None and event.type()==4 or event is not None and event.modifierFlags()&(1<<18) else "show")


class Tray:
    """call gets "show" for a click and "menu" for a right click."""
    def __init__(self,call,image,tip="Zenglide"):
        self.ear = Listener.alloc().init()
        self.ear.call = call
        self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(-2)
        button = self.item.button()
        button.setImage_(NSImage.alloc().initWithCGImage_size_(quartz.drawn(image(36)),(18,18)))
        button.setToolTip_(tip)
        button.setTarget_(self.ear)
        button.setAction_(objc.selector(self.ear.pressed_,signature=b"v@:@").selector)
        button.sendActionOn_(1<<2|1<<4)
        self.there = True
        tk = tkinter._default_root
        if tk:
            # A click on the sign in the Dock, and Command+Q or signing out, which must close us the way our own menu does.
            tk.createcommand("::tk::mac::ReopenApplication",lambda:call("show"))
            tk.createcommand("::tk::mac::Quit",lambda:call("quit"))

    def close(self):
        if self.there:
            self.there = False
            NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
