"""Every AI service, asking before acting, and pages that refuse a background reader. Against a pretend service on this PC, with made-up keys."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import http.server
import json
from pathlib import Path
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"dist/Zenglide.pyzw"))
import agent as A
import brain as B
import connection as C
import desktop
import hands as H
import notes as N
import research as R
import summon as S
import updates
import vault
import wire as W

KEY = "mock-placeholder-key"


class Pretend:
    """Answers like each company does, and keeps what it was asked."""
    def __init__(self):
        mine = self
        self.asked,self.status,self.wrong = [],200,b"{}"
        class Page(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self,*_): pass
            def do_GET(self): self.answer(None)
            def do_POST(self): self.answer(self.rfile.read(int(self.headers["Content-Length"])))
            def answer(self,raw):
                body = json.loads(raw) if raw and raw[:1]==b"{" else raw
                mine.asked.append((self.path,dict(self.headers),body))
                if mine.status!=200:
                    return self.give(mine.status,mine.wrong)
                if raw is None:
                    return self.give(200,json.dumps({"data":[{"id":x} for x in mine.names]}).encode())
                stream = isinstance(body,dict) and body.get("stream")
                if "interactions" in self.path:
                    part = lambda x:"event: step.delta\ndata: "+json.dumps({"delta":x})+"\n\n"
                    return self.give(200,(part({"type":"text","text":"no"})+part({"type":"audio","data":"AQACAA=="})+part({"type":"audio","data":"AwAEAA=="})+"data: [DONE]\n\n").encode())
                if self.path.endswith(("/tts","/audio/speech")):
                    return self.give(200,b"\1\0\2\0\3\0\4\0")
                claude = self.path=="/v1/messages"
                if stream:
                    parts = ['{"do":"say","text":"hi"}\n','{"do":"done"}']
                    lines = [{"type":"content_block_delta","delta":{"type":"text_delta","text":t}} if claude else {"choices":[{"delta":{"content":t}}]} for t in parts]
                    text = "".join(("event: x\n" if claude else "")+"data: "+json.dumps(x)+"\n\n" for x in lines)+("" if claude else 'data: {"choices":[],"usage":{"total_tokens":3}}\n\ndata: [DONE]\n\n')
                    return self.give(200,text.encode())
                if "transcriptions" in self.path or self.path.endswith("/stt"):
                    return self.give(200,b'{"text":"open notepad"}')
                if "responses" in self.path:
                    return self.give(200,json.dumps({"output":[{"type":"web_search_call"},{"type":"message","content":[{"text":"Tea is old","annotations":[{"url":"https://a.b","title":"A"}]}]}]}).encode())
                if "generateContent" in self.path:
                    return self.give(200,json.dumps({"candidates":[{"content":{"parts":[{"text":"Tea is old"}]},"groundingMetadata":{"groundingChunks":[{"web":{"uri":"https://a.b","title":"A"}}]}}]}).encode())
                if claude:
                    return self.give(200,json.dumps({"content":[{"type":"server_tool_use"},{"type":"text","text":"Tea is old","citations":[{"url":"https://a.b","title":"A"}]}]}).encode())
                self.give(200,json.dumps({"choices":[{"message":{"content":"open notepad"}}]}).encode())
            def give(self,status,raw):
                self.send_response(status)
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        self.names = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1",0),Page)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

    def wear(self,service):
        """Send a service here instead of to its own address."""
        service.host,service.port,service.secure = "127.0.0.1",self.server.server_port,False
        return service


BODY = {"model":"m","max_tokens":6000,"reasoning":{"effort":"low"},"provider":{"data_collection":"deny"},"messages":[
    {"role":"system","content":A.steady("the rules")},{"role":"user","content":[{"type":"text","text":"look"},{"type":"image_url","image_url":{"url":B.PIXEL}}]}]}


class Services(unittest.TestCase):
    def setUp(self):
        self.there = Pretend()
        self.addCleanup(self.there.server.server_close)
        self.addCleanup(self.there.server.shutdown)

    def test_every_service_streams_steps(self):
        for kind in (k for k in B.ALL.values() if k is not B.ChatGPT):
            with self.subTest(kind.name):
                service = self.there.wear(kind())
                got = []
                W.Wire(lambda h:service.headers(KEY,h),service=service).lines(dict(BODY),got.append)
                self.assertEqual(got,['{"do":"say","text":"hi"}','{"do":"done"}'])
                path,headers,body = self.there.asked[-1]
                self.assertEqual(path,service.chat)
                self.assertTrue(body["stream"])
                if kind is B.Claude:
                    self.assertEqual((headers["x-api-key"],headers["anthropic-version"]),(KEY,B.VERSION))
                    self.assertNotIn("Authorization",headers)
                    self.assertEqual(body["system"][0]["cache_control"],{"type":"ephemeral"})
                    self.assertEqual(body["messages"][0]["content"][1]["source"]["media_type"],"image/png")
                    self.assertFalse({"provider","reasoning","temperature"}&set(body))
                else:
                    self.assertEqual(headers["Authorization"],"Bearer "+KEY)
                    if kind is not B.OpenRouter:
                        self.assertEqual(body["messages"][0],{"role":"system","content":"the rules"})
                        self.assertFalse({"provider","reasoning"}&set(body))
                    self.assertEqual("max_completion_tokens" in body,kind is B.OpenAI)

    def test_speech_and_search(self):
        for kind in (k for k in B.ALL.values() if k is not B.ChatGPT):
            service = self.there.wear(kind())
            hold = lambda h:service.headers(KEY,h)
            with self.subTest(kind.name):
                if service.speech:
                    self.assertEqual(W.Wire(hold,service=service).transcribe(b"\0"*32000,service.hears,"fr","before"),"open notepad")
                    sent = self.there.asked[-1]
                    if kind is B.OpenAI:
                        self.assertIn(b'filename="speech.wav"',sent[2])
                        self.assertIn(b"RIFF",sent[2])
                        self.assertIn(b"\r\nfr\r\n",sent[2])
                    if kind is B.Grok:
                        self.assertTrue(sent[2].index(b'name="model"')<sent[2].index(b'name="file"'),"the sound has to come last")
                        self.assertNotIn(b"response_format",sent[2])
                if service.mouth:
                    for voice in ("daniel","sarah","something else"):
                        got = []
                        W.Wire(hold,service=service).sound("Hello there",voice,got.append)
                        self.assertEqual(b"".join(got),b"\1\0\2\0\3\0\4\0")
                        self.assertIn("Hello there",json.dumps(self.there.asked[-1][2]))
                if service.looks and kind is not B.OpenRouter:
                    self.assertEqual(R.ask((service,hold),"tea?",[]),"Tea is old\nSources: [1] A https://a.b")
        with self.assertRaisesRegex(RuntimeError,"cannot look things up"):
            R.ask(None,"tea?",[])

    def test_troubles_are_said_plainly(self):
        service = self.there.wear(B.OpenAI())
        wire = lambda:W.Wire(lambda h:service.headers(KEY,h),service=service)
        for status,raw,words in ((401,b"{}","Settings, Your AI"),(429,b'{"error":{"code":"insufficient_quota"}}',"out of credit"),
                                 (400,b'{"error":{"message":"API key not valid"}}',"stopped working"),(404,b"{}","isn't available")):
            self.there.status,self.there.wrong = status,raw
            with self.assertRaisesRegex(RuntimeError,words):
                wire().lines(dict(BODY),print)
        self.there.status,self.there.wrong = 429,b"{}"
        with self.assertRaises(W.Trouble):
            wire().lines(dict(BODY),print)

    def test_checking_a_key(self):
        self.there.names = ["gpt-9-luna","gpt-6-luna","gpt-6.1-sol","gpt-4o-mini-transcribe","text-embedding-3"]
        got = B.check(self.there.wear(B.OpenAI()),KEY)
        self.assertEqual((got.quick_model,got.careful_model,got.hears),("gpt-6-luna","gpt-6.1-sol","gpt-4o-mini-transcribe"))
        # Years from now none of the names we know may exist.
        self.there.names = ["gpt-11-luna","gpt-9-luna","gpt-image-2"]
        self.assertEqual(B.check(self.there.wear(B.OpenAI()),KEY).quick_model,"gpt-11-luna")
        self.there.status = 401
        with self.assertRaisesRegex(B.Refused,"didn't work"):
            B.check(self.there.wear(B.Gemini()),KEY)

    def test_own_server(self):
        port = self.there.server.server_port
        self.there.names = ["nomic-embed","my-vision"]
        got = B.check(B.Own(address=f"localhost:{port}/v1/chat/completions"),None)
        self.assertEqual((got.quick_model,got.address),("my-vision",f"http://localhost:{port}/v1"))
        self.assertNotIn("Authorization",self.there.asked[-1][1])
        again = B.make("own",quick="my-vision",address=got.address)
        self.assertEqual((again.host,again.port,again.chat),("localhost",port,"/v1/chat/completions"))
        for bad in ("http://example.com/v1","ftp://x.com","https://user:pw@x.com","https://"):
            with self.assertRaises(B.Refused,msg=bad):
                B.Own(address=bad)
        for fine in ("http://192.168.1.9:8000","http://nas:1234/v1","https://api.example.com/openai/v1"):
            self.assertTrue(B.Own(address=fine).host)

    def test_whose_key(self):
        for key,who in (("sk-or-v1-x",("openrouter",)),("sk-ant-api03-x",("anthropic",)),("sk-proj-x",("openai",)),("AIzaX",("google",)),("AQ.x",("google",)),("xai-1",("xai",)),
                        ("sk-"+"0"*32,("deepseek","openai")),("hello",())):
            self.assertEqual(B.whose(key),who)


class Kept(unittest.TestCase):
    """Notes in a folder of their own, and a pretend Credential Manager."""
    def setUp(self):
        room = tempfile.TemporaryDirectory(prefix="zen brain é ")
        self.addCleanup(room.cleanup)
        self.safe = {}
        for p in (patch.object(N,"FILE",Path(room.name)/"in"/"notes.json"),patch("vault.load",side_effect=lambda name=vault.NAME:self.safe.get(name)),
                  patch("vault.save",side_effect=lambda secret,name=vault.NAME:self.safe.__setitem__(name,secret)),
                  patch("shortcut.startup",return_value=Path(room.name)/"a.lnk"),patch("shortcut.place",return_value=Path(room.name)/"b.lnk")):
            p.start()
            self.addCleanup(p.stop)


class Sessions(Kept):
    def test_keys_go_only_where_they_belong(self):
        self.safe[vault.NAME] = "router-placeholder"
        s = C.Session()
        self.assertTrue(s.restore(),"somebody who signed in with an older Zenglide stays signed in")
        self.assertEqual(s.service.id,"openrouter")
        s.use("claude-placeholder",B.Claude())
        s.remember()
        headers = {}
        s._authorize(headers)
        self.assertEqual(headers["x-api-key"],"claude-placeholder")
        self.assertNotIn("router",json.dumps(headers))
        # Claude cannot listen, so the user's other service does, with its own key.
        service,hold = s.ears()
        headers = {}
        hold(headers)
        self.assertEqual((service.id,headers),("openrouter",{"Authorization":"Bearer router-placeholder"}))
        self.assertEqual(s.looker()[0].id,"anthropic")
        self.assertEqual(s.others(),["openrouter"])
        fresh = C.Session()
        self.assertTrue(fresh.restore())
        self.assertEqual(fresh.service.id,"anthropic")
        self.assertNotIn("placeholder",N.FILE.read_text())

    def test_nothing_can_listen(self):
        s = C.Session()
        self.assertFalse(s.restore())
        s.use("x"*20,B.Claude())
        self.assertIsNone(s.ears())

    def test_without_settings_it_asks_first(self):
        self.assertEqual(N.load()["ask"],"matters")
        N.FILE.parent.mkdir()
        N.FILE.write_text("{half a fi")
        self.assertEqual(N.load()["ask"],"matters")

    def test_damaged_settings_are_no_problem(self):
        N.FILE.parent.mkdir()
        N.FILE.write_text('{"ask":"always","language":7,"known":[1],"ai":{},"shortcut":null,"updates":"x"}')
        got = N.load()
        self.assertEqual((got["ask"],got["language"],got["known"],got["ai"],got["shortcut"]),("matters","en",{},"",N.SHORTCUT))


def control(kind="button",name="Send",**more):
    e = Mock(kind=kind,enabled=True,password=False,state=[],value=None,off=False,box=(10,10,60,40),center=(35,25))
    e.name = name
    e.same.return_value = True
    e.press.return_value = True
    for k,v in more.items():
        setattr(e,k,v)
    return e


class Asking(Kept):
    def agent(self,words,level,answer=None):
        N.save(ask=level)
        app = Mock()
        app.post = lambda job:job()
        app.overlay.flight.return_value = 0
        self.shown = []
        def ask(q):
            self.shown.append(q)
            if answer is not None:
                q.reply = answer
        app.ask = ask
        a = A.Agent(app,"m",Mock(),None)
        self.addCleanup(a.desk.close)
        a.hands,a.eyes,a.view,a.words,a.outcome = Mock(),Mock(),A.View(),words,None
        a.hands.pause.side_effect = lambda s:time.sleep(min(s,.01))
        a.hands.sharing.return_value = False
        a.view.items = [control(),control(name="Place order"),control(name="Open menu"),control(name="Accept all cookies")]
        return a

    def test_never_means_never(self):
        a = self.agent("send it","never")
        a.perform({"do":"click","id":0,"name":"Send"})
        self.assertEqual((a.steps,self.shown),(["Clicked Send"],[]))

    def test_only_what_matters(self):
        a = self.agent("send it and accept","matters",True)
        for i in (2,3):
            a.perform({"do":"click","id":i})
        self.assertEqual(self.shown,[])
        a.stale = False
        a.perform({"do":"click","id":0})
        self.assertEqual([q.title for q in self.shown],["Send this?"])
        self.assertIn("Clicked Send",a.steps)

    def test_a_no_is_final(self):
        a = self.agent("order it","matters",False)
        a.perform({"do":"click","id":1})
        a.view.items[1].press.assert_not_called()
        self.assertIn("said no",a.steps[-1])
        self.assertEqual(a.outcome,"more")
        a.outcome,a.stale = None,False
        a.perform({"do":"click","id":1})
        self.assertEqual(len(self.shown),1,"it does not nag")
        a.view.items[1].press.assert_not_called()

    def test_silence_is_a_no(self):
        with patch.object(A.Question,"LIMIT",.1):
            a = self.agent("order it","matters")
            a.perform({"do":"click","id":1})
        a.view.items[1].press.assert_not_called()
        self.assertIn("did not answer",a.steps[-1])

    def test_every_step(self):
        a = self.agent("open the menu","every",True)
        a.do_key = lambda step:"Pressed x"
        a.perform({"do":"click","id":2})
        a.perform({"do":"key","keys":"ctrl+t"})
        a.perform({"do":"say","text":"hi"})
        self.assertEqual([q.detail for q in self.shown],["Click “Open menu”","Press ctrl+t"])

    def test_one_question_for_one_step(self):
        a = self.agent("order it","every",True)
        a.perform({"do":"click","id":1})
        self.assertEqual([q.strong for q in self.shown],[True])
        self.assertEqual(a.view.items[1].press.call_count,1)

    def test_the_page_changed_while_waiting(self):
        a = self.agent("order it","matters",True)
        a.view.items[1].same.return_value = False
        a.perform({"do":"click","id":1})
        a.view.items[1].press.assert_not_called()
        self.assertEqual(a.outcome,"more")

    def test_no_command_runs_without_a_yes(self):
        """However it gets there: typed with Enter, Enter a step later, a paste, the history, a mouse paste, a code editor."""
        plain = control(name="Command line")
        plain.kind,plain.value,plain.writable,plain.password = "document",None,True,False
        inner = control(name="Terminal 1, bash")
        inner.kind,inner.value,inner.writable,inner.password = "textbox",None,True,False
        ways = [({"do":"key","keys":k},plain,"consolewindowclass") for k in ("enter","return","ctrl+m","ctrl+j","shift+enter","ctrl+v","shift+insert","ctrl+shift+v","f3","alt+enter",
                "ctrl+shift+m","win+v","win+enter","ctrl+enter","alt+space","alt+insert")]
        ways += [({"do":"type","text":"","enter":True},plain,"consolewindowclass"),({"do":"type","text":"\n"},plain,"consolewindowclass"),({"do":"type","text":"  ","enter":True},inner,"chrome_widgetwin_1")]
        ways += [({"do":"key","keys":"enter"},inner,"chrome_widgetwin_1"),({"do":"click","id":0,"button":"right"},plain,"cascadia_hosting_window_class"),
                 ({"do":"key","keys":"enter"},plain,"org.wezfurlong.wezterm")]
        for answer in (False,True):
            for step,box,kind in ways:
                with self.subTest(step=step,kind=kind,answer=answer),patch.object(A.H,"kind",return_value=kind):
                    a = self.agent("run dir in the terminal","matters",answer)
                    a.window,a.typed,a.view.items = 1,"dir",[box]
                    a.ready = a.come = a.reach = a.fly = a.ripple = lambda *x,**k:None
                    a.typed_at = lambda:box
                    a.element = lambda s:box if "id" in s else None
                    a.perform(dict(step))
                    self.assertEqual([q.title for q in self.shown],["Run this?"],a.steps)
                    self.assertEqual(a.hands.keys.called or a.hands.click.called or a.hands.type.called or box.press.called,answer,a.steps)
                    box.press.reset_mock()
        with patch.object(A.H,"kind",return_value="consolewindowclass"):
            a = self.agent("run dir in the terminal","matters",False)
            a.window,a.ready,a.typed_at = 1,lambda:None,lambda:plain
            for keys in ("up","backspace","ctrl+c","alt+tab","left"):
                a.perform({"do":"key","keys":keys})
            self.assertEqual((self.shown,a.hands.keys.call_count),([],5),a.steps)
            a = self.agent("what does this page say","matters",True)
            a.window,a.ready,a.typed_at = 1,lambda:None,lambda:plain
            a.perform({"do":"key","keys":"ctrl+v"})
            a.hands.keys.assert_not_called()

    @unittest.skipUnless(sys.platform=="win32","The programs are called this on Windows")
    def test_terminals_that_look_like_a_web_page(self):
        for name,yes in (("Hyper.exe",True),("Tabby.exe",True),("Warp.exe",True),("chrome.exe",False),("HyperOffice.exe",False),("rioter.exe",False)):
            self.assertEqual(bool(A.WEB_CONSOLES.search(name)),yes,name)
            a = self.agent("write my note","never",True)
            with patch.object(A.H,"kind",return_value="chrome_widgetwin_1"),patch.object(A.H,"program",return_value="C:\\x\\"+name):
                a.window = 5
                self.assertEqual(a.commands(5),yes)
                if yes:                         # The question and the refusal cover the same windows.
                    with self.assertRaises(ValueError):
                        a.shell("rm x")

    @unittest.skipUnless(sys.platform=="darwin","Only a Mac has these")
    def test_checks_see_what_a_mac_really_presses(self):
        finder = "cabinetwclass"
        for keys,where,one in (("win+enter","","ctrl+enter"),("ctrl+enter","","ctrl+enter"),("win+shift+enter","","ctrl+enter"),("ctrl+shift+enter","","ctrl+enter"),
                               ("win+down",finder,"enter"),("ctrl+down",finder,"enter"),("ctrl+o",finder,"enter"),("win+o",finder,"enter"),("ctrl+end",finder,"enter"),("enter",finder,"enter"),
                               ("win+backspace",finder,"delete"),("delete",finder,"delete"),("win+alt+backspace",finder,"shift+delete"),("win+shift+backspace",finder,"shift+delete"),
                               ("ctrl+c","","ctrl+c"),("win+c","","ctrl+c"),("ctrl+end","","ctrl+end"),("a","","a")):
            self.assertEqual(A.H.spell(keys,where),one,(keys,where))

    @unittest.skipIf(sys.platform=="darwin","Command and Control mean something else there")
    def test_keys_are_read_the_way_they_are_pressed(self):
        for keys in ("alt+enter+tab","m+ctrl","enter+enter","alt+v+tab","tab+enter"):
            with self.assertRaises(ValueError,msg=keys):
                A.H.spell(keys)
        for keys,one in (("Control + Return","ctrl+enter"),("shift+ctrl+DEL","ctrl+shift+delete"),("windows+r","win+r"),("ctrl++","ctrl+plus"),("win","win"),("escape","esc")):
            self.assertEqual(A.H.spell(keys),one)
        for keys in ("ctrl+c","alt+tab","win+r","shift+left","ctrl+shift+end","win"):
            self.assertTrue(A.HARMLESS.fullmatch(A.H.spell(keys)),keys)
        for keys in ("ctrl+v","alt+space","win+v","shift+insert","ctrl+alt+tab+shift","enter","a","ctrl+alt+m"):
            try:
                self.assertFalse(A.HARMLESS.fullmatch(A.H.spell(keys)),keys)
            except ValueError:
                pass

    def test_a_command_window_over_the_page(self):
        """The mouse lands on whatever is in front there, so that window counts too."""
        page = control(name="Article")
        page.kind,page.password,page.press = "text",False,Mock(return_value=False)
        for answer in (False,True):
            with patch.object(A.H,"kind",side_effect=lambda h:"consolewindowclass" if h==7 else "chrome_widgetwin_1"):
                a = self.agent("right click it, then run the script","matters",answer)
                a.window,a.view.items = 1,[page]
                a.ready = a.come = a.reach = a.fly = a.ripple = lambda *x,**k:None
                a.under = lambda x,y:7
                a.perform({"do":"click","id":0,"button":"right"})
            self.assertEqual([q.title for q in self.shown],["Run this?"],a.steps)
            self.assertEqual(a.hands.click.called,answer)

    def test_enter_a_step_after_the_message(self):
        box = control(name="Type a message")
        box.kind,box.value,box.password = "document",None,False
        with patch.object(A.H,"kind",return_value="chrome_widgetwin_1"):
            a = self.agent("send hi to Sam","matters",False)
            a.window,a.typed,a.ready,a.typed_at = 1,"hi",lambda:None,lambda:box
            a.perform({"do":"key","keys":"enter"})
        self.assertEqual([q.title for q in self.shown],["Send this?"],a.steps)
        a.hands.keys.assert_not_called()

    def test_who_can_say_yes(self):
        for strong,text,taken,reply in ((False,"Allow.",True,True),(False,"yes, go ahead",True,True),(False,"yeah and then allow Sam in",False,None),(False,"yes",False,None),
                                        (True,"allow it",True,None),(True,"no",True,False),(False,"don't do it",True,False),(False,"no idea what this is",False,None)):
            q = A.Question(None,"t","d",strong)
            self.assertFalse(q.heard(text),"nobody answers that fast")
            q.asked -= 1
            self.assertEqual((q.heard(text),q.reply),(taken,reply),text)

    def test_the_rules_fit_the_setting(self):
        self.assertEqual(A.rules("never"),A.RULES+A.system.MODEL_RULES)
        for level in ("matters","every"):
            self.assertNotIn("never ask for approval",A.rules(level))
            self.assertIn("The user chose",A.rules(level))
            self.assertIn("If they said no",A.rules(level))


class Refusing(Kept):
    """Sites such as Etsy turn a background reader away. The user's own browser is let in."""
    def setUp(self):
        super().setUp()
        self.there = Pretend()
        self.addCleanup(self.there.server.server_close)
        self.addCleanup(self.there.server.shutdown)

    def fetch(self,status=200,raw=b"",kind="text/html"):
        reply = Mock(status=status)
        reply.getheader.side_effect = lambda name:kind if name=="Content-Type" else None
        reply.read1.side_effect = [raw,b""]
        with patch.object(R,"public",return_value="1.2.3.4"),patch("http.client.HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value = reply
            return R.fetch("https://etsy.com/x")

    def test_what_counts_as_refused(self):
        for more in (dict(status=403),dict(status=429),dict(status=503),dict(raw=b"<title>x</title>"),dict(raw=b"<p>"+b"Please verify you are a human. "*9),
                     dict(raw=b"<p>"+b"Enable JavaScript to go on, thanks. "*9),dict(kind="application/pdf")):
            with self.assertRaises(R.Refused,msg=str(more)):
                self.fetch(**more)
        self.assertIn("Tea",self.fetch(raw=b"<p>"+b"Tea is a drink. "*30))
        with self.assertRaises(RuntimeError) as gone:
            self.fetch(status=404)
        self.assertNotIsInstance(gone.exception,R.Refused)

    def agent(self,texts,title="Etsy - Chrome"):
        app = Mock()
        app.post = lambda job:job()
        a = A.Agent(app,"m",Mock(),7)
        self.addCleanup(a.desk.close)
        a.hands,a.eyes,a.view = Mock(),Mock(),A.View()
        a.hands.pause.side_effect = lambda s:time.sleep(.002)
        self.texts = texts
        a.eyes.uia.words.side_effect = lambda page:self.texts.pop(0) if len(self.texts)>1 else self.texts[0]
        def web(url,done):
            a.window = 8
        a.web = Mock(side_effect=web)
        for p in (patch.object(H,"title",return_value=title),patch.object(A.u,"IsWindow",return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        return a

    def test_it_is_read_in_the_browser_instead(self):
        a = self.agent(["\ufffc\n\n"*50+"Handmade mug $20. "*40])
        a.desk.refused = ["https://etsy.com/a"]
        a.visit()
        self.assertNotIn("\ufffc",a.notes[-1])
        self.assertIn("Handmade mug",a.notes[-1])
        self.assertEqual((a.window,a.desk.refused),(7,[]))
        a.hands.front.assert_called_once_with(7)

    def test_a_check_for_people_is_left_to_the_user(self):
        a = self.agent(["Are you a robot? Press & hold"]*30+["Handmade mug $20. "*40])
        a.desk.refused = ["https://www.etsy.com/a"]
        a.visit()
        self.assertEqual(len(a.said),1)
        self.assertIn("etsy.com wants to check",a.said[0])
        self.assertIn("Handmade mug",a.notes[-1])
        a.hands.click.assert_not_called()

    def test_private_stays_private(self):
        N.save(private=["Etsy"])
        a = self.agent(["secret words "*60])
        a.desk.refused = ["https://etsy.com/a"]
        a.visit()
        self.assertNotIn("secret",a.notes[-1])

    def test_reading_what_is_open(self):
        a = self.agent(["A long article. "*60])
        a.outcome = None
        a.perform({"do":"page"})
        self.assertIn("A long article",a.notes[-1])
        a.eyes.uia.words.side_effect,a.eyes.uia.tree.return_value = lambda page:"",[]
        with patch.object(A.Agent,"whole",return_value=None):
            a.perform({"do":"page"})
        self.assertTrue(a.wants,"an app that is all picture is looked at")


class Settings(Kept):
    def setUp(self):
        super().setUp()
        desktop.system.aware()
        self.root = tk.Tk()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)
        self.errors = []
        self.root.report_callback_exception = lambda *a:self.errors.append(a)

    def pump(self,seconds):
        end = time.monotonic()+seconds
        while time.monotonic()<end:
            self.root.update()
            time.sleep(.004)

    def row(self,name):
        p = self.app.panel
        self.pump(.45)
        i = next(i for i,x in enumerate(p.items) if x[0]==name)
        a,b,r,d = p.drop_box()
        left,top,wide,tall = p.cells()[i]
        x,y = round(a+p.px(left+wide/2)),round(b+p.px(top+tall/2))
        self.assertLess(y,p.H-p.px(20),"every row is on the surface")
        for kind in ("<ButtonPress-1>","<ButtonRelease-1>"):
            self.root.event_generate(kind,x=x,y=y,rootx=x+self.root.winfo_x(),rooty=y+self.root.winfo_y())
            self.root.update()
        self.pump(.15)

    def test_every_setting_by_click(self):
        p = self.app.panel
        self.app.session.use("x"*20)
        self.root.unbind("<FocusOut>")      # Other suites may take the keyboard meanwhile.
        p.menu()
        self.row("Settings")
        self.row("Ask before")
        self.row("Before every step")
        self.assertEqual(N.load()["ask"],"every")
        self.row("Ask before")
        self.row("Voice")
        with patch.object(self.app.session,"ears",return_value=(B.OpenRouter(),None)):
            p.voices()
            self.row("You speak")
            self.row("Japanese")
        self.assertEqual(N.load()["language"],"ja")
        self.row("You speak")
        self.row("Answers out loud")
        self.row("Always")
        self.assertEqual(N.load()["aloud"],"always")
        self.row("Answers out loud")
        with patch("aloud.say") as said:
            self.row("Its voice")
            self.row("George")
            said.assert_called_once()
        self.assertEqual(N.load()["voice"],"george")
        self.row("Its voice")
        self.row("Voice")
        self.row("More")
        with patch("updates.newer") as ask:
            self.row("Check for updates")
            ask.assert_not_called()
        self.assertFalse(N.load()["updates"])
        self.row("What it remembers")
        self.app.kept.boxes[0][1].insert("1.0","my sister is Mina\n\nmy sister is Mina")
        self.app.kept.spots["save"][3]()
        self.assertEqual(N.load()["about"],["my sister is Mina"])
        self.assertEqual(self.errors,[])

    def test_a_question_waits_for_a_button(self):
        p = self.app.panel
        turn = Mock(stage="Waiting for your OK",words="x")
        self.app.turn,self.app.active = turn,True
        for index,reply in ((1,True),(0,False)):
            q = A.Question(turn,"Go ahead and pay?","Press “Pay” in "+"a"*300,True)
            self.app.ask(q)
            self.pump(.7)
            p.blur(Mock(widget=self.root))
            self.assertTrue(p.menu_open,"a click elsewhere does not lose it")
            self.root.event_generate("<Return>")
            self.root.update()
            self.assertIsNone(q.reply,"a key pressed for something else is no yes")
            x1,y1,x2,y2 = p.ask_spots()[index]
            x,y = round((x1+x2)/2),round((y1+y2)/2)
            for kind in ("<ButtonPress-1>","<ButtonRelease-1>"):
                self.root.event_generate(kind,x=x,y=y,rootx=x+self.root.winfo_x(),rooty=y+self.root.winfo_y())
                self.root.update()
            self.assertIs(q.reply,reply,(p.hit(x,y),(x,y),p.ask_spots(),p.menu_open,p.page,p.asking is q,p.H,p.drop_box()))
            p.answered()
            self.assertFalse(p.menu_open)
        self.app.turn,self.app.active = None,False


class Shortcuts(unittest.TestCase):
    def test_names(self):
        for text in ("ctrl+shift+space","ctrl+alt+k","alt+win+f9","ctrl+alt+pagedown"):
            mods,vk = S.chord(text)
            if os.name=="nt":
                self.assertEqual(S.spelled(vk,{m for m,bit in S.MODS if mods&bit}),text)
            else:
                self.assertEqual("+".join([m for m in S.MODS if m in mods]+[vk]),text)
        for bad in ("","k","shift+k","ctrl+","ctrl+foo","meta+k","f5"):
            self.assertIsNone(S.chord(bad),bad)
        self.assertIsNone(S.spelled(65,{"shift"},"a"))
        self.assertEqual(S.pretty("ctrl+shift+space"),"Control+Shift+Space" if sys.platform=="darwin" else "Ctrl+Shift+Space")

    def test_changing_it_while_running(self):
        calls,keys = [],["ctrl+alt+shift+"+k for k in (("f21","f22","f23") if os.name=="nt" else ("f7","f8","f9"))]
        with patch("hotkey.KEYS",{1:(0x4006,0x20,"talk") if os.name=="nt" else ("ctrl+shift+space","talk")}):
            s = S.Summon(calls.append,None,keys[0])
            time.sleep(.2)
            other = S.Summon(calls.append,None,keys[1])
            time.sleep(.2)
            self.assertFalse(s.use(keys[1]),"it belongs to another app")
            self.assertEqual(s.talk,keys[0])
            self.assertTrue(s.use(keys[2]))
            self.assertTrue(other.use(keys[0]),"the old one was let go")
            s.close(),other.close()
            if os.name=="nt":
                s.keys.join(1),other.keys.join(1)
        self.assertEqual(calls,[])


class Updates(unittest.TestCase):
    def test_versions(self):
        for tag,want in (("v9.0","9.0"),("v"+updates.VERSION,""),("v0.1",""),("evil <b>","")):
            with patch("http.client.HTTPSConnection") as conn:
                conn.return_value.getresponse.return_value = Mock(status=200,read=lambda n:json.dumps({"tag_name":tag}).encode())
                self.assertEqual(updates.newer(),want,tag)
        with patch("http.client.HTTPSConnection",side_effect=OSError) if False else patch("http.client.HTTPSConnection") as conn:
            conn.return_value.request.side_effect = OSError
            self.assertIsNone(updates.newer())


if __name__=="__main__":
    unittest.main()
