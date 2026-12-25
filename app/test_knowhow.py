"""What it knows about everyday jobs, whose browser it opens, extras it turns down, and reminders. Run build.py first."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import json,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import alarms,sense
import knowhow as K
from test_agent import control

PEOPLE = {"Default":{"name":"Me","user_name":"someone@gmail.example","hosted_domain":"NO_HOSTED_DOMAIN"},
          "Profile 2":{"name":"examplehighschool.org","user_name":"kid@examplehighschool.org","hosted_domain":"examplehighschool.org"},
          "System Profile":{"name":"x"}}


def shop(*names,kind="button",y=300):
    return [control(name=n,kind=k,box=(400,y+40*i,560,y+40*i+30)) for i,(n,k) in enumerate((n,"text") if isinstance(n,str) else (n[0],kind) for n in names)]


class Knowing(unittest.TestCase):
    def test_only_what_fits(self):
        for words,head in (("open google classroom and draft my newest english assignment","Schoolwork"),("order a shawarma from talabat","Ordering"),("tell Omar I'm late","Messages"),
                           ("explain what I'm looking at","Explaining"),("could you check this for mistakes","Checking"),("find the cheapest airpods","Comparing"),("which of these earbuds should I get","Comparing"),("which laptop would you pick","Comparing"),("is this worth it","Comparing"),("fill in this form","Forms"),
                           ("draft a reply to him","Messages"),("ساعدني في الواجب","Schoolwork")):
            self.assertIn(head,K.brief(words),words)
        for words in ("open Spotify","turn the volume down","tell me a joke","close all tabs about pizza","make it dark mode","what's the weather"):
            self.assertEqual(K.brief(words),"",words)
        self.assertLess(max(len(K.brief(w)) for w in ("order food and explain my homework, check it, compare it, fill in this form and message Sam",)),4200)

    def test_turning_in_is_never_a_surprise(self):
        self.assertEqual(A.blocked("Turn in","draft my english assignment"),"send")
        self.assertEqual(A.blocked("Mark as done","read my assignment"),"send")
        self.assertIsNone(A.blocked("Turn in","draft it and turn it in"))
        self.assertIsNone(A.blocked("Hand in","hand my essay in"))


class Accounts(unittest.TestCase):
    def setUp(self):
        self.room = Path(tempfile.mkdtemp())
        root = self.room/K.ROOTS[sys.platform if sys.platform in K.ROOTS else "linux"]["chrome.exe"]
        root.mkdir(parents=True)
        (root/"Local State").write_text(json.dumps({"profile":{"info_cache":PEOPLE}}),encoding="utf-8")
        p = patch.object(K,"base",return_value=self.room); p.start(); self.addCleanup(p.stop)

    def test_the_way_people_say_it(self):
        for who in ("examplehighschool.org","exampelhighschool.org","example high school dot org","kid@examplehighschool.org","kid at examplehighschool dot org","my school account"):
            self.assertEqual((K.person(who) or [0])[0],"Profile 2",who)
        self.assertEqual(K.person("someone@gmail.example")[0],"Default")
        for who in ("otherschool.org","x",""):
            self.assertIsNone(K.person(who),who)
        self.assertIsNone(K.person("examplehighschool.org","firefox.exe"))

    def agent(self):
        a = A.Agent(Mock(),"m",Mock())
        a.show = lambda x:None
        a.web = Mock()
        return a

    def test_opens_that_profile_or_googles_list(self):
        a = self.agent()
        with patch.object(A.H,"browsers",return_value=[(1,"C:/chrome.exe")]):
            self.assertIn("examplehighschool.org",a.as_person(sense.place("Google Classroom"),"exampelhighschool.org"))
            self.assertEqual(a.web.call_args.kwargs["person"],"Profile 2")
            said = a.as_person(sense.place("Google Classroom"),"otherschool.org")
            self.assertTrue(a.web.call_args.args[0].startswith("https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fclassroom.google.com"))
            self.assertIn("only the user can sign in",said)
            with self.assertRaises(ValueError):
                a.as_person(sense.place("Reddit"),"otherschool.org")


class WhichAccount(unittest.TestCase):
    """An account is the user's to choose. It was once picked, and agreed to, because an English class was taken for one."""
    LIST = "Choose an account",("First Personfirst@gmail.example",),("Second Personsecond@gmail.example",),("Use another account",)

    def agent(self,words,names=LIST,host="https://accounts.google.com/v3/signin/accountchooser"):
        a = A.Agent(Mock(),"m",Mock()); a.level,a.words,a.window = "never",words,7
        a.view = A.View(); a.view.items = shop(*names)
        a.eyes = Mock(); a.eyes.uia.page.return_value.value = host
        p = patch.object(A.H,"title",return_value="Classroom"); p.start(); self.addCleanup(p.stop)
        return a

    def test_never_picked_unasked_even_with_asking_switched_off(self):
        for words in ("open my English class and read the newest assignment","sign in and open classroom","open my gmail"):
            with self.assertRaisesRegex(ValueError,"which account"):
                self.agent(words).guard("First Personfirst@gmail.example")

    def test_picked_when_named_or_the_only_one(self):
        self.agent("open classroom with second@gmail.example").guard("Second Personsecond@gmail.example")
        self.agent("open classroom with the exampelhighschool.org account").guard("Kid kid@examplehighschool.org")
        self.agent("sign in to classroom",("Choose an account",("First Personfirst@gmail.example",))).guard("First Personfirst@gmail.example")
        with self.assertRaises(ValueError):
            self.agent("open classroom with second@gmail.example").guard("First Personfirst@gmail.example")

    def test_spoken_and_look_alikes(self):
        self.agent("open classroom with second at gmail dot example").guard("Second Personsecond@gmail.example")
        with self.assertRaises(ValueError):         # Two fit, so it asks.
            self.agent("open classroom with sam@gmail.example",("Choose an account",("Sam sam@gmail.example",),("Ad adsam@gmail.example",))).guard("Ad adsam@gmail.example")

    def test_an_address_elsewhere_is_just_an_address(self):
        self.agent("write to first",host="https://mail.google.com/mail/u/0").guard("First Personfirst@gmail.example")

    def test_agreeing_is_the_users(self):
        for label in ("Continue with Google Classroom","Continue as Sam","Sign in with Google","Create account","Create an account","Sign up","Join class","Enroll"):
            self.assertEqual(A.blocked(label,"open my English class and read the newest assignment"),"account",label)
        for label,words in (("Continue with your order","order a pizza"),("Continue","open it"),("Continue to basket","order a pizza"),("Sign in","open gmail"),("Sign in with Google","sign in to Notion"),("Create account","create an account there"),("Join class","join the class with this code")):
            self.assertIsNone(A.blocked(label,words),label)

    def test_a_class_is_no_account(self):
        for words in ("open my English class","open google classroom and draft my newest assignment"):
            self.assertFalse(K.vouched(words),words)
        for words in ("open classroom with my school account","as kid@examplehighschool.org","use exampelhighschool.org","open my work gmail","افتح حساب المدرسة"):
            self.assertTrue(K.vouched(words),words)


