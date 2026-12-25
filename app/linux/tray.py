"""The small sign next to the clock, for desktops that show one. A click brings Zenglide back when it is hidden."""
import os
import threading
import time
from jeepney import DBusAddress,HeaderFields,MessageType,new_error,new_method_call,new_method_return
from jeepney.io.blocking import open_dbus_connection

FACE = "org.kde.StatusNotifierItem"


class Tray:
    """Lives on its own thread. call gets "show" for a click and "menu" for a right click."""
    def __init__(self,call,image,tip="Zenglide"):
        self.call,self.image,self.tip = call,image,tip
        self.there,self.done,self.ready = False,False,threading.Event()
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def signs(self):
        out = []
        for n in (22,32,48):
            im = self.image(n).convert("RGBA").resize((n,n))
            out.append((n,n,b"".join(bytes((a,r,g,b)) for r,g,b,a in im.getdata())))
        return out

    def run(self):
        line = None
        try:
            line = open_dbus_connection()
            name = f"{FACE}-{os.getpid()}-1"
            main = DBusAddress("/org/freedesktop/DBus","org.freedesktop.DBus","org.freedesktop.DBus")
            line.send_and_get_reply(new_method_call(main,"RequestName","su",(name,4)),timeout=3)
            watcher = DBusAddress("/StatusNotifierWatcher","org.kde.StatusNotifierWatcher","org.kde.StatusNotifierWatcher")
            self.facts = {"Category":("s","ApplicationStatus"),"Id":("s","zenglide"),"Title":("s","Zenglide"),"Status":("s","Active"),"WindowId":("i",0),"IconName":("s",""),
                          "IconPixmap":("a(iiay)",self.signs()),"ToolTip":("(sa(iiay)ss)",("",[],self.tip,"")),"ItemIsMenu":("b",False)}
            ask = lambda:line.send(new_method_call(watcher,"RegisterStatusNotifierItem","s",(name,)))
            ask()
            asked = time.monotonic()
            while not self.done:
                try:
                    message = line.receive(timeout=.5)
                except TimeoutError:
                    if time.monotonic()-asked>30:       # The panel may have been started again.
                        ask()
                        asked = time.monotonic()
                    continue
                if message.header.message_type==MessageType.method_return:
                    self.there = True
                    self.ready.set()
                elif message.header.message_type==MessageType.error:
                    self.there = False
                    self.ready.set()
                elif message.header.message_type==MessageType.method_call:
                    line.send(self.answer(message))
        except Exception:
            self.there = False              # No panel of that kind. The shortcut still brings it back.
        finally:
            self.ready.set()
            if line:
                line.close()

    def answer(self,message):
        method,body = message.header.fields.get(HeaderFields.member),message.body
        if method=="GetAll":
            return new_method_return(message,"a{sv}",(self.facts,))
        if method=="Get" and body[1] in self.facts:
            return new_method_return(message,"v",(self.facts[body[1]],))
        if method in ("Activate","SecondaryActivate","ContextMenu"):
            self.call("menu" if method=="ContextMenu" else "show")
            return new_method_return(message)
        if method=="Scroll":
            return new_method_return(message)
        return new_error(message,"org.freedesktop.DBus.Error.UnknownMethod")

    def close(self):
        self.done = True
        self.thread.join(1)
