"""The plans people already pay for: signing in with ChatGPT, and the Claude and ChatGPT apps working the PC. Nothing real is contacted."""
import pretend  # noqa: F401  before anything that looks for the user's folder
import base64
import hashlib
import http.server
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tomllib
import unittest
import urllib.parse
import urllib.request
from unittest.mock import Mock,patch
APP = Path(__file__).resolve().parent/"dist/Zenglide.pyzw"
sys.path.insert(0,str(APP))
import brain as B
import bridge
import desktop
import door as D
import notes as N
import plan as P
import safety
import vault
import wire as W


def prime(bits,rng):
    while True:
        n = rng.getrandbits(bits)|1|3<<bits-2
        if all(n%q for q in (3,5,7,11,13,17,19,23,29,31,37)) and pow(2,n-1,n)==1 and (n-1)%65537:
            return n


rng = random.Random(7)                  # Only for these tests, and never used to sign anything real.
p,q = prime(1024,rng),prime(1024,rng)
MOD,EXP,SECRET = p*q,65537,pow(65537,-1,(p-1)*(q-1))


def signed(said,alg="RS256",mod=MOD,secret=SECRET):
    text = P.b64(json.dumps({"alg":alg,"kid":"k1"}).encode())+"."+P.b64(json.dumps(said).encode())
    raw = P.HEAD+hashlib.sha256(text.encode()).digest()
    block = b"\0\1"+b"\xff"*(256-len(raw)-3)+b"\0"+raw
    return text+"."+P.b64(pow(int.from_bytes(block,"big"),secret,mod).to_bytes(256,"big"))


class OpenAI:
    """Its sign-in service, as documented."""
    def __init__(self):
        self.asked,self.fail,self.nonce,self.change,self.serial = [],None,"",{},0

    def __call__(self,method,path,fields=None):
        self.asked.append((method,path,fields))
        if path==P.KEYS:
            return 200,{"keys":[{"kid":"k1","kty":"RSA","n":P.b64(MOD.to_bytes(256,"big")),"e":P.b64(EXP.to_bytes(3,"big"))}]}
        if self.fail:
            return self.fail
        if path==P.REVOKE:
            return 200,{}
        self.serial += 1
        said = {"iss":P.ISSUER,"aud":["oaiapp_1"],"exp":time.time()+600,"sub":"user-1","nonce":self.nonce,**self.change}
        return 200,{"access_token":f"mock-pass-{self.serial}","refresh_token":f"mock-renew-{self.serial}","id_token":signed(said),"expires_in":3600,"scope":P.SCOPE}