class There(unittest.TestCase):
    def test_a_site_in_front_is_not_opened_again(self):
        a = A.Agent(Mock(),"m",Mock()); a.show = lambda x:None; a.web = Mock(); a.window = 7; a.tab_of = Mock(return_value=None)
        a.eyes = Mock()
        with patch.object(A.H,"browsers",return_value=[(7,"C:/chrome.exe")]),patch.object(A.H,"title",return_value="English 9B"),patch.object(A,"u") as u:
            u.GetForegroundWindow.return_value = 7
            a.eyes.uia.page.return_value.value = "https://classroom.google.com/c/abc"
            self.assertIn("already open",a.goto(sense.place("Google Classroom")))
            a.web.assert_not_called()
            for address in ("https://mail.google.com/mail/u/0","","https://classroom.google.com.evil.com/"):
                a.eyes.uia.page.return_value.value = address
                self.assertIn("new browser tab",a.goto(sense.place("Google Classroom")),address)


class Papers(unittest.TestCase):
    def test_a_plain_page_of_each(self):
        i = "195j9eDD3ccgjQRttHhJPymLJUCOUjs-jmwTrekvdjFE"
        self.assertEqual(K.readable(f"https://docs.google.com/document/d/{i}/edit?tab=t.0"),f"https://docs.google.com/document/d/{i}/mobilebasic")
        self.assertEqual(K.readable(f"https://docs.google.com/presentation/u/1/d/{i}/edit#slide=1"),f"https://docs.google.com/presentation/u/1/d/{i}/htmlpresent")
        for no in (f"https://docs.google.com/document/d/{i}/mobilebasic","https://docs.google.com/document/","https://evil.com/docs.google.com/document/d/"+i,"",None):
            self.assertEqual(K.readable(no),"",no)


