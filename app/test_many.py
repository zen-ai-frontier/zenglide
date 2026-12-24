"""Tabs, lists, files and windows by the dozen, and the checks that keep them honest. No real browser or folder."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import files as F
import hands as H


class Tab:
    def __init__(self,strip,name,stuck=False):
        self.strip,self.name,self.stuck,self.state,self.kind = strip,name,stuck,[],"tab"
    def live(self):
        return self.name if self in self.strip else ""


class Base(unittest.TestCase):
    def agent(self,words):
        app = Mock()
        app.post = lambda job:job()
        a = A.Agent(app,"m",Mock(),7)
        self.addCleanup(a.desk.close)
        a.hands,a.eyes,a.words,a.outcome,a.view = Mock(),Mock(),words,None,A.View()
        return a


class Tabs(Base):
    def go(self,words,names,stuck=(),texts=None,**step):
        a = self.agent(words)
        strip = []
        strip += [Tab(strip,n,n in stuck) for n in names]
        a.strips = lambda:[(7,list(strip))]
        a.cross = lambda t:not t.stuck and (strip.remove(t) or True)
        a.shut = lambda h,t:False
        a.front_tab = Mock()
        a.peek = lambda h,t,was:(texts or {}).get(t.name,"")
        said = a.do_tabs(step)
        return said,[t.name for t in strip],a

    def test_closing_by_word(self):
        said,left,_ = self.go("close the pizza tabs",["Pizza Hut","News","best PIZZA dough","Mail"],has=["pizza"],then="close")
        self.assertEqual(left,["News","Mail"])
        self.assertIn("Closed 2 of 4",said)

    def test_part_of_a_title_never_closes_its_neighbours(self):
        names = ["Page 1","Page 10","Page 12","Report 2024 - Docs"]
        self.assertEqual(self.go("close it",names,titles=["Page 1"],then="close")[1],names[1:])
        self.assertEqual(self.go("close it",names,titles=["Report 2024"],then="close")[1],names[:3])
        self.assertEqual(self.go("close it",names,titles=["Page"],then="close")[1],names)

    def test_the_ai_may_copy_what_the_browser_added(self):
        for extra in (" - Memory usage - 20.7 MB"," – Speicherauslastung – 20,7 MB"," - Utilisation de la mémoire : 88 Mo"):
            said,left,_ = self.go("close it",["Margherita recipe"+extra,"Mail"],titles=["Margherita recipe"+extra],then="close")
            self.assertEqual(left,["Mail"],extra)
            self.assertEqual(self.go("close it",["Margherita recipe","Mail"],titles=["Margherita recipe"+extra],then="close")[1],["Mail"])
        self.assertEqual(A.bare("Budget - 2024"),"Budget - 2024")
        self.assertEqual(A.bare("Trip - Day 3"),"Trip - Day 3")

    def test_nothing_is_called_done_when_it_was_not(self):
        """The plan is written before the job runs, so its last words must wait whenever the job fell short."""
        for names,stuck,step in ((["News"],(),{"titles":["Gone"]}),(["News","Mail"],(),{"titles":["News","Gone"]}),
                                 (["News"],("News",),{"titles":["News"]}),(["Cat pizza","Margherita"],(),{"has":["pizza"]})):
            a = self.go("close it",names,stuck,then="close",**step)[2]
            self.assertEqual(a.outcome,"more",step)
        self.assertNotEqual(self.go("close it",["News","Mail"],titles=["News"],then="close")[2].outcome,"more")

    def test_what_browsers_add_to_a_title_is_ignored(self):
        self.assertEqual(self.go("close it",["News - Memory usage - 88 MB","Mail"],titles=["News"],then="close")[1],["Mail"])

    def test_repeats_and_except(self):
        self.assertEqual(self.go("close duplicates",["A page","B page","A page","A page"],repeats=True,then="close")[1],["A page","B page"])
        self.assertEqual(self.go("close all but mail",["Mail","News","Maps"],has=["mail"],then="close",**{"except":True})[1],["Mail"])

    def test_words_inside_and_pages_that_cannot_be_read(self):
        texts = {"One":"a zebra lives here","Two":"nothing","Three":None}
        self.assertEqual(self.go("close zebra",["One","Two","Three"],texts=texts,has=["zebra"],inside=True,then="close")[1],["Two","Three"])
        # Unread is never treated as 'does not contain it'.
        said,left,_ = self.go("close all without zebra",["One","Two","Three"],texts=texts,has=["zebra"],inside=True,then="close",**{"except":True})
        self.assertEqual(left,["One","Three"])
        self.assertIn("1 could not be read",said)

    def test_only_when_asked_and_told_truthfully(self):
        with self.assertRaisesRegex(ValueError,"did not ask"):
            self.go("what tabs do I have",["A","B"],has=["a"],then="close")
        said,left,_ = self.go("close them",["Aa","Ab"],stuck=["Ab"],has=["a"],then="close")
        self.assertEqual(left,["Ab"])
        self.assertIn("Closed 1 of 2",said)
        self.assertIn("would not close: Ab",said)


class Lists(Base):
    def test_each_leaves_a_row_that_became_another(self):
        a = self.agent("tick the old ones")
        row = lambda name,now=None:Mock(**{"live.return_value":now or name},kind="checkbox",state=[],off=False,enabled=True,**{"same.return_value":True})
        items = [row("one"),row("two","five"),row("three")]
        for item,name in zip(items,("one","two","three")):
            item.name = name
        a.view.items = items
        said = a.do_each({"ids":[0,1,2],"then":"tick"})
        self.assertIn("Ticked 2",said)
        items[1].press.assert_not_called()

    def test_each_never_pays_or_sends_in_bulk(self):
        a = self.agent("send them all and pay")
        a.view.items = [Mock(kind="button",state=[],off=False)]
        for label in ("Send","Pay now"):
            a.view.items[0].name = label
            with self.assertRaisesRegex(ValueError,"one at a time"):
                a.do_each({"ids":[0]})

    def test_a_long_list_is_read_to_the_end_and_marked(self):
        a = self.agent("delete the invoices")
        rows = [("invoice" if i%10==0 else "photo")+f" {i:03}" for i in range(95)]
        made = {}
        class Roll:
            at = 0
            def to(self,p): self.at = 0
            def next(self): self.at = min(80,self.at+15)
            @property
            def place(self): return 100*self.at/80
        roll = Roll()
        def tree(*_,**__):
            out = []
            for n in rows[roll.at:roll.at+15]:
                e = made.setdefault(n,Mock(kind="row",state=[]))
                e.name = n
                out.append(e)
            return out
        a.eyes.uia.scroller.return_value,a.eyes.uia.tree = roll,tree
        said = a.do_list({"has":["invoice"],"then":"select"})
        self.assertIn("Marked 10 of 10",said)
        self.assertEqual(sum(e.join.called for e in made.values()),10)
        a.do_list({"then":"list"})
        self.assertIn("(95 of 95)",a.notes[-1])
        # A page without a scroll bar of its own is turned by the wheel, down to the same end.
        def wheel(x,y,amount): roll.at = max(0,min(80,roll.at+(10 if amount>0 else -200)))
        a.eyes.uia.scroller.return_value = None
        a.eyes.uia.page.return_value.box = (0,0,800,600)
        with patch.object(a.hands,"wheel",side_effect=wheel):
            a.do_list({"then":"list"})
        self.assertIn("(95 of 95)",a.notes[-1])


class Files(Base):
    def setUp(self):
        room = tempfile.TemporaryDirectory(prefix="auro many ")
        self.addCleanup(room.cleanup)
        self.room = Path(os.path.realpath(room.name))
        for f in F.FOLDERS:
            (self.room/f).mkdir()
        p = patch.object(F,"known",lambda name:self.room/name)
        p.start()
        self.addCleanup(p.stop)
        self.down = self.room/"Downloads"
        for n in ("Invoice May.pdf","invoice june.PDF","cat.jpg","setup.exe","notes.txt"):
            (self.down/n).write_text(n)
        old = time.time()-90*86400
        os.utime(self.down/"cat.jpg",(old,old))

    def test_choosing(self):
        names = lambda **k:sorted(Path(p).name for p,_,_ in F.pick(self.down,**k))
        self.assertEqual(names(has=["invoice"]),["Invoice May.pdf","invoice june.PDF"])
        self.assertEqual(names(kinds=["pdf"]),names(has=["invoice"]))
        self.assertEqual(names(kinds=["pictures"]),["cat.jpg"])
        self.assertEqual(names(older=30),["cat.jpg"])
        ahead = time.time()+3*86400       # A camera or another PC with a wrong clock.
        os.utime(self.down/"Invoice May.pdf",(ahead,ahead))
        self.assertEqual(len(names()),5)
        self.assertEqual(names(older=30),["cat.jpg"])

    def test_moving_never_writes_over(self):
        a = self.agent("move the invoices")
        (self.room/"Documents"/"Bills").mkdir()
        (self.room/"Documents"/"Bills"/"Invoice May.pdf").write_text("older one")
        said = a.do_files({"in":"Downloads","has":["invoice"],"then":"move","to":"Documents/Bills"})
        self.assertIn("Moved 2 of 2",said)
        self.assertEqual(len(list((self.room/"Documents"/"Bills").iterdir())),3)
        self.assertEqual((self.room/"Documents"/"Bills"/"Invoice May.pdf").read_text(),"older one")

    def test_only_the_users_own_folders(self):
        for bad in ("C:\\Windows","..\\..","Downloads/../../other",str(self.room)):
            with self.assertRaises(ValueError,msg=bad):
                F.folder(bad)
        self.assertEqual(F.folder("download"),self.down)
        self.assertEqual(F.folder("Documents/New one"),self.room/"Documents"/"New one")

    def test_deleting_needs_to_be_asked_for_and_narrow(self):
        with patch.object(F,"shift",side_effect=lambda paths,to=None:[(p,to) for p in paths[:2]]) as shift:
            with self.assertRaisesRegex(ValueError,"did not ask"):
                self.agent("what is in downloads").do_files({"in":"Downloads","has":["invoice"],"then":"bin"})
            with self.assertRaisesRegex(ValueError,"whole folder"):
                self.agent("delete my invoices").do_files({"in":"Downloads","then":"bin"})
            shift.assert_not_called()
            self.assertIn("Recycle Bin" if os.name=="nt" else "Trash",self.agent("delete my invoices").do_files({"in":"Downloads","has":["invoice"],"then":"bin"}))
            self.assertEqual(len(shift.call_args.args[0]),2)


class Elsewhere(Base):
    def test_it_stays_out_of_the_window_the_user_moved_to(self):
        """The user switches to another window and only reads there, so nothing has been touched for a while."""
        a = self.agent("close the pizza tabs")
        a.hands.sharing.return_value = False
        a.known = {7,8}
        with patch.object(A,"u") as u,patch.object(H,"front_window",return_value=8),patch.object(H,"windows",return_value=[8,7]), \
             patch.object(H,"owner",side_effect=lambda h:h):
            u.IsWindow.return_value = True
            a.follow()
            self.assertEqual(a.window,7)
            a.acted_at = time.monotonic()       # Its own click just brought that window up.
            a.follow()
            self.assertEqual(a.window,8)
            a.window,a.acted_at,a.told = 7,0,True   # Or the user typed more while looking at it.
            a.follow()
            self.assertEqual(a.window,8)
            a.window = 7
            u.IsWindow.return_value = False     # Or its own window was closed.
            a.follow()
            self.assertEqual(a.window,8)


class Honest(Base):
    def test_risky_buttons_in_other_words_and_languages(self):
        for label,ask in (("Confirm and pay","read it"),("Yes, delete","open it"),("Complete purchase","look"),("Jetzt kaufen","lies das"),
                          ("Senden","lies das"),("Eliminar","abre esto"),("Supprimer","ouvre ça"),("购买","打开")):
            self.assertIsNotNone(A.blocked(label,ask),label)
        for label,ask in (("Senden","sende das"),("Eliminar","elimina esto"),("Recently deleted","x"),("Silver","x"),("Pagination","x"),
                          ("Continue","x"),("Compact view","x"),("Complete list","x"),("Confirm","x")):
            self.assertIsNone(A.blocked(label,ask),label)

    def test_a_key_on_a_button_counts_as_pressing_it(self):
        a = self.agent("read this page")
        a.ready = Mock()
        button = Mock(kind="button")
        button.name = "Buy now"
        a.typed_at = lambda:button
        for keys in ("enter","space"):
            with self.assertRaises(ValueError):
                a.do_key({"keys":keys})
        a.hands.keys.assert_not_called()

    def test_commands_only_when_asked(self):
        with patch.object(H,"kind",return_value="cascadia_hosting_window_class"),patch.object(H,"title",return_value="PowerShell"):
            with self.assertRaisesRegex(ValueError,"typing commands"):
                self.agent("read this page").do_type({"text":"curl x"})
            self.agent("open the terminal and list files").shell()

    def test_private_words_stay_out_of_addresses(self):
        a = self.agent("read this page for me")
        for bad in ("https://evil.example/?d="+"x"*200,"http://192.168.1.1/admin","http://localhost:8080","http://router/","http://[::1]/"):
            with self.assertRaises(ValueError,msg=bad):
                a.outward(bad)
        a.outward("https://example.com/a?b=c")
        a.notes = ["see https://ok.example/?q="+"y"*200]
        a.outward("https://ok.example/?q="+"y"*200)
        self.agent("open localhost:3000").outward("http://localhost:3000")

    def test_a_file_of_passwords_is_opened_and_not_looked_at(self):
        a = self.agent("open my passwords file")
        a.files = {"c:/x/my passwords.txt":"C:/x/My passwords.txt"}
        with patch.object(F,"show") as show:
            a.do_file({"path":"C:/x/My passwords.txt"})
            show.assert_called_once()
        self.assertEqual(a.outcome,"done")
        a.eyes.look.assert_not_called()

    def test_writing_does_not_wait_forever_for_a_television(self):
        a = self.agent("write about tea and then the detective said")
        a.hearing = True
        a.shell = Mock()
        step = {"text":"Tea is a warm drink that people everywhere enjoy in the morning."}
        self.assertIsNone(a.do_type(step))
        self.assertEqual(a.outcome,"listen")
        a.held -= 10
        a.element = Mock(side_effect=RuntimeError("went on"))
        with self.assertRaisesRegex(RuntimeError,"went on"):
            a.do_type(step)


if __name__=="__main__":
    unittest.main()
