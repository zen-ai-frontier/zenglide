"""Speech on this PC: choosing it, fetching it safely and using it. The model and the internet are pretend ones."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import brain as B
import connection as C
import hearing
import local as L
import notes as N
import voice as V

DATA = {"a.bin":b"first file"*50_000,"b.bin":b"second"*90_000}
FILES = tuple((k,len(v),hashlib.sha256(v).hexdigest()) for k,v in DATA.items())


class Reply(io.BytesIO):
    def __init__(self,status,data=b"",to=None):
        super().__init__(data)
        self.status,self.to = status,to

    def getheader(self,name):
        return self.to


class Site:
    """Sends on once, like the real one, and does what the test says: cut the line, ignore the range, or send something else."""
    def __init__(self,cuts=0,whole=False,wrong=False,to=None):
        self.cuts,self.whole,self.wrong,self.to,self.asked = cuts,whole,wrong,to,[]

    def __call__(self,host,port,**_):
        site = self
        class Conn:
            def request(self,method,path,headers):
                self.path,self.at = path,int(headers["Range"][6:-1])
                site.asked.append((host,path,self.at,headers))
            def getresponse(self):
                name = self.path.rsplit("/",1)[1]
                if "cdn" not in host:
                    return Reply(302,to=(site.to or "https://cdn.test/x/")+name)
                data = DATA[name]
                if site.wrong:
                    data = b"x"*len(data)
                if site.whole:
                    return Reply(200,data)
                if site.cuts:
                    site.cuts -= 1
                    return Reply(206,data[self.at:self.at+300_000])
                return Reply(206,data[self.at:])
            def close(self):
                pass
        return Conn()


class Base(unittest.TestCase):
    def setUp(self):
        self.room = tempfile.TemporaryDirectory()
        self.addCleanup(self.room.cleanup)
        for target,name,new in ((N,"FILE",Path(self.room.name)/"notes.json"),(L,"FILES",FILES),(L,"WHOLE",sum(map(len,DATA.values()))),
                                (L,"engine",lambda:Path(".")),(L,"memory",lambda:16.),(L,"fetch",L.Fetch()),(L,"note",Mock())):
            p = patch.object(target,name,new)
            p.start()
            self.addCleanup(p.stop)

    def put(self):
        L.folder().mkdir(parents=True,exist_ok=True)
        for name,data in DATA.items():
            (L.folder()/name).write_bytes(data)


class Fetching(Base):
    def get(self,site):
        done = threading.Event()
        with patch.object(L.http.client,"HTTPSConnection",site),patch.object(L,"PAUSE",0):
            L.fetch.start(done.set)
            L.fetch.thread.join(20)
        return done.is_set()

    def test_it_arrives_whole(self):
        site = Site()
        self.assertTrue(self.get(site))
        self.assertEqual((L.fetch.error,L.ready(),L.fetch.share),("",True,1.))
        self.assertFalse(list(L.folder().glob("*.part")))
        for _,_,_,headers in site.asked:
            self.assertEqual(headers["User-Agent"],"Zenglide")          # and nothing about the user

    def test_a_cut_line_carries_on_where_it_was(self):
        site = Site(cuts=2)
        self.get(site)
        self.assertTrue(L.ready())
        self.assertIn(300_000,[at for _,_,at,_ in site.asked])

    def test_a_server_that_starts_over_does_not_spoil_it(self):
        L.folder().mkdir(parents=True)
        (L.folder()/"a.bin.part").write_bytes(DATA["a.bin"][:1000])
        self.get(Site(whole=True))
        self.assertTrue(L.ready())

    def test_anything_else_than_the_real_file_is_thrown_away(self):
        self.get(Site(wrong=True))
        self.assertIn("damaged",L.fetch.error)
        self.assertFalse(L.ready())
        self.assertFalse([x for x in L.folder().iterdir() if x.name.startswith("a.")])

    def test_only_a_safe_connection(self):
        self.get(Site(to="http://cdn.test/x/"))
        self.assertTrue(L.fetch.error)
        self.assertFalse(L.ready())

    def test_no_room(self):
        with patch.object(L.shutil,"disk_usage",return_value=Mock(free=10**6)):
            self.get(Site())
        self.assertIn("room",L.fetch.error)

    def test_stop_and_go_on(self):
        N.save(ears="own")
        gate = threading.Event()
        class Slow(Site):
            def __call__(self,*a,**k):
                gate.wait(5)
                return super().__call__(*a,**k)
        with patch.object(L.http.client,"HTTPSConnection",Slow()):
            L.fetch.start()
            self.assertTrue(L.fetch.busy)
            L.fetch.stop()
            self.assertFalse(L.fetch.busy)
            L.fetch.start()             # Pressed again before the first one has noticed.
            gate.set()
            L.fetch.thread.join(20)
        self.assertTrue(L.own())
        L.remove()
        self.assertFalse(L.folder().exists())


class Choosing(Base):
    def session(self,service):
        s = C.Session()
        s.use("placeholder-key",service)
        return s

    def test_who_listens(self):
        with patch.object(C.vault,"load",return_value=None):
            for service,here,choice,language,expect in (
                    (B.OpenRouter,True,"","en","openrouter"),       # Nothing changes for somebody who chose nothing.
                    (B.OpenRouter,True,"own","en","here"),
                    (B.OpenRouter,True,"online","en","openrouter"),
                    (B.OpenRouter,False,"own","en","openrouter"),   # Online until the download is here.
                    (B.OpenRouter,True,"own","ar","openrouter"),    # A language it doesn't know.
                    (B.Claude,True,"","en","here"),
                    (B.Claude,True,"online","en","here"),           # The key for it is gone. Listening beats not listening.
                    (B.Claude,False,"","en",None),
                    (B.Claude,True,"own","ar",None)):
                with self.subTest(service=service.__name__,here=here,choice=choice,language=language):
                    L.remove()
                    if here:
                        self.put()
                    N.save(ears=choice,language=language)
                    got = self.session(service()).ears()
                    self.assertEqual(got and got[0].id,expect)

    def test_a_small_pc_or_a_copy_without_the_part(self):
        self.put()
        N.save(ears="own")
        with patch.object(L,"memory",return_value=3.8):
            self.assertFalse(L.own())
            self.assertIn("8 GB",hearing.missing())
        with patch.object(L,"engine",return_value=None):
            self.assertFalse(L.own())
            self.assertTrue(hearing.missing())
        self.assertEqual(hearing.missing(),"")

    def test_a_damaged_choice(self):
        N.save(ears="rm -rf")
        self.assertEqual(N.load()["ears"],"")


class Listening(Base):
    def app(self,ears):
        app = Mock()
        app.session.ears.return_value = ears
        return app

    def test_words_stay_here(self):
        app = self.app((L.HERE,lambda h:None))
        v = V.Voice(app)
        with patch.object(V,"Stream"),patch.object(V,"Wire") as wire,patch.object(V.Voice,"listen"),patch.object(L.ears,"warm") as warm,\
                patch.object(L.ears,"hear",return_value="Open Notepad.") as hear:
            v.start()
            warm.assert_called_once()
            self.assertEqual(v.transcribe(b"\0"*64000).result(5),"Open Notepad.")
            hear.assert_called_once()
            hear.return_value = "открой"
            self.assertEqual(v.transcribe(b"\0"*64000).result(5),"")
            wire.assert_not_called()                    # No connection was even made.
            v.close()

    def test_it_never_goes_online_by_itself_when_it_fails(self):
        v = V.Voice(self.app((L.HERE,lambda h:None)))
        with patch.object(V,"Stream"),patch.object(V,"Wire") as wire,patch.object(V.Voice,"listen"),patch.object(L.ears,"warm"),\
                patch.object(L.ears,"hear",side_effect=L.Trouble("stopped")):
            v.start()
            with self.assertRaises(L.Trouble):
                v.transcribe(b"\0"*64000).result(5)
            wire.assert_not_called()

    def test_nobody_to_listen_opens_the_choice(self):
        app = self.app(None)
        with patch.object(V.hearing,"show") as show,patch.object(V,"Stream") as mic:
            V.Voice(app).start()
            show.assert_called_once_with(app)
            mic.assert_not_called()

    def test_another_language_changes_who_listens(self):
        app = self.app((L.HERE,None))
        v = V.Voice(app)
        v.recorder,v.here = Mock(),True
        v.check()
        self.assertTrue(v.recorder)
        app.session.ears.return_value = (B.OpenRouter(),None)
        v.check()
        self.assertIsNone(v.recorder)


class Helper(Base):
    """The other process, played by a small program."""
    PROGRAM = r'''
import struct,sys
i,o = sys.stdin.buffer,sys.stdout.buffer
def say(t):
    o.write(struct.pack("<I",len(t))+t); o.flush()
say(b"ready")
while True:
    h = i.read(4)
    if len(h)<4: break
    d = i.read(struct.unpack("<I",h)[0])
    if d[:1]==b"X": sys.exit(3)
    if d[:1]==b"S":
        import time; time.sleep(30)
    say(b"heard %d" % len(d))
'''
    def setUp(self):
        super().setUp()
        L.folder().mkdir(parents=True)
        self.made,real = [],L.subprocess.Popen
        def start(args,**k):
            self.env = k["env"]
            self.made.append(real([sys.executable,"-c",self.PROGRAM],**k))
            return self.made[-1]
        fake = types.SimpleNamespace(Popen=start,PIPE=-1,DEVNULL=-3)
        p = patch.object(L,"subprocess",fake)
        p.start()
        self.addCleanup(p.stop)
        self.ears = L.Ears()
        self.addCleanup(self.ears.close)

    def test_one_helper_for_many_phrases_and_from_many_threads(self):
        out = []
        crowd = [threading.Thread(target=lambda n=n:out.append(self.ears.hear(b"a"*n) == f"heard {n}")) for n in range(2,40,2)]
        for t in crowd:
            t.start()
        for t in crowd:
            t.join(10)
        self.assertEqual((out,len(self.made)),([True]*19,1))
        self.assertEqual(self.env[L.FLAG],str(L.folder()))

    def test_it_comes_back_after_a_crash(self):
        self.ears.hear(b"aa")
        self.made[0].kill()
        self.assertEqual(self.ears.hear(b"aa"),"heard 2")
        with self.assertRaises(L.Trouble):
            self.ears.hear(b"XX")               # It fails each time, so it says so instead of trying for ever.
        self.assertEqual(self.ears.hear(b"aaaa"),"heard 4")

    def test_a_stuck_one_is_given_up(self):
        real = threading.Timer
        with patch.object(L.threading,"Timer",lambda s,f:real(.3 if s<40 else s,f)):
            with self.assertRaises(L.Trouble):
                self.ears.hear(b"SS")

    def test_its_memory_comes_back(self):
        self.ears.hear(b"aa")
        self.ears.close()
        self.assertIsNotNone(self.made[0].poll())


if __name__=="__main__":
    unittest.main()
