"""Everyday sense: what 'open X' means, going to a tab that is open already, and what is learned from it. No real browser, no AI."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).parent/"dist"/"Zenglide.pyzw"))
import agent as A
import habits
import hands as H
import notes as N
import sense

CHROME = r"C:\Chrome\chrome.exe"


class Kept(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        for target,name,new in ((N,"FILE",Path(room.name)/"notes.json"),):
            p = patch.object(target,name,new)
            p.start()
            self.addCleanup(p.stop)


class Names(unittest.TestCase):
    def test_what_a_name_means(self):
        for said,name,browser,new,web in (("gmail","Gmail","",False,False),("Gmail in Chrome","Gmail","chrome.exe",False,True),("the reddit website","Reddit","",False,True),
                                          ("google docs in a new tab","Google Docs","",True,False),("chess.com","Chess.com","",False,True),("yt","YouTube","",False,False),
                                          ("my gmail in a new tab in edge","Gmail","msedge.exe",True,True)):
            p = sense.place(said)
            self.assertEqual((p.name,p.browser,p.new,p.web,bool(p.url)),(name,browser,new,web,True),said)
        self.assertEqual(sense.place("bbc.co.uk").url,"https://bbc.co.uk")
        self.assertTrue(sense.place("the whatsapp app").app)
        for said in ("notepad","photos","the second link","my cv","report.docx","mail","settings"):
            self.assertEqual(sense.place(said).url,"",said)

    def test_whole_searches(self):
        for said,site,what in (("search cats on youtube","YouTube","cats"),("Google best pizza dough","Google","best pizza dough"),
                               ("can you search Amazon for a usb c cable please","Amazon","a usb c cable"),("directions to Heathrow","Google Maps","Heathrow")):
            self.assertEqual(sense.search(said)[:2],(site,what),said)
        for said in ("google docs","youtube music","search youtube for lofi and play the first one","search this on google","search for my cv","find the report","google it",
                     "look up from your phone"):
            self.assertIsNone(sense.search(said),said)
        self.assertEqual(sense.search("search for lofi","YouTube")[2],"https://www.youtube.com/results?search_query=lofi")
        self.assertIsNone(sense.search("search for invoices in my downloads","Google"))
        self.assertIn("a%26b%23c",sense.search("search a&b#c on google")[2])

    def test_what_to_look_up(self):
        for said,what in (("research whether creatine helps memory","creatine helps memory"),("Can you do some research on heat pumps and write a report in Word","heat pumps"),
                          ("look into the history of tea please","the history of tea")):
            self.assertEqual(sense.topic(said),what)
        for said in ("research this","look into it","write my research paper","find my research notes","look into my downloads folder"):
            self.assertIsNone(sense.topic(said),said)

    def test_a_tab_is_the_site_not_an_article_about_it(self):
        for site,title in (("Gmail","Inbox (3) - a@b.com - Gmail"),("YouTube","(2) Lofi - YouTube"),("X","(1) Home / X"),("WhatsApp","(4) WhatsApp"),("Netflix","Netflix"),
                           ("Reddit","Reddit - The heart of the internet"),("Google Drive","My Drive - Google Drive")):
            self.assertTrue(sense.titled(site,title),title)
        for site,title in (("Gmail","How to use Gmail - Wikipedia"),("Google","cats - Google Search"),("X","Solve for x - Khan Academy"),("YouTube","YouTube Music"),("Gmail","")):
            self.assertFalse(sense.titled(site,title),title)

    def test_every_address_is_sound(self):
        for name,(url,_,_) in sense.SITES.items():
            self.assertRegex(url,r"^https://[\w./-]+$",name)
            self.assertEqual(sense.of(url),name,url)
        self.assertEqual(sense.of("gmail.com"),"Gmail")
        self.assertIsNone(sense.of("https://www.youtube.com/watch?v=1"))
        self.assertIsNone(sense.of("https://github.com/someone/thing"))
        self.assertLessEqual(set(sense.FIND),set(sense.SITES))

    def test_being_put_right(self):
        for said,group in (("no, in chrome","browser"),("No I meant the website","web"),("not that, the app","app"),("nah in a new tab","web"),("i meant in the browser","web")):
            found = sense.RIGHT.match(said)
            self.assertTrue(found and found[group],said)
        for said in ("no","no thanks","the app","in chrome open gmail","I want the red one"):
            self.assertIsNone(sense.RIGHT.match(said),said)


class Opening(Kept):
    def agent(self,apps=(),tabs=(),window=None,browsers=((5,CHROME),)):
        app = Mock()
        app.apps = H.Apps(load=False)
        app.apps.names = {H.plain(n):(n,i) for n,i in ((x if isinstance(x,tuple) else (x,x)) for x in apps)}
        app.apps.launch = Mock()
        app.latest = None
        a = A.Agent(app,"m",Mock(),window)
        a.hands,a.eyes,a.view = Mock(),Mock(),A.View()
        self.tabs = [Mock(state=["selected"] if i==0 else []) for i,_ in enumerate(tabs)]
        for t,name in zip(self.tabs,tabs):
            t.name = name
        a.eyes.uia.tabs.return_value = self.tabs
        self.opened = []
        def browse(url,path="",fresh=False):
            self.opened.append((url,path))
            self.front = 77
        self.front = None
        for name,new in (("browsers",lambda only="":[b for b in browsers if not only or b[1].lower().endswith(only)]),("windows",lambda:[h for h,_ in browsers]),
                         ("title",lambda h:"New Tab - Google Chrome"),("front_window",lambda:self.front),("installed",lambda exe:"X:\\"+exe),("kind",lambda h:"")):
            p = patch.object(H,name,new)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(A,"browse",browse)
        p.start()
        self.addCleanup(p.stop)
        a.open = Mock(side_effect=lambda name,app:None)
        return a

    def test_gmail_is_a_website_and_never_the_mail_app(self):
        a = self.agent(["Mail","Google Chrome"])
        self.assertTrue(a.quick("Hey, open Gmail please"))
        self.assertEqual(self.opened,[("https://mail.google.com/",CHROME)])
        a.open.assert_not_called()
        self.assertIsNone(a.app.apps.find("gmail"),"a near miss may not land on another app")
        self.assertEqual(a.app.apps.find("chrone")[0] if a.app.apps.find("chrone") else None,None)

    def test_a_tab_that_is_open_is_not_opened_twice(self):
        a = self.agent([],["News","Inbox (2) - me - Gmail"])
        self.assertTrue(a.quick("open gmail"))
        self.assertEqual(self.opened,[])
        self.tabs[1].press.assert_called_once()
        a = self.agent([],["Inbox (2) - me - Gmail"])
        a.quick("open gmail in a new tab")
        self.assertEqual(len(self.opened),1)

    def test_the_model_opens_sites_the_same_way(self):
        a = self.agent(["Mail"])
        a.words = "check whether Sam wrote back on gmail in edge"
        a.perform({"do":"open","app":"Gmail"})
        self.assertEqual(self.opened,[("https://mail.google.com/","X:\\msedge.exe")])
        a = self.agent([],["Inbox - me - Gmail"])
        a.words = "any new mail"
        a.perform({"do":"url","url":"https://mail.google.com"})
        self.assertEqual(self.opened,[])

    def test_an_installed_app_wins_until_the_user_says_otherwise(self):
        a = self.agent(["WhatsApp"])
        a.quick("open whatsapp")
        self.assertEqual((a.open.call_count,self.opened),(1,[]))
        self.assertTrue(a.quick("no, in chrome"))
        self.assertEqual(self.opened,[("https://web.whatsapp.com/",CHROME)])
        a = self.agent(["WhatsApp"])
        a.quick("open whatsapp")
        self.assertEqual((a.open.call_count,len(self.opened)),(0,1),"told once is enough")
        a.quick("open the whatsapp app")
        self.assertEqual(a.open.call_count,1)

    def test_chromes_own_links_are_tabs_while_it_is_open(self):
        a = self.agent([("YouTube","Chrome._crx_agimnkijcaahngcdmfeangaknmldooml")])
        a.quick("open youtube")
        self.assertEqual((a.open.call_count,len(self.opened)),(0,1))

    def test_one_breath(self):
        a = self.agent(["Google Chrome"])
        self.assertTrue(a.quick("open youtube and search for lofi beats"))
        self.assertEqual(self.opened[-1][0],"https://www.youtube.com/results?search_query=lofi+beats")
        self.assertEqual(len(self.opened),1,"straight to the results")
        self.assertTrue(a.quick("open chrome and go to bbc.co.uk"))
        self.assertEqual((a.open.call_count,self.opened[-1][0]),(1,"https://bbc.co.uk"))
        self.assertFalse(a.quick("open gmail and reply to Sam"),"the rest needs thinking")
        self.assertTrue(a.quick("open my downloads folder"))
        for text in ("open the second link","open the file","close gmail","don't open gmail"):
            self.assertFalse(a.quick(text),text)
        a.level = "every"
        self.assertFalse(a.quick("open gmail"))

    def test_my_email_once_it_is_known(self):
        a = self.agent(["Mail"])
        self.assertFalse(a.quick("open my email"),"nobody knows yet which one")
        for _ in range(3):
            a.quick("open gmail")
        self.opened.clear()
        self.assertTrue(a.quick("open my email"))
        self.assertEqual(self.opened[0][0],"https://mail.google.com/")


class Habits(Kept):
    def test_learned_shown_and_taken_back(self):
        for _ in range(3):
            habits.saw("Gmail","web")
        habits.saw("Notepad","app")
        self.assertEqual(habits.usual("mail"),"Gmail")
        self.assertEqual([x for _,x in habits.lines()],["Your mail is Gmail","You often open Gmail"])
        self.assertIn("mail is Gmail",habits.brief())
        habits.forget(habits.lines()[0][0])
        self.assertIsNone(habits.usual("mail"))
        self.assertNotIn("Gmail",habits.file().read_text())

    def test_switched_off_means_nothing_is_kept_or_sent(self):
        for _ in range(3):
            habits.saw("Gmail","web")
        habits.switch(False)
        habits.saw("Netflix","web")
        self.assertNotIn("Netflix",habits.file().read_text())
        self.assertEqual((habits.brief(),habits.usual("mail"),habits.way("Gmail")),("",None,""))

    def test_its_page(self):
        import tkinter as tk
        import desktop
        import memory
        desktop.aware()
        root = tk.Tk()
        self.addCleanup(root.destroy)
        app = Mock(root=root,kept=None)
        for _ in range(3):
            habits.saw("Gmail","web")
        card = memory.show(app)
        card.boxes[0][1].insert("1.0","call me Zed")
        card.spots["noticed"][3]()
        self.assertEqual(N.load()["about"],["call me Zed"],"going to the other page keeps what was typed")
        self.assertIn("drop1",card.spots)
        card.spots["drop0"][3]()
        self.assertEqual(habits.lines(),[])
        card.spots["learn"][3]()
        self.assertFalse(habits.load()["on"])
        card.spots["told"][3]()
        self.assertIn("call me Zed",card.boxes[0][1].get("1.0","end"))
        card.close()

    def test_a_damaged_file_and_many_hands(self):
        habits.file().parent.mkdir(exist_ok=True)
        for bad in ("","[]",'{"places":3}','{"places":{"a":{"web":"x"}}}','{"uses":[]}'):
            habits.file().write_text(bad)
            self.assertEqual(habits.lines(),[])
        habits.forget()
        jobs = [threading.Thread(target=habits.saw,args=(f"App {i%90}","app")) for i in range(180)]
        [j.start() for j in jobs];[j.join() for j in jobs]
        self.assertLessEqual(len(habits.load()["places"]),habits.MOST)


if __name__=="__main__":
    unittest.main()
