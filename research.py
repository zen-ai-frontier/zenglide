"""Finding things out without driving a browser. Several questions or pages at once."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from html.parser import HTMLParser
import http.client
import json
import re
import socket
import threading
import time
import urllib.parse
import safe
import spend
from wire import Stopped,Wire

BRIEF = ("Research notes for a writer. Give the most important, specific and current facts that answer the question, "
         "with figures and dates. Say when evidence is weak or disputed. Plain dense lines, no introduction, under 170 words.")
LIMIT = 1_500_000
# What a site shows instead of its page when it thinks a program is asking.
HUMAN = re.compile(r"verif\w* (?:that )?you(?:'| a)re (?:a )?human|are you (?:a )?(?:human|robot)|not a robot|captcha|unusual traffic|press (?:&|and) hold|"
                   r"checking (?:if|your browser)|security (?:check|verification)|human verification|bestätig\w*.{0,40}mensch|vérifi\w*.{0,40}humain|"
                   r"verific\w*.{0,40}(?:human|uman)|robot(?:er|ot)? bist|人間|人机|验证您是|로봇이 아닙니다|не робот",re.I)
SHUT = re.compile(r"access (?:is |has been )?denied|enable (?:javascript|cookies)|javascript (?:is )?(?:required|disabled)|pardon our interruption|just a moment|"
                  r"request blocked|attention required|you have been blocked|please turn (?:javascript )?on",re.I)


class Refused(RuntimeError):
    """The site would not give its page to a background reader. The user's own browser can still open it."""


def ask(looker,question,wires,deep=False):
    """One question to the live web. looker is the (service, key holder) that can search. Returns notes with their sources."""
    if not looker:
        raise RuntimeError("this AI cannot look things up in the background")
    service,authorize = looker
    wire = Wire(authorize,service=service)
    wires.append(wire)
    path,body = service.search(question[:600],BRIEF,deep)
    try:
        reply = wire.guarded(lambda:service.read(wire.request(path,body).read(LIMIT)))
        spend.add(getattr(service,"searcher",body.get("model")),reply.get("usage"))
        text,links = service.found(reply)
        text = text.strip()
        if not text:
            raise KeyError
        links = [f"[{i}] {str(title or '')[:80]} {url}" for i,(title,url) in enumerate(links,1) if url]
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
    try:
        found = {i[4][0] for i in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)}
    except OSError:
        raise RuntimeError("that site could not be found") from None
    if not found or not all(safe.outside(a) for a in found):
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
            if reply.status in (404,410):
                raise RuntimeError("that page does not exist")
            if reply.status!=200:
                raise Refused(f"the site answered {reply.status}")
            kind = reply.getheader("Content-Type") or ""
            if "pdf" in kind:
                raise Refused("that is a PDF")
            if not re.search(r"text/|json|xml",kind):
                raise ValueError("that is a file, not a page")
            raw = b""
            while len(raw)<LIMIT and time.monotonic()<until:
                piece = reply.read1(65536)
                if not piece:
                    break
                raw += piece
        except (OSError,http.client.HTTPException):
            raise Refused("the site did not answer") from None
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
        said = page.text
        if len(said)<200 or len(said)<2500 and (HUMAN.search(page.title+said) or SHUT.search(page.title+said)):
            raise Refused("the page came without its text")
        out = f"{' '.join(page.title.split())[:120]}\n{said[:most]}"
        if links:
            seen = dict.fromkeys(urllib.parse.urljoin(parts.geturl(),x).split("#")[0] for x in page.links if x)
            out += "\nLinks: "+" ".join([x for x in seen if x.startswith("http")][:60])
        return out
    raise Refused("the site kept redirecting")


class Desk:
    """Look-ups running in the background while the agent gets on with other steps."""
    def __init__(self,looker):
        self.looker = looker
        self.pool = None
        self.wires = []
        self.jobs = {}
        self.refused = []               # pages only a real browser may see
        self.stop = threading.Event()

    def add(self,label,work,page=False):
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=8,thread_name_prefix="desk")
        def run():
            if self.stop.is_set():
                raise Stopped()
            return work()
        self.jobs[self.pool.submit(run)] = label,page

    @property
    def busy(self):
        return any(not j.done() for j in list(self.jobs))

    def ask(self,question,deep=False,follow=0):
        self.add(question,lambda:self.sources(ask(self.looker,question,self.wires,deep),follow))

    def sources(self,text,most):
        """The answer, with the words of the pages behind it, so a report rests on what they really say."""
        jobs = self.ahead(re.findall(r"https://[^\s|]+",text.rpartition("\nSources: ")[2])[:most],3500)
        until = time.monotonic()+3.5
        while not all(j.done() for j in jobs.values()) and time.monotonic()<until and not self.stop.is_set():
            time.sleep(.03)
        return text+"".join("\n--- From "+url+"\n"+j.result() for url,j in jobs.items() if j.done() and j.result())

    @staticmethod
    def ahead(urls,most=6000):
        """{address: what its page says, once it is here}. Empty for a page that can't be read this way."""
        def one(url):
            try:
                return fetch(url,most=most)
            except (RuntimeError,ValueError,OSError):
                return ""
        urls = list(dict.fromkeys(urls))
        if not urls:
            return {}
        pool = ThreadPoolExecutor(len(urls),thread_name_prefix="ahead")
        jobs = {url:pool.submit(one,url) for url in urls}
        pool.shutdown(False)
        return jobs

    def read(self,url,links=False):
        self.add(url,lambda:fetch(url,links),True)

    def collect(self,pause,limit=25):
        """Wait for everything. pause() raises when the user stops. Slow ones are left behind after a while."""
        until = time.monotonic()+limit
        while self.jobs and not all(j.done() for j in self.jobs) and time.monotonic()<until:
            pause(.03)
        notes = []
        for job,(label,page) in self.jobs.items():
            if not job.done():
                job.cancel()
                if page:
                    self.refused.append(label)
                    continue
                notes.append(f"### {label}\n(no answer in time)")
                continue
            exc = job.exception()
            if isinstance(exc,Refused):
                self.refused.append(label)
                continue
            notes.append(f"### {label}\n"+(f"(failed: {exc}. Use search and the browser instead)" if exc and not page else f"(failed: {exc})" if exc else job.result()))
        self.jobs = {}
        return notes

    def close(self):
        self.stop.set()
        for wire in list(self.wires):
            wire.cancel()
        if self.pool:
            self.pool.shutdown(False,cancel_futures=True)
