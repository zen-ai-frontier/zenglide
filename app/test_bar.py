"""Packaged interface, generated signals and mocked replies only."""
import os
import pretend  # noqa: F401  before anything that looks for the user's folder
import sys,time,statistics,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import tkinter as tk

sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
from system import aware
from desktop import Desktop,USER
from bar import dock


class Layout(unittest.TestCase):
    def test_sizes(self):
        for width,dpi in ((800,1),(1024,1.25),(1366,1.5),(1920,1.25),(2560,1.75),(3840,2)):
            for size in (212,448):
                w = round(size*dpi)
                left,right = 35,width-50
                xs = [dock(left,right,w,dpi,i) for i in [-2000,None,5000]]
                self.assertEqual(xs,sorted(xs))
                self.assertGreaterEqual(xs[0],left)
                self.assertLessEqual(xs[2]+w,right)
                self.assertLessEqual(abs(xs[1]+w/2-(right+left)/2),1)

    def test_every_word_of_any_answer(self):
        from answers import wrap
        from PIL import ImageFont
        import system
        font = ImageFont.truetype(system.REGULAR,18)
        for text in ("Short.","word "*200,"字"*300,"https://example.com/"+"a"*400,"One line\nand another","W"*980,"A multilingual test 中文 café 🌊 "*32,""):
            lines = wrap(text,font,330)
            self.assertEqual("".join("".join(x) for _,x in lines).replace(" ",""),"".join(text.split()))
            self.assertTrue(all(font.getlength(x)<=331 for _,x in lines))
            self.assertEqual([i for i,_ in lines],sorted(i for i,_ in lines))