class Extras(unittest.TestCase):
    def test_turned_down(self):
        for names in (("Add a 2-year warranty for $9?",("Yes, add it",),("No thanks",)),("Try Prime free for 30 days",("No, thanks",)),("We use cookies",("Accept all",),("Reject all",)),
                      ("Get updates from us by newsletter",("Not now",)),("Protection plan",("Continue without protection",)),("نستخدم كوكيز",("رفض الكل",))):
            found = K.refusal(shop(*names),"order a mouse from amazon")
            self.assertTrue(found,names)
            self.assertRegex(found[1].name,"No|Reject|Not now|without|رفض")

    def test_left_alone(self):
        for names,words in ((("Add a 2-year warranty?",("No thanks",)),"buy it with the warranty"),(("Save changes to your file?",("Not now",)),"close it"),(("Delete your backup? Subscribe",("No thanks",)),"clean up"),
                            (("Is this your chair?",("No thanks",)),"order it"),(("Prime",("Skip",)),"order it"),(("Turn on notifications for security alerts",("Not now",)),"open it")):
            self.assertIsNone(K.refusal(shop(*names),words),names)
        self.assertIsNone(K.refusal(shop("Try Prime free",("No thanks",)),"order it",{("no thanks","trial")}))
        far = shop("Free trial of Prime")+shop(("No thanks",),y=1500)
        self.assertIsNone(K.refusal(far,"order it"))

    def test_pressed_without_the_ai(self):
        a = A.Agent(Mock(),"m",Mock())
        a.eyes,a.hands,a.steps,a.window = Mock(),Mock(),["Clicked Add to basket"],5
        offer,after = A.View(),A.View()
        offer.items,after.items = shop("Add a warranty?",("No thanks",)),shop("Basket",("Checkout",))
        a.view,a.eyes.look.return_value = offer,after
        a.do_click = Mock(return_value="Clicked No thanks")
        a.still_there = lambda step:True
        a.brush_off("order a mouse")
        a.wire.lines.assert_not_called()
        self.assertEqual((a.do_click.call_count,a.view),(1,after))
        self.assertIn("offer nobody asked for",a.steps[-1])
        a.steps,a.view = [],offer
        a.refused.clear()
        a.brush_off("what am I looking at")          # Nothing was done yet, so nothing of the user's is pressed away.
        self.assertEqual(a.do_click.call_count,1)


class Later(unittest.TestCase):
    def setUp(self):
        p = patch.object(alarms.notes,"FILE",Path(tempfile.mkdtemp())/"notes.json"); p.start(); self.addCleanup(p.stop)

    def test_survives_and_rings_once(self):
        now = time.time()
        alarms.add(now+3*86400,"Essay is due"); alarms.add(now+60,"Tea")
        self.assertEqual(alarms.due(now),[])
        self.assertEqual(alarms.due(now+61),["Tea"])
        self.assertEqual(alarms.due(now+62),[])
        self.assertRegex(alarms.due(now+4*86400)[0],r"^Essay is due \(this was for \w+ \d\d:\d\d\)$")
        self.assertEqual(alarms.load(),[])
        alarms.place().write_text("rubbish",encoding="utf-8")
        self.assertEqual(alarms.due(),[])

    def test_when(self):
        now = time.mktime((2026,12,25,12,0,0,0,0,-1))
        self.assertEqual(alarms.when({"minutes":10},now),now+600)
        self.assertEqual(alarms.when({"at":"2026-12-28 17:00"},now),now+3*86400+5*3600)
        self.assertEqual(alarms.when({"at":"2026-12-28"},now),now+3*86400-3*3600)
        for bad in ({},{"at":"2026-12-24 10:00"},{"at":"tomorrow"},{"minutes":900000},{"minutes":-5}):
            with self.assertRaises(ValueError): alarms.when(bad,now)


class Shops(unittest.TestCase):
    def test_the_one_of_this_country(self):
        with patch.object(K,"country",return_value="AE"):
            self.assertEqual(sense.place("amazon").url,"https://www.amazon.ae/")
            self.assertEqual(sense.address("Amazon","usb c cable"),"https://www.amazon.ae/s?k=usb+c+cable")
        for where in ("US","","ZZ"):
            with patch.object(K,"country",return_value=where):
                self.assertEqual(sense.place("amazon").url,"https://www.amazon.com/")
        self.assertEqual(sense.of("https://www.amazon.ae/"),"Amazon")
        for name in ("Talabat","Deliveroo","Noon","Careem"):
            self.assertEqual(sense.place(name.lower()).site,name)


if __name__=="__main__":
    unittest.main()
