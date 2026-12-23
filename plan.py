"""Using the ChatGPT plan somebody already pays for, the way OpenAI offers it to open-source apps ("Sign in with ChatGPT").

The sign-in happens on OpenAI's own page. What comes back is a pass that lasts an hour and another that renews it. They are
encrypted by Windows for this user, stay on this PC and only ever go to auth.openai.com and api.openai.com.
https://developers.openai.com/siwc/token-sharing-open-source
"""
import base64
import ctypes as c
from ctypes import wintypes as w
import hashlib
import http.client
import http.server
import json
from pathlib import Path
import secrets
import threading
import time
import urllib.parse
import uuid
from brain import Refused

FILE = Path.home()/".zenglide"/"chatgpt.bin"
HOST = "auth.openai.com"
ISSUER = "https://auth.openai.com"
AUTHORIZE,TOKEN,REVOKE,KEYS = "/api/accounts/authorize","/api/accounts/oauth/token","/api/accounts/oauth/revoke","/.well-known/jwks.json"
API = "https://api.openai.com/v1"
USE = "chatgpt.tokens.use.direct"
SCOPE = "openid profile email offline_access resource.invoke "+USE
OVER = {"invalid_grant","invalid_refresh_token","token_expired","refresh_token_expired","refresh_token_invalidated","refresh_token_reused"}
AGAIN = "ChatGPT signed you out. Open the menu, then Settings, Your AI, to sign in again."


class Blob(c.Structure):
    _fields_ = [("size",w.DWORD),("data",c.c_void_p)]


def crypt(raw,lock):
    """Encrypted by Windows so only this user on this PC can read it, or back again."""
    api = c.WinDLL("crypt32",use_last_error=True)
    buf = c.create_string_buffer(raw,len(raw))
    out = Blob()
    call = api.CryptProtectData if lock else api.CryptUnprotectData
    if not call(c.byref(Blob(len(raw),c.addressof(buf))),None,None,None,None,1,c.byref(out)):
        raise OSError("Windows could not do that")
    try:
        return c.string_at(out.data,out.size)
    finally:
        free = c.WinDLL("kernel32").LocalFree
        free.argtypes = [c.c_void_p]
        free(out.data)


def read():
    try:
        got = json.loads(crypt(FILE.read_bytes(),False))
        return got if isinstance(got,dict) else {}
    except (OSError,ValueError):
        return {}


def write(got):
    FILE.parent.mkdir(exist_ok=True)
    spare = FILE.with_suffix(".new")
    spare.write_bytes(crypt(json.dumps(got).encode(),True))
    spare.replace(FILE)


def call(method,path,fields=None):
    """(status, reply) from OpenAI's sign-in service."""
    conn = http.client.HTTPSConnection(HOST,timeout=20)
    try:
        conn.request(method,path,urllib.parse.urlencode(fields) if fields else None,
                     {"Accept":"application/json",**({"Content-Type":"application/x-www-form-urlencoded"} if fields else {})})
        reply = conn.getresponse()
        raw = reply.read(1_000_000)
        try:
            got = json.loads(raw)
        except ValueError:
            got = {}
        return reply.status,got if isinstance(got,dict) else {}
    finally:
        conn.close()


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text+"="*(-len(text)%4))


HEAD = bytes.fromhex("3031300d060960864801650304020105000420")       # what stands before a SHA-256 in an RSA signature


def claims(token,client,nonce=None):
    """What a signed identity says, once its signature and every claim are right."""
    try:
        head,body,sign = token.split(".")
        kind,said = json.loads(unb64(head)),json.loads(unb64(body))
        status,got = call("GET",KEYS)
        key = next(k for k in got.get("keys",[]) if k.get("kid")==kind.get("kid") and k.get("kty")=="RSA")
        n,e = int.from_bytes(unb64(key["n"]),"big"),int.from_bytes(unb64(key["e"]),"big")
        size = (n.bit_length()+7)//8
        want = HEAD+hashlib.sha256(f"{head}.{body}".encode()).digest()
        want = b"\0\1"+b"\xff"*(size-len(want)-3)+b"\0"+want
        audience = said["aud"] if isinstance(said["aud"],list) else [said["aud"]]
        good = (kind.get("alg")=="RS256" and size>=256 and pow(int.from_bytes(unb64(sign),"big"),e,n).to_bytes(size,"big")==want
                and said["iss"]==ISSUER and client in audience and said["exp"]>time.time()-60 and said.get("sub")
                and (nonce is None or secrets.compare_digest(str(said.get("nonce")),nonce)))
    except (ValueError,KeyError,StopIteration,TypeError,OverflowError):
        good = False
    if not good:
        raise Refused("OpenAI's answer didn't check out, so I didn't use it. Try again.")
    return said


