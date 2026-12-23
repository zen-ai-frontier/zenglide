"""Finding things out without driving a browser. Several questions or pages at once."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.parse
import spend
from wire import PATH
from wire import Stopped,Wire

SEARCHER = "perplexity/sonar"       # searches and answers in about two seconds
BRIEF = ("Research notes for a writer. Give the most important, specific and current facts that answer the question, "
         "with figures and dates. Say when evidence is weak or disputed. Plain dense lines, no introduction, under 170 words.")
LIMIT = 1_500_000


def ask(authorize,question,wires,deep=False):
    """One question to the live web. Returns notes with their sources."""
    wire = Wire(authorize)
    wires.append(wire)
    body = {"model":SEARCHER,"max_tokens":900 if deep else 600,"provider":{"data_collection":"deny"},
            "web_search_options":{"search_context_size":"high" if deep else "low"},
            "messages":[{"role":"system","content":BRIEF},{"role":"user","content":question[:600]}]}
    try:
        reply = wire.guarded(lambda:json.loads(wire.request(PATH,body).read(LIMIT)))
        spend.add(SEARCHER,reply.get("usage"))
        message = reply["choices"][0]["message"]
        text = str(message.get("content") or "").strip()
        links = [a.get("url_citation",{}) for a in message.get("annotations") or [] if isinstance(a,dict)]
        links = [f"[{i}] {str(x.get('title') or '')[:80]} {x.get('url')}" for i,x in enumerate(links,1) if x.get("url")]
        return text+("\nSources: "+" | ".join(links[:8]) if links else "")
    except (KeyError,IndexError,TypeError,AttributeError):
        raise RuntimeError("the search gave no answer") from None
    finally:
        wire.drop()


class Page(HTMLParser):
    SKIP = {"script","style","noscript","svg","template","nav","footer","form","iframe"}
    BREAK = {"p","br","div","li","tr","h1","h2","h3","h4","section","article","table","ul","ol"}
    VOID = {"br","img","hr","input","meta","link","source","wbr"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out,self.links,self.title = [],[],""
        self.skip,self.naming = [],False

    def handle_starttag(self,tag,attrs):
        if tag in self.SKIP and tag not in self.VOID:
            self.skip.append(tag)
        if tag=="title":
            self.naming = True
        if tag in self.BREAK:
            self.out.append("\n")
        if tag=="a":
            self.links.append(dict(attrs).get("href") or "")

    def handle_endtag(self,tag):
        if tag in self.skip:
            while self.skip.pop()!=tag:
                pass
        if tag=="title":
            self.naming = False
        if tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self,data):
        if self.naming:
            self.title += data
        elif not self.skip:
            self.out.append(data)

    @property
    def text(self):
        lines = (" ".join(x.split()) for x in "".join(self.out).split("\n"))
        return "\n".join(x for x in lines if x)


def public(host,port):
    """The address to connect to. Pages may never point Zenglide at this PC or the home network."""
    found = {i[4][0] for i in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)}
    if not found or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise ValueError("only public web pages can be read")
    return sorted(found,key=lambda a:":" in a)[0]


def fetch(url,links=False,most=7000):
    """Read a public page as text, without a browser, cookies or scripts."""
    until = time.monotonic()+12
    for _ in range(5):
        parts = urllib.parse.urlsplit(url if "://" in url else "https://"+url)
        if parts.scheme not in ("http","https") or not parts.hostname or parts.username:
            raise ValueError("only web addresses can be read")
        port = parts.port or (443 if parts.scheme=="https" else 80)
        address = public(parts.hostname,port)
        conn = (http.client.HTTPSConnection if parts.scheme=="https" else http.client.HTTPConnection)(parts.hostname,port,timeout=7)
        # Connect to the address that was checked, not to whatever the name says a moment later.
        conn._create_connection = lambda _,*a,**k:socket.create_connection((address,port),*a,**k)
        try:
            path = urllib.parse.quote(parts.path or "/",safe="/%:@!$&'()*+,;=~-._")+("?"+urllib.parse.quote(parts.query,safe="/%:@!$&'()*+,;=~-._?") if parts.query else "")
            conn.request("GET",path,headers={"User-Agent":"Mozilla/5.0 (compatible; Zenglide)","Accept":"text/html,text/plain,application/json",
                                             "Accept-Language":"en","Accept-Encoding":"identity"})
            reply = conn.getresponse()
            if reply.status in (301,302,303,307,308) and reply.getheader("Location"):
                url = urllib.parse.urljoin(parts.geturl(),reply.getheader("Location"))
                continue
            if reply.status!=200:
                raise RuntimeError(f"the site answered {reply.status}")
            kind = reply.getheader("Content-Type") or ""
            if not re.search(r"text/|json|xml",kind):
                raise ValueError("that is a file, not a page")
            raw = b""
            while len(raw)<LIMIT and time.monotonic()<until:
                piece = reply.read1(65536)
                if not piece:
                    break
                raw += piece
        except (OSError,http.client.HTTPException):
            raise RuntimeError("the site did not answer") from None
        finally:
            conn.close()
        coding = re.search(r"charset=[\"']?([\w-]+)",kind) or re.search(rb"charset=[\"']?([\w-]+)",raw[:3000])
        coding = coding[1] if coding else "utf-8"
        try:
            text = raw.decode(coding if isinstance(coding,str) else coding.decode(),"replace")
        except LookupError:
            text = raw.decode("utf-8","replace")
        if "html" not in kind:
            return text[:most]
        page = Page()
        page.feed(text)
        out = f"{' '.join(page.title.split())[:120]}\n{page.text[:most]}"
        if links:
            seen = dict.fromkeys(urllib.parse.urljoin(parts.geturl(),x).split("#")[0] for x in page.links if x)
            out += "\nLinks: "+" ".join([x for x in seen if x.startswith("http")][:60])
        return out
    raise RuntimeError("the site kept redirecting")


class Desk:
    """Look-ups running in the background while the agent gets on with other steps."""
    def __init__(self,authorize):
        self.authorize = authorize
        self.pool = None
        self.wires = []
        self.jobs = {}
        self.stop = threading.Event()

    def add(self,label,work):
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=8,thread_name_prefix="desk")
        def run():
            if self.stop.is_set():
                raise Stopped()
            return work()
        self.jobs[self.pool.submit(run)] = label

    def ask(self,question,deep=False):
        self.add(question,lambda:ask(self.authorize,question,self.wires,deep))

    def read(self,url,links=False):
        self.add(url,lambda:fetch(url,links))

    def collect(self,pause,limit=25):
        """Wait for everything. pause() raises when the user stops. Slow ones are left behind after a while."""
        until = time.monotonic()+limit
        while self.jobs and not all(j.done() for j in self.jobs) and time.monotonic()<until:
            pause(.03)
        notes = []
        for job,label in self.jobs.items():
            if not job.done():
                job.cancel()
                notes.append(f"### {label}\n(no answer in time)")
                continue
            exc = job.exception()
            notes.append(f"### {label}\n"+(f"(failed: {exc})" if exc else job.result()))
        self.jobs = {}
        return notes

    def close(self):
        self.stop.set()
        for wire in list(self.wires):
            wire.cancel()
        if self.pool:
            self.pool.shutdown(False,cancel_futures=True)