class Place(unittest.TestCase):
    """Every file these tests touch is in a folder of their own."""
    def setUp(self):
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.room = Path(room.name)
        for where,value in ((P,"FILE"),(N,"FILE"),(D,"FILE"),(bridge,"FILE")):
            name = {P:"chatgpt.bin",N:"notes.json"}.get(where,"door.json")
            self.use(patch.object(where,value,self.room/"z"/name))
        (self.room/"z").mkdir()
        self.use(patch.dict(os.environ,{"LOCALAPPDATA":str(self.room/"local"),"APPDATA":str(self.room/"roam"),"CODEX_HOME":str(self.room/"codex")}))
        self.use(patch.object(vault,"load",return_value=None))
        self.use(patch.object(vault,"save"))
        self.use(patch.object(vault,"delete"))
        if os.name!="nt":           # these keep one settings folder, wherever Windows may have two
            self.use(patch.object(D,"claude",lambda:[f for f in (self.room/"local/Packages/Claude_x/LocalCache/Roaming/Claude",self.room/"roam/Claude") if f.is_dir()]))

    def use(self,patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()


class SignIn(Place):
    def setUp(self):
        super().setUp()
        self.there = OpenAI()
        self.use(patch.object(P,"call",self.there))

    def sign_in(self,change=None,**extra):
        trying = P.SignIn("<p>%s %s</p>")
        asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(trying.address).query))
        self.there.nonce,self.there.change = asked["nonce"],change or {}
        back = {"code":"c1","state":asked["state"],"client_id":"oaiapp_1",**extra}
        def visit():
            try:
                urllib.request.urlopen(asked["redirect_uri"]+"?"+urllib.parse.urlencode({k:v for k,v in back.items() if v}),timeout=5).read()
            except OSError:
                pass
        threading.Thread(target=visit,daemon=True).start()
        return asked,trying

    def test_the_whole_way(self):
        asked,trying = self.sign_in()
        self.assertEqual((asked["client_id"],asked["agent_name_hint"],asked["code_challenge_method"]),("dynamic_agent_client","Zenglide","S256"))
        self.assertTrue(asked["redirect_uri"].startswith("http://127.0.0.1:"))
        plan = trying.wait()
        fields = self.there.asked[0][2]
        self.assertEqual(P.b64(hashlib.sha256(fields["code_verifier"].encode()).digest()),asked["code_challenge"])
        self.assertEqual((fields["redirect_uri"],fields["client_id"]),(asked["redirect_uri"],"oaiapp_1"))
        P.write(plan.got)
        self.assertNotIn(b"mock-",P.FILE.read_bytes(),"the passes are not readable on the disk")
        self.assertEqual(P.Plan().token(),"mock-pass-1")
        # The next time it is the same copy of Zenglide, not another one in the user's list.
        again,trying = self.sign_in()
        self.assertEqual((again["client_id"],again["ext_agent_host_id"]),("oaiapp_1",asked["ext_agent_host_id"]))
        self.assertNotIn("agent_name_hint",again)
        trying.cancel()
        trying.wait()

    def test_an_answer_that_is_not_right(self):
        for change in ({"nonce":"other"},{"aud":["someone"]},{"iss":"https://evil.example"},{"exp":1}):
            with self.subTest(change),self.assertRaises(B.Refused):
                self.sign_in(change)[1].wait()
        for extra in ({"code":"","error":"access_denied"},{"client_id":""}):
            with self.subTest(extra),self.assertRaises(B.Refused):
                self.sign_in(**extra)[1].wait()
        _,trying = self.sign_in(state="guess")
        with self.assertRaises(B.Refused):
            trying.wait(1.5)            # Another program's answer is not even looked at.
        good = {"iss":P.ISSUER,"aud":"a","exp":time.time()+99,"sub":"u"}
        self.assertEqual(P.claims(signed(good),"a")["sub"],"u")
        head,body,sign = signed(good).split(".")
        for bad in (f"{head}.{P.b64(json.dumps({**good,'sub':'me'}).encode())}.{sign}",signed(good,"none"),"x.y.z",""):
            with self.assertRaises(B.Refused):
                P.claims(bad,"a")

    def test_renewing_once_for_everybody(self):
        plan = P.Plan({"client_id":"oaiapp_1","host":"h","access_token":"old","refresh_token":"mock-renew-0","until":0})
        got = []
        crowd = [threading.Thread(target=lambda:got.append(plan.token())) for _ in range(8)]
        [t.start() for t in crowd]
        [t.join() for t in crowd]
        self.assertEqual(set(got),{"mock-pass-1"})
        self.assertEqual(len(self.there.asked),1)
        self.assertEqual(P.read()["refresh_token"],"mock-renew-1","the new one is kept before it is used")

    def test_signed_out_there_or_here(self):
        full = {"client_id":"oaiapp_1","host":"h","access_token":"old","refresh_token":"mock-renew-0","until":0}
        plan = P.Plan(dict(full))
        self.there.fail = 500,{}
        with self.assertRaises(RuntimeError):
            plan.token()
        self.assertTrue(plan.ready,"a bad minute at OpenAI does not sign anybody out")
        self.there.fail = 400,{"error":"invalid_grant"}
        with self.assertRaisesRegex(RuntimeError,"sign in again"):
            plan.token()
        self.assertFalse(P.Plan().ready)
        self.there.fail,plan = None,P.Plan(dict(full))
        self.assertTrue(plan.leave())
        self.assertEqual(self.there.asked[-1][1:],(P.REVOKE,{"token":"mock-renew-0","token_type_hint":"refresh_token","client_id":"oaiapp_1"}))
        self.assertEqual(set(P.read()),{"client_id","host"})