class Plan:
    """A signed-in ChatGPT account. Renews its pass by itself."""
    def __init__(self,got=None):
        self.got = got if got is not None else read()
        self.lock = threading.Lock()

    @property
    def ready(self):
        return bool(self.got.get("refresh_token") and self.got.get("client_id"))

    def keep(self,reply):
        self.got.update({k:reply[k] for k in ("access_token","refresh_token","id_token") if reply.get(k)},until=time.time()+min(float(reply.get("expires_in") or 3600),86400))

    def token(self):
        """A pass that is good right now. Two requests at once must not both renew it, because each renewal ends the one before."""
        with self.lock:
            if self.got.get("access_token") and self.got.get("until",0)-time.time()>120:
                return self.got["access_token"]
            if not self.ready:
                raise RuntimeError(AGAIN)
            try:
                status,reply = call("POST",TOKEN,{"grant_type":"refresh_token","client_id":self.got["client_id"],"refresh_token":self.got["refresh_token"],"resource":API})
            except (OSError,http.client.HTTPException):
                raise RuntimeError("Can't reach OpenAI. Check your internet and try again.") from None
            if status!=200 or not isinstance(reply.get("access_token"),str):
                wrong = reply.get("error")
                wrong = wrong.get("code") if isinstance(wrong,dict) else wrong
                if wrong in OVER:
                    self.clear()
                    raise RuntimeError(AGAIN)
                raise RuntimeError("OpenAI's sign-in service had a problem. Try again in a minute.")
            self.keep(reply)
            write(self.got)
            return self.got["access_token"]

    def clear(self):
        """Forget the passes. The name OpenAI gave this copy of Zenglide stays, so signing in again does not add another one."""
        self.got = {k:v for k,v in self.got.items() if k in ("client_id","host","subject")}
        write(self.got)

    def leave(self):
        """Sign out here and at OpenAI. False when OpenAI could not be told."""
        with self.lock:
            token,client = self.got.get("refresh_token"),self.got.get("client_id")
            if not token:
                return True
            self.clear()
        for wait in (0,1,3):
            time.sleep(wait)
            try:
                if call("POST",REVOKE,{"token":token,"token_type_hint":"refresh_token","client_id":client})[0]==200:
                    return True
            except (OSError,http.client.HTTPException):
                pass
        return False


class SignIn:
    """One try at signing in through the browser."""
    path = "/auth/callback"
    def __init__(self,page):
        self.before = read()
        if not self.before.get("host"):
            self.before["host"] = "urn:uuid:"+str(uuid.uuid4())     # Only a random number for this copy, needed before the first try.
            write(self.before)
        self.verifier,self.state,self.nonce = (b64(secrets.token_bytes(n)) for n in (48,24,24))
        self.answer = None
        self.stopped = threading.Event()
        mine = self
        class Page(http.server.BaseHTTPRequestHandler):
            timeout = 5
            def do_GET(self):
                parts = urllib.parse.urlsplit(self.path)
                got = {k:v[0] for k,v in urllib.parse.parse_qs(parts.query).items()}
                if parts.path!=mine.path:
                    self.send_error(404)
                    return
                ours = secrets.compare_digest(got.get("state","").encode(),mine.state.encode()) and got.get("iss",ISSUER)==ISSUER
                good = ours and bool(got.get("code"))
                raw = (page%(("You're signed in","You can close this tab and go back to Zenglide.") if good else
                             ("Not signed in","Close this tab and try again from Zenglide."))).encode()
                self.send_response(200 if good else 400)
                for name,value in (("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(raw))),("Referrer-Policy","no-referrer")):
                    self.send_header(name,value)
                self.end_headers()
                self.wfile.write(raw)
                if ours and (good or got.get("error")):
                    mine.answer = got
            def log_message(self,*_):
                pass                    # The address holds the code.
        self.server = http.server.HTTPServer(("127.0.0.1",0),Page)
        self.server.timeout = .3
        self.back = f"http://127.0.0.1:{self.server.server_port}{self.path}"
        known = self.before.get("client_id")
        self.address = f"https://{HOST}{AUTHORIZE}?"+urllib.parse.urlencode({
            **({"client_id":known} if known else {"client_id":"dynamic_agent_client","agent_name_hint":"Zenglide"}),"ext_agent_host_id":self.before["host"],
            "response_type":"code","redirect_uri":self.back,"scope":SCOPE,"resource":API,"state":self.state,"nonce":self.nonce,
            "code_challenge_method":"S256","code_challenge":b64(hashlib.sha256(self.verifier.encode()).digest())})

    def cancel(self):
        self.stopped.set()

    def wait(self,patience=600):
        """A Plan, or None when it was cancelled. Runs off the UI thread."""
        try:
            for _ in range(round(patience/.3)):
                if self.stopped.is_set():
                    return None
                self.server.handle_request()
                if self.answer:
                    break
            else:
                raise Refused("That took too long, so the sign-in expired. Try again.")
        finally:
            self.server.server_close()
        got,known = self.answer,self.before.get("client_id")
        if got.get("error"):
            raise Refused("You didn't allow it, so nothing was connected." if got["error"]=="access_denied" else "OpenAI didn't finish that sign-in. Try again.")
        client = got.get("client_id") or known
        if not client or known and client!=known:
            raise Refused("OpenAI's answer didn't check out, so I didn't use it. Try again.")
        try:
            status,reply = call("POST",TOKEN,{"grant_type":"authorization_code","client_id":client,"code":got["code"],"code_verifier":self.verifier,
                                              "redirect_uri":self.back,"resource":API})
            if status!=200 or not all(isinstance(reply.get(k),str) for k in ("access_token","refresh_token","id_token")):
                raise Refused("OpenAI didn't accept that sign-in. Try again.")
            who = claims(reply["id_token"],client,self.nonce)
        except (OSError,http.client.HTTPException):
            raise Refused("Can't reach OpenAI. Check your internet and try again.") from None
        if USE not in str(reply.get("scope") or got.get("scope") or "").split():
            raise Refused("Zenglide needs the part that lets it use your plan. Try again and leave that switched on.")
        plan = Plan({"client_id":client,"host":self.before["host"],"subject":who["sub"]})
        plan.keep(reply)
        return plan
