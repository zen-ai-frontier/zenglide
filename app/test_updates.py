"""Getting a newer Zenglide: only the real one, whole, and never half of it. Run build.py first."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import desktop as D
import updates as U


def pack(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        for name,text in files.items():
            z.writestr(name.replace("__","/").replace("_exe",".exe"),text)
    return out.getvalue()


def release(data,**more):
    return {"tag_name":"v9.0","assets":[{"name":U.pack(),"size":len(data),"digest":"sha256:"+hashlib.sha256(data).hexdigest(),
                                         "browser_download_url":"https://github.com/zen-ai-frontier/zenglide/releases/download/v9.0/x",**more}]}


class Fetching(unittest.TestCase):
    def setUp(self):
        self.spot = tempfile.TemporaryDirectory()
        self.addCleanup(self.spot.cleanup)
        self.room = Path(self.spot.name)/"update"
        for p in (patch.object(U,"room",lambda:self.room),):
            p.start()
            self.addCleanup(p.stop)

    def get(self,got,data):
        with patch.object(U,"reach",lambda url,left=5:(Mock(),io.BytesIO(data))):
            return U.fetch(got)

    @unittest.skipUnless(sys.platform=="win32","a zip for Windows")
    def test_the_whole_way(self):
        data = pack(Zenglide__Zenglide_exe="new",Zenglide__readme="hi")
        place = self.get(release(data),data)
        self.assertEqual((place/"Zenglide.exe").read_text(),"new")

    def test_anything_odd_is_left_alone(self):
        data = pack(Zenglide__Zenglide_exe="new")
        for got,there in ((release(data),data[:-5]),(release(data),data[:-1]+b"x"),(release(data),data+b"more"),(release(data,digest=""),data),(release(data,digest="md5:aa"),data),
                          (release(data,name="Other.zip"),data),(release(data,size=0),data),(release(data,size=U.MOST+1),data),({"tag_name":"v9.0"},data)):
            with self.assertRaises(ValueError):
                self.get(got,there)
            self.assertFalse((self.room/"new").exists())

    @unittest.skipUnless(sys.platform=="win32","a zip for Windows")
    def test_a_file_that_wants_out_of_its_folder(self):
        for name in ("../evil.txt","/evil.txt","C:/evil.txt"):
            out = io.BytesIO()
            with zipfile.ZipFile(out,"w") as z:
                z.writestr("Zenglide/Zenglide.exe","new")
                z.writestr(name,"x")
            with self.assertRaises(ValueError):
                self.get(release(out.getvalue()),out.getvalue())

    def test_only_from_github(self):
        for url in ("http://github.com/x","https://github.com.evil.com/x","https://evil.com/github.com","https://evilgithubusercontent.com/x"):
            with patch("http.client.HTTPSConnection") as conn, self.assertRaises(ValueError):
                U.reach(url)
            conn.assert_not_called()
        with patch("http.client.HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value = Mock(status=302,getheader=lambda n:"https://evil.com/x")
            with self.assertRaises(ValueError):
                U.reach("https://github.com/x")
            self.assertEqual(conn.call_count,1)

    def test_one_that_does_not_open_is_not_used(self):
        said = []
        with patch.object(U,"latest",return_value=release(b"x")),patch.object(U,"fetch",return_value=Path("there")),patch.object(U,"works",return_value=False):
            self.assertIsNone(U.install(said.append))
        self.assertIn("kept this one",said[0])
        self.assertFalse(U.busy)
        for got,words in ((None,"reached"),({},"newest")):
            with patch.object(U,"latest",return_value=got):
                self.assertIsNone(U.install(said.append))
            self.assertIn(words,said[-1])


class Swapping(unittest.TestCase):
    def setUp(self):
        self.spot = tempfile.TemporaryDirectory()
        self.addCleanup(self.spot.cleanup)
        self.old,self.new = Path(self.spot.name)/"Zenglide",Path(self.spot.name)/"new"/"Zenglide"
        for place,word in ((self.old,"old"),(self.new,"new")):
            (place/"PIL").mkdir(parents=True)
            for name in ("Zenglide.pyzw","Zenglide.exe","PIL/a.pyd"):
                (place/name).write_text(word)
        (self.old/"my notes.txt").write_text("mine")
        (self.new/"extra.txt").write_text("new")

    def all(self):
        return {str(x.relative_to(self.old)).replace("\\","/"):x.read_text() for x in self.old.rglob("*") if x.is_file()}

    def test_the_new_one_takes_its_place(self):
        for way in (U.change,U.replace):
            self.setUp()
            self.assertTrue(way(self.new,self.old,2),way)
            self.assertEqual(self.all(),{"Zenglide.pyzw":"new","Zenglide.exe":"new","PIL/a.pyd":"new","extra.txt":"new",**({} if sys.platform=="darwin" and way is U.replace else {"my notes.txt":"mine"})})     # A Mac app is sealed, so nothing foreign goes into the new one.
            self.assertEqual([x.name for x in self.old.parent.iterdir() if x.name.endswith(".old")],[])

    def test_it_goes_back_when_something_fails(self):
        before = self.all()
        copy,count = U.shutil.copy2,[]
        def breaks(a,b,**k):
            count.append(a)
            if len(count)>2:
                raise OSError("full")
            return copy(a,b,**k)
        for way in (U.change,U.replace):
            self.setUp()
            count.clear()
            with patch.object(U.shutil,"copy2",breaks),patch.object(U.shutil,"copytree",side_effect=OSError("full")),patch.object(U.time,"sleep"):
                self.assertFalse(way(self.new,self.old,2))
            self.assertEqual(self.all(),before,way)

    def test_code_is_never_replaced(self):
        self.assertIsNone(U.home())             # These tests run from the code.


class Asking(unittest.TestCase):
    def test_in_words(self):
        for text in ("update Zenglide","Zenglide, update yourself.","can you update yourself please","Hey Zen, update zen glide to the latest version"):
            self.assertTrue(D.UPDATE.fullmatch(text),text)
        for text in ("update my CV","update Spotify","update yourself on the news about Mars","how do I update Zenglide"):
            self.assertFalse(D.UPDATE.fullmatch(text),text)

    def test_never_in_the_middle_of_something(self):
        app = Mock(active=True)
        app.gone.return_value = False
        app.voice.talking = False
        with patch.object(U,"leave_to") as leave:
            D.Desktop.change_to(app,Path("x"))
            leave.assert_not_called()
            app.close.assert_not_called()
            app.active = False
            D.Desktop.change_to(app,Path("x"))
            leave.assert_called_once()
            app.close.assert_called_once()

    def test_how_it_went_is_told_once(self):
        with tempfile.TemporaryDirectory() as spot,patch.object(U,"room",lambda:Path(spot)/"update"):
            self.assertEqual(U.told(),"")
            (Path(spot)/"update").mkdir()
            (Path(spot)/"update"/"result.txt").write_text("done")
            self.assertEqual((U.told(),U.told()),("done",""))

    def test_how_it_hands_over(self):
        with patch("subprocess.Popen") as start,patch.object(U,"home",return_value=Path("here")),patch.dict("os.environ",{"ZENGLIDE_EARS":"1","TCL_LIBRARY":"x"}):
            U.leave_to(Path("there"))
        env = start.call_args.kwargs["env"]
        self.assertEqual(json.loads(env["ZENGLIDE_SWAP"])[0],"here")
        self.assertNotIn("ZENGLIDE_EARS",env)
        self.assertNotIn("TCL_LIBRARY",env)


if __name__=="__main__":
    unittest.main()