class Thinking(unittest.TestCase):
    """Requests on the plan."""
    def setUp(self):
        mine = self
        self.asked,self.status,self.lines = [],200,[]
        class Page(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self,*_): pass
            def do_GET(self): self.give(b'{"models":[{"slug":"gpt-hidden","visibility":"hide"},{"slug":"gpt-9","visibility":"list"}]}')
            def do_POST(self):
                mine.asked.append((dict(self.headers),json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.give("".join("data: "+json.dumps(x)+"\n\n" for x in mine.lines).encode() if mine.status==200 else json.dumps(mine.lines).encode())
            def give(self,raw):
                self.send_response(mine.status)
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        server = http.server.ThreadingHTTPServer(("127.0.0.1",0),Page)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.service = B.ChatGPT()
        self.service.host,self.service.port,self.service.secure = "127.0.0.1",server.server_port,False
        self.key = Mock(token=lambda:"mock-pass")

    def run_it(self):
        got = []
        W.Wire(lambda h:self.service.headers(self.key,h),service=self.service).lines({"model":"m","max_tokens":9,"temperature":0,"messages":[
            {"role":"system","content":"rules"},{"role":"assistant","content":"before"},{"role":"user","content":[{"type":"text","text":"look"},{"type":"image_url","image_url":{"url":B.PIXEL}}]}]},got.append)
        return got

    def test_a_request(self):
        self.lines = [{"type":"response.created"},{"type":"response.output_text.delta","delta":'{"do":"done"}'},{"type":"response.completed","response":{"output":[]}}]
        self.assertEqual(self.run_it(),['{"do":"done"}'])
        headers,body = self.asked[0]
        self.assertEqual(headers["Authorization"],"Bearer mock-pass")
        self.assertEqual(set(body),{"model","instructions","input","reasoning","store","stream"},"only what OpenAI allows")
        self.assertEqual((body["store"],body["stream"],body["instructions"]),(False,True,"rules"))
        self.assertEqual([[c["type"] for c in t["content"]] for t in body["input"]],[["output_text"],["input_text","input_image"]])

    def test_the_limit_is_said_plainly(self):
        self.lines = [{"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}]
        with self.assertRaisesRegex(RuntimeError,"limit of your ChatGPT plan"):
            self.run_it()
        self.asked.clear()
        self.status,self.lines = 429,{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}
        with self.assertRaisesRegex(RuntimeError,"limit of your ChatGPT plan"):
            self.run_it()
        self.assertEqual(len(self.asked),1,"asking again would not help")
        self.status,self.lines = 403,{"detail":{"code":"subscription_sharing_user_not_eligible"}}
        with self.assertRaisesRegex(RuntimeError,"doesn't allow"):
            self.run_it()

    def test_answers_in_one_piece_and_models(self):
        self.lines = [{"type":"response.output_item.done","item":{"type":"message","content":[{"text":"Tea is old","annotations":[{"url":"https://a.b","title":"A"}]}]}},{"type":"response.completed","response":{}}]
        raw = "".join("data: "+json.dumps(x)+"\n\n" for x in self.lines).encode()
        self.assertEqual(self.service.found(self.service.read(raw))[0],"Tea is old")
        with self.assertRaises(ValueError):
            self.service.read(raw.split(b"\n\n")[0])
        names = self.service.listed({"models":[{"slug":"gpt-hidden","visibility":"hide"},{"slug":"gpt-9","visibility":"list"}]})
        self.assertEqual(names,["gpt-9"])
        self.assertEqual(self.service.choose(names).quick_model,"gpt-9")


class Talk(unittest.TestCase):
    """What the Claude and ChatGPT apps hear from the helper."""
    def ask(self,method,params=None,server=None):
        return (server or bridge.Server(Mock())).answer({"jsonrpc":"2.0","id":1,"method":method,**({"params":params} if params is not None else {})})

    def test_the_old_and_the_new_way(self):
        got = self.ask("initialize",{"protocolVersion":"2025-06-18","clientInfo":{"name":"claude-ai"}})["result"]
        self.assertEqual((got["protocolVersion"],got["serverInfo"]["name"]),("2025-06-18","zenglide"))
        self.assertEqual(self.ask("initialize",{"protocolVersion":"1999"})["result"]["protocolVersion"],bridge.OLD[0])
        meta = {"_meta":{"io.modelcontextprotocol/protocolVersion":bridge.NEW}}
        self.assertEqual(self.ask("server/discover",meta)["result"]["supportedVersions"],[bridge.NEW])
        self.assertEqual(self.ask("tools/list",meta)["result"]["resultType"],"complete")
        self.assertNotIn("resultType",self.ask("tools/list")["result"])
        self.assertEqual(self.ask("nonsense")["error"]["code"],-32601)
        self.assertIsNone(bridge.Server(Mock()).answer({"jsonrpc":"2.0","method":"notifications/initialized"}))
        for tool in bridge.TOOLS:
            self.assertLess(len(tool["description"]),4096)
        self.assertLess(len(bridge.GUIDE),4096)

    def test_a_call(self):
        line = Mock()
        line.ask.return_value = {"text":"hello","picture":"AAAA"}
        got = self.ask("tools/call",{"name":"see_pc","arguments":{"task":"t"}},bridge.Server(line))["result"]
        self.assertEqual([c["type"] for c in got["content"]],["text","image"])
        line.ask.side_effect = bridge.Away("not open")
        self.assertTrue(self.ask("tools/call",{"name":"see_pc"},bridge.Server(line))["result"]["isError"])
        self.assertEqual(self.ask("tools/call",{"name":"other"},bridge.Server(line))["error"]["code"],-32602)


class Joining(Place):
    """Only our own line in those apps' settings is ever touched. These are made-up copies."""
    def test_claude(self):
        homes = [self.room/"local/Packages/Claude_x/LocalCache/Roaming/Claude",self.room/"roam/Claude"]
        self.assertIsNone(D.joined("claude"))
        [h.mkdir(parents=True) for h in homes]
        file = homes[0]/"claude_desktop_config.json"
        before = {"mcpServers":{"other":{"command":"x"}},"theme":"dark é"}
        file.write_text(json.dumps(before),encoding="utf-8")
        self.assertFalse(D.joined("claude"))
        D.join("claude",True)
        self.assertTrue(D.joined("claude"))
        got = json.loads(file.read_text(encoding="utf-8"))
        self.assertEqual(got["mcpServers"]["zenglide"]["env"],{bridge.FLAG:"1"})
        self.assertEqual((got["mcpServers"]["other"],got["theme"]),({"command":"x"},"dark é"))
        D.join("claude",False)
        self.assertEqual(json.loads(file.read_text(encoding="utf-8")),before)
        file.write_text("{broken",encoding="utf-8")
        with self.assertRaises(B.Refused):
            D.join("claude",True)
        self.assertEqual(file.read_text(encoding="utf-8"),"{broken")

    def test_chatgpt(self):
        self.assertIsNone(D.joined("codex"))
        (self.room/"codex").mkdir()
        file = self.room/"codex/config.toml"
        before = '# mine\nmodel = "x"\n\n[mcp_servers.node_repl]\ncommand = "node"\n\n[mcp_servers.node_repl.env]\nA = "1"\n\n[projects.\'c:\\a\']\ntrust = "yes"\n'
        file.write_bytes(before.encode())
        for _ in range(2):              # Twice must not leave two.
            D.join("codex",True)
        got = tomllib.loads(file.read_text(encoding="utf-8"))
        self.assertEqual(got["mcp_servers"]["zenglide"]["env"],{bridge.FLAG:"1"})
        self.assertTrue(file.read_text(encoding="utf-8").startswith(before.rstrip()))
        with patch.object(D,"command",return_value=("C:\\moved é\\Zenglide.exe",[])):
            D.mend()
            self.assertEqual(tomllib.loads(file.read_text(encoding="utf-8"))["mcp_servers"]["zenglide"]["command"],"C:\\moved é\\Zenglide.exe")
        D.join("codex",False)
        self.assertEqual(file.read_text(encoding="utf-8").strip(),before.strip())
        for odd in ("[broken",'[mcp_servers]\nzenglide = {command="a"}\n'):
            file.write_text(odd,encoding="utf-8")
            with self.assertRaises(B.Refused):
                D.join("codex",True)
            self.assertEqual(file.read_text(encoding="utf-8"),odd)


class Working(Place):
    """An app at the door of a running Zenglide. The screen is pretend, so nothing real is touched."""
    def setUp(self):
        super().setUp()
        desktop.system.aware()
        home = self.room/"roam/Claude"
        home.mkdir(parents=True)
        D.join("claude",True)
        self.root = tk.Tk()
        self.app = desktop.Desktop(self.root)
        self.addCleanup(self.app.close)
        self.app.doors()
        self.app.apps = Mock(names={"a":1})
        view = Mock(text="WINDOW Notes\n0 button \"Save\"",image=None,items=[])
        eyes = self.use(patch("agent.Eyes")).return_value
        eyes.look.return_value = view
        self.use(patch.object(D.Guest,"follow"))
        self.use(patch.object(D.Guest,"titles",return_value=["Notes"]))
        self.did = []
        self.use(patch.object(D.Guest,"perform",lambda g,step:(self.did.append(step),g.steps.append("Did "+step["do"]))))
        self.line = bridge.Line()
        self.addCleanup(self.line.close)
        self.use(patch.object(bridge.Line,"wake"))

    def pump(self,until,limit=6):
        end = time.monotonic()+limit
        while time.monotonic()<end and not until():
            self.root.update()
            time.sleep(.004)
        self.assertTrue(until())

    def ask(self,tool="use_pc",line=None,who="claude-ai",**args):
        got = []
        def run():
            try:
                got.append((line or self.line).ask({"who":who,"tool":tool,"args":{"task":"tidy up",**args}}))
            except bridge.Away as exc:
                got.append({"text":str(exc),"wrong":True})
        threading.Thread(target=run,daemon=True).start()
        return got

    def allow(self,yes=True):
        self.pump(lambda:self.app.panel.asking)
        q = self.app.panel.asking
        self.assertEqual(q.title,f"Let Claude use this {dict(nt='PC').get(os.name,'Mac' if sys.platform=='darwin' else 'computer')}?")
        self.assertTrue(q.strong,"a voice from the television is not enough")
        self.assertEqual(self.did,[])
        q.reply = yes

    def test_asks_once_then_works(self):
        got = self.ask(steps=[{"do":"open","app":"Notes"},{"do":"research","text":"x"}])
        self.allow()
        self.pump(lambda:got)
        self.assertIn("Did open",got[0]["text"])
        self.assertIn('0 button "Save"',got[0]["text"])
        self.assertEqual([s["do"] for s in self.did],["open"])
        self.assertEqual(self.app.turn.level,"matters")
        again = self.ask("see_pc")
        self.pump(lambda:again)
        self.assertNotIn("wrong",again[0])
        self.pump(lambda:self.app.turn.resting)
        # What the user asks here comes before an app that is only thinking.
        self.app.session.use("x"*20)
        with patch("desktop.Agent.start"),patch.object(self.app,"race",return_value=Mock()):
            self.app.tell("write a poem about rain")
            self.assertNotIsInstance(self.app.turn,D.Guest)
            busy = self.ask("see_pc")
            self.pump(lambda:busy)
        self.assertIn("busy",busy[0]["text"])

    def test_no_and_stop(self):
        got = self.ask(steps=[{"do":"open","app":"Notes"}])
        self.allow(False)
        self.pump(lambda:got)
        self.assertIn("did not allow",got[0]["text"])
        self.pump(lambda:not self.app.active)
        got = self.ask(steps=[{"do":"open","app":"Notes"}])
        self.allow()
        self.pump(lambda:got)
        with patch.object(D.Guest,"one",lambda g,*_:[g.check() or time.sleep(.02) for _ in range(400)]):
            slow = self.ask(steps=[{"do":"open","app":"Notes"}])
            self.pump(lambda:not self.app.turn.resting)
            self.app.panel.escape()
            self.pump(lambda:slow)
        self.assertEqual(slow[0]["text"],D.STOPPED)
        after = self.ask("see_pc")
        self.pump(lambda:after)
        self.assertEqual(after[0]["text"],D.STOPPED,"it cannot simply start again")

    def test_only_with_the_key_and_only_while_on(self):
        import socket
        port = json.loads(D.FILE.read_text())["port"]
        for first in (b'{"key":"guess"}\n',b"[]\n",b"GET / HTTP/1.1\n"):
            with socket.create_connection(("127.0.0.1",port),3) as s:
                s.settimeout(6)
                s.sendall(first)
                try:
                    self.assertEqual(s.recv(99),b"")
                except ConnectionError:
                    pass
        D.join("claude",False)
        self.app.doors()
        self.assertIsNone(self.app.way_in)
        self.assertFalse(D.FILE.exists())
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1",port),1)

    def test_everything_can_be_taken_back(self):
        P.write({"client_id":"c","host":"h","refresh_token":"mock-renew-0"})
        self.app.projects,self.app.phone = Mock(),Mock()
        self.app.projects.forget.return_value = []
        (P.FILE.parent/"phone.bin").write_bytes(b"x")
        with patch.object(P,"call",return_value=(200,{})) as call:
            card = safety.show(self.app)
            card.spots["wipe"][3]()
            self.assertTrue(P.FILE.exists(),"one press is not enough")
            with patch("shortcut.place",return_value=self.room/"a.lnk"),patch("shortcut.startup",return_value=self.room/"b.lnk"):
                card.spots["wipe"][3]()
        self.app.projects.forget.assert_called_once()
        self.app.phone.forget.assert_called_once()
        self.assertEqual(call.call_args[0][1],P.REVOKE)
        self.assertFalse(D.joined("claude"))
        self.assertFalse(any((self.room/"z").iterdir()),list((self.room/"z").iterdir()))


class Helper(Place):
    def test_the_real_helper_program(self):
        """Started the way Claude starts it: pythonw, with only pipes to talk through."""
        asks = [{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","clientInfo":{"name":"claude-ai"}}},
                {"jsonrpc":"2.0","method":"notifications/initialized"},{"jsonrpc":"2.0","id":2,"method":"tools/list"}]
        exe = Path(sys.executable).with_name("pythonw.exe") if os.name=="nt" else Path(sys.executable)
        got = subprocess.run([str(exe),"-E","-P",str(APP)],input=b"".join(json.dumps(x).encode()+b"\n" for x in asks)+b"nonsense\n",
                             capture_output=True,timeout=30,env={**os.environ,bridge.FLAG:"1"})
        replies = [json.loads(x) for x in got.stdout.splitlines()]
        self.assertEqual([r.get("id") for r in replies],[1,2,None])
        self.assertEqual([t["name"] for t in replies[1]["result"]["tools"]],["see_pc","use_pc"])


if __name__=="__main__":
    unittest.main()