class Bar(unittest.TestCase):
    def setUp(self):
        aware()
        self.root = tk.Tk()
        self.app = Desktop(self.root)
        self.panel = self.app.panel
        self.root.update()

    def tearDown(self):
        self.app.close()

    def pump(self,seconds):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.root.update()
            time.sleep(.004)

    def click(self,x,y):
        r = self.root
        for name in ("<Motion>","<ButtonPress-1>","<ButtonRelease-1>"):
            r.event_generate(name,x=round(x),y=round(y),rootx=round(x)+r.winfo_x(),rooty=round(y)+r.winfo_y())
            r.update()

    def test_drag(self):
        p,r = self.panel,self.root
        self.pump(.6)
        for dest,anchor in [(-500,0),(p.right+500,2),((p.left+p.right)//2,1)]:
            fx,fy = p.circle_at()
            start = round(p.x.x)
            r.event_generate("<ButtonPress-1>",x=round(fx),y=round(fy),rootx=start,rooty=20)
            r.event_generate("<B1-Motion>",x=round(fx),y=round(fy),rootx=dest,rooty=700)
            r.update()
            r.event_generate("<ButtonRelease-1>",x=round(fx),y=round(fy),rootx=dest,rooty=700)
            self.pump(.9)
            self.assertEqual(p.anchor,anchor)
            half = p.px(p.width.x)/2
            self.assertAlmostEqual(p.x.x,p.rest(anchor,p.width.x),delta=2)
            self.assertGreaterEqual(p.x.x-half,p.left)
            self.assertLessEqual(p.x.x+half,p.right)
            self.assertFalse(self.app.active)

    def test_every_button_by_click(self):
        p,app = self.panel,self.app
        self.root.unbind("<FocusOut>")      # Other suites may take the keyboard meanwhile.
        app.session = Mock(ready=True)
        app.session.service.name = "OpenRouter"
        self.pump(.7)
        with patch.object(app.voice,"start") as talk:
            self.click(*p.circle_at())
            self.assertEqual(talk.call_count,1)
            self.pump(1.5)                  # The bar opens out. Then the next button is where it will stay.
            self.click(*p.slot(p.buttons["mic"]))
            self.assertEqual(talk.call_count,2)
            self.pump(.7)
        with patch("shortcut.place",return_value=Path(__file__)):
            self.click(*p.slot(p.buttons["more"]))
        self.pump(.5)
        self.assertTrue(p.menu_open)
        opened = []
        items = p.items = [x._replace(act=(lambda n=x.label:opened.append(n)) if x.label!="What you can say" else p.help) for x in p.items]
        for index,(name,*_) in enumerate(items):
            p.turn("",0,items)
            p.menu_open = True
            self.pump(.5)
            a,b,r,_ = p.drop_box()
            left,top,wide,tall = p.cells()[index]
            self.click(a+p.px(left+wide/2),b+p.px(top+tall/2))
            self.pump(.2)
            if name=="What you can say":
                self.assertEqual((p.title,p.menu_open),("What you can say",True))
        self.assertEqual(opened,["Settings","Projects","History","Hide","Quit"])
        p.close_menu()
        p.line.set("hello")
        self.pump(.6)
        with patch("bar.submit") as submit:
            self.click(*p.slot(p.buttons["send"]))
            submit.assert_called_once()
        p.line.set("")
        app.active = True
        self.pump(.8)
        self.click(*p.slot(p.buttons["stop"]))
        self.assertFalse(app.active)
        self.pump(.8)
        with patch.object(app,"close") as close:
            self.click(*p.slot(p.buttons["close"]))
            close.assert_not_called()       # X only puts it away. Quit is in the menu.
        self.assertTrue(p.tucked)

    def test_slow_click_still_lands(self):
        p,r = self.panel,self.root
        self.app.session = Mock(ready=True)
        self.pump(.7)
        for name in ("more","mic"):
            p.close_menu()
            p.focused = False
            self.pump(.6)
            x,y = [round(v) for v in p.slot(p.buttons[name])]
            with patch.object(p,"press") as press:
                r.event_generate("<ButtonPress-1>",x=x,y=y,rootx=x+r.winfo_x(),rooty=y+r.winfo_y())
                self.pump(.5)
                r.event_generate("<ButtonRelease-1>",x=x,y=y,rootx=x+r.winfo_x(),rooty=y+r.winfo_y())
                r.update()
                press.assert_called_once_with(name)

    def test_stop_click_never_closes(self):
        p,app = self.panel,self.app
        self.pump(.6)
        with patch.object(app,"close") as close:
            for early in (True,False):
                app.active = True
                self.pump(.5)
                x,y = p.slot(p.buttons["stop"])
                if early:  # The takeover hook ends the turn before Tk sees the press.
                    app.finish("Stopped · You took control")
                self.click(x,y)
                self.click(x,y)
                self.assertFalse(app.active)
            close.assert_not_called()

    def test_typing(self):
        p,r = self.panel,self.root
        p.grab()
        self.pump(.2)
        def keys(*names):
            for name in names:
                r.event_generate(name)
            r.update()
        keys("<h>","<e>","<y>","<space>","<y>","<o>","<u>")
        self.assertEqual(p.line.get(),"hey you")
        keys("<BackSpace>","<Left>","<Left>","<X>")
        self.assertEqual(p.line.get(),"hey Xyo")
        keys("<Control-a>","<z>")
        self.assertEqual(p.line.get(),"z")
        keys("<Escape>")
        self.assertEqual(p.line.get(),"")

    def test_smooth_enough(self):
        self.app.active = True
        self.app.turn = Mock(stage="Thinking")
        self.pump(.4)
        n = self.panel.frames
        self.pump(1)
        self.app.turn = None
        self.assertGreater(self.panel.frames-n,30)

    def test_moves_off_the_target(self):
        p = self.panel
        self.pump(.6)
        x,y = round(p.x.x),p.top+p.px(16)
        p.avoid(x,y+400)
        self.assertEqual(p.anchor,1)
        p.avoid(x,y)
        self.assertNotEqual(p.anchor,1)
        self.assertGreater(abs(p.x.x-x),p.px(p.width.x)/2)

    def test_the_first_minute(self):
        """After signing in there are three things to try, each one click away."""
        p,app = self.panel,self.app
        app.session = Mock(ready=True)
        app.session.service.name = "your ChatGPT plan"
        with patch.object(app,"enable_ai"),patch.object(app,"tell") as tell:
            app.connected()
            self.pump(.7)
            self.assertEqual((len(p.items),p.menu_open),(3,True))
            a,b,r,_ = p.drop_box()
            self.click((a+r)/2,b+p.px(10+46*.5))
            self.pump(.3)
            tell.assert_called_once_with(p.tries[0][0])
        with patch("shortcut.place",return_value=Path("nowhere")),patch("shortcut.add") as add:
            p.menu()
            self.assertEqual([i[0] for i in p.items],["Settings","Projects","What you can say","History",{"nt":"Add to Start menu","darwin":"Add to Applications"}.get("nt" if os.name=="nt" else sys.platform,"Add to apps menu"),"Hide","Quit"])
            p.pin()
            add.assert_called_once()

    def test_dots_leave_the_slim_bar_alone(self):
        p,app = self.panel,self.app
        app.session = Mock(ready=True)
        p.focused = False
        self.pump(1)
        self.assertLess(p.out.x,.05)
        for anchor in (0,2,1):
            p.anchor = anchor
            self.pump(.9)
            self.click(*p.slot(p.buttons["more"]))
            self.pump(.9)
            self.assertEqual((p.menu_open,p.slight),(True,True))
            self.assertLess(p.out.x,.05,"the circle and the typing box stay away")
            a,_,r,_ = p.drop_box()
            self.assertLess(r-a,p.px(240))
            self.assertGreaterEqual(p.x.x-p.W/2+a,p.left-1)
            self.assertLessEqual(p.x.x-p.W/2+r,p.right+1)
            self.click(*p.slot(p.buttons["more"]))
            self.pump(.6)
            self.assertFalse(p.menu_open)
            self.assertLess(p.out.x,.05,"and closing it does not open the bar")
        p.menu()
        p.over = None
        p.walk("Down")
        p.walk("Down")
        self.assertEqual(p.items[p.over[1]].label,p.items[1].label)
        p.settings()                        # a deeper page needs the room, but still not the bar
        self.pump(.8)
        self.assertLess(p.out.x,.05)
        self.assertGreater(p.wing.x,200)
        p.start_page()
        self.pump(.8)
        self.assertLess(p.wing.x,120)
        p.line.set("hello")                 # typing is a reason to open it
        self.pump(.8)
        self.assertEqual((p.slight,p.out.x>.9),(False,True))
        p.line.set("")
        p.close_menu()

    def test_menu_by_keyboard(self):
        p,opened = self.panel,[]
        p.menu()
        p.slight = False                    # the tiles of the whole bar
        with patch("shortcut.place",return_value=Path(__file__)):
            p.start_page()
        p.items = [x._replace(act=lambda n=x.label:opened.append(n)) for x in p.items]
        p.items = [x for x in p.items if x.label!="Connect your AI"]
        labels = [x.label for x in p.items]
        for keys,name in ((["Down"],"Settings"),(["Right","Right"],"What you can say"),(["Down"],"History"),(["Down"],"Hide"),(["Right"],"Quit"),(["Up"],"History"),(["Up"],"Projects"),(["Tab"],"What you can say")):
            for k in keys:
                p.walk(k)
            self.assertEqual(labels[p.over[1]],name)
        p.walk("Return")
        self.assertEqual(opened,["What you can say"])
        self.assertIsNone(p.hit(p.drop_box()[0]+1,p.drop_box()[3]+50))

    @unittest.skipUnless(os.name=="nt","tests the way Windows does it")
    def test_sign_by_the_clock(self):
        import tray
        from mark import icon
        got = []
        t = tray.Tray(got.append,icon)
        self.assertTrue(t.ready.wait(5))
        self.assertTrue(t.hwnd)
        for what in (0x202,0x205,0x200):            # a click, a right click, only moving over it
            tray.u.PostMessageW(t.hwnd,tray.CALL,1,what)
        t.close()
        self.assertEqual((got,t.there,t.thread.is_alive()),(["show","menu"],False,False),"and it is gone when Zenglide closes")
        p,app = self.panel,self.app
        p.close_menu()
        p.tuck(True)
        app.called("menu")
        self.assertEqual((p.tucked,p.menu_open),(False,True))

    @unittest.skipIf(sys.platform=="darwin","a Mac has no entries, only the app itself")
    def test_start_menu_entry(self):
        import shortcut,tempfile
        with tempfile.TemporaryDirectory(prefix="auro é ") as room:
            file = Path(room)/"Zenglide.lnk"
            shortcut.add(sys.executable,'-E -P "x y"',where=file)
            raw = file.read_bytes()
            self.assertIn('-E -P "x y"'.encode("utf-16le" if os.name=="nt" else "ascii"),raw)

    def test_marks(self):
        o = self.app.overlay
        o.draw("box",x=140,y=120,w=200,h=90)
        o.draw("circle",x=400,y=120,w=90,h=90)
        o.draw("arrow",x=110,y=280,x2=220,y2=210)
        self.assertEqual(o.ink.count,3)
        self.assertTrue(USER.IsWindowVisible(o.ink.layer.hwnd))
        o.clear()
        self.assertEqual(o.ink.count,0)


if __name__=="__main__":
    unittest.main(verbosity=2)

