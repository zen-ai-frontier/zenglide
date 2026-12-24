"""The AI services Zenglide can run on. Each user brings a key of their own, and a key only ever goes to the service it belongs to.

Everything else in the app writes one kind of request. A service turns that into its own kind, and its answers back.
"""
import base64
import http.client
import ipaddress
import json
import re
import urllib.parse

VERSION = "2026-10-21"          # of the Claude API
PIXEL = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAIAAAD8GO2jAAAAO0lEQVR4nO3RsREAMAjDQJPhM10mosoIoqHTD2DuRN1+2XRW1+OBAX+ATIRMhEyETIRMhEyETIRMFPIBZnUCjAakrKIAAAAASUVORK5CYII=")
WRITE = "Write down exactly what is said in this recording, in the language spoken. Only the words, nothing else. If nobody speaks, answer with nothing."


class Refused(ValueError):
    """Said to the user as it is."""


def plain(messages):
    """Messages without the marks that only some services understand."""
    out = []
    for m in messages:
        content = m["content"]
        if isinstance(content,list) and all(x.get("type")=="text" for x in content):
            content = "\n".join(x["text"] for x in content)
        elif isinstance(content,list):
            content = [{k:v for k,v in x.items() if k!="cache_control"} for x in content]
        out.append({**m,"content":content})
    return out


class Service:
    """One that speaks the way OpenAI does, which most do."""
    id = name = host = ""
    port,secure = None,True
    chat,models = "/v1/chat/completions","/v1/models"
    speech = None               # where sound goes, if it can turn that into words
    hears = ""                  # with this model
    mouth = None                # where words go, if it can say them out loud
    says = ""                   # with this model
    price = 0.                  # dollars a letter, where the service does not tell
    voices = {}                 # its own names for ours
    looks = False               # whether it can search the web in the background
    keys = ""                   # the page where people get a key
    money = ""                  # and where they see what they spend
    quick = careful = ()        # models to use, the best first
    copies = 1                  # how many times to ask at once
    needs_key = True
    help = {}                   # its own words for what went wrong

    def __init__(self,quick=None,careful=None):
        self.quick_model = quick or self.quick and self.quick[0] or ""
        self.careful_model = careful or self.careful and self.careful[0] or self.quick_model

    def connection(self,timeout=30,factory=None):
        make = factory or (http.client.HTTPSConnection if self.secure else http.client.HTTPConnection)
        return make(self.host,timeout=timeout) if self.port is None else make(self.host,self.port,timeout=timeout)

    def headers(self,key,headers):
        if key:
            headers["Authorization"] = "Bearer "+key

    def effort(self,body):
        return {"reasoning_effort":"low"}

    def body(self,body):
        out = {"model":body["model"],"messages":plain(body["messages"]),"max_tokens":body["max_tokens"],**self.effort(body)}
        if body.get("stream"):
            out.update(stream=True,stream_options={"include_usage":True})
        return out

    def piece(self,got):
        """(text, usage, went wrong) of one part of a streamed answer."""
        choices = got.get("choices")
        return (choices[0].get("delta") or {}).get("content") if choices else None,got.get("usage"),bool(got.get("error"))

    def whole(self,got):
        return str(got["choices"][0]["message"].get("content") or "")

    def read(self,raw):
        """An answer that came all at once."""
        return json.loads(raw)

    def problem(self,status,raw):
        """The number that says best what is wrong. Some call an empty account 'too many requests'."""
        text = raw[:4000].decode("utf-8","replace").lower()
        if status in (400,403,429) and re.search(r"insufficient_quota|insufficient balance|credit balance|billing|out of credit|prepayment|used all available credits",text):
            return 402
        if status in (400,403) and re.search(r"api[ _-]?key (?:not valid|is invalid|expired)|invalid api key|incorrect api key|api_key_invalid",text):
            return 401
        return status

    # ---- choosing models ---------------------------------------------------------

    def listed(self,got):
        rows = got.get("data") or got.get("models") or []
        return [str(x.get("id") or x.get("name") or "").removeprefix("models/") for x in rows if isinstance(x,dict)]

    def choose(self,names):
        """The best models this key can use. Names change over the years, so the list decides and ours is only a wish."""
        def first(wishes):
            for wish in wishes:
                if wish in names:
                    return wish
                close = sorted((n for n in names if re.fullmatch(re.escape(wish)+r"-\d{4,8}(?:-\d\d-\d\d)?",n)),reverse=True)
                if close:
                    return close[0]
            return None
        if names:
            quick = first(self.quick) or self.newest(names)
            self.quick_model = quick or self.quick_model
            self.careful_model = first(self.careful) or self.quick_model
            self.hears = self.ears(names)
        return self

    family = None                   # what a usable model is called when none of the wishes are there

    def newest(self,names):
        fit = sorted((n for n in names if self.family and re.fullmatch(self.family,n)),key=lambda n:[int(x) for x in re.findall(r"\d+",n)],reverse=True)
        return fit[0] if fit else None

    def ears(self,names):
        return self.hears

    def speak(self,text,voice):
        return {"model":self.says,"input":text,"voice":self.voices.get(voice) or next(iter(self.voices.values())),"response_format":"pcm"}

    def sounds(self,reply):
        """The pieces of what it says, as they come in: plain sound, 24000 samples a second."""
        while piece := reply.read1(9600):
            yield piece

    def spoken(self,model,language,prompt):
        """What goes along with a recording that has to become words."""
        return {"model":model,"response_format":"json","language":language,"prompt":prompt}

    # ---- looking things up ---------------------------------------------------------

    def search(self,question,brief,deep):
        """(address, body) of a question to the live web."""
        raise ValueError("this AI cannot look things up in the background")

    def found(self,got):
        """(text, [(title, address)])"""
        raise ValueError


class OpenRouter(Service):
    id,name,host = "openrouter","OpenRouter","openrouter.ai"
    chat,models = "/api/v1/chat/completions","/api/v1/models"
    speech,hears,looks = "/api/v1/audio/transcriptions","openai/gpt-4o-mini-transcribe",True
    keys,money = "https://openrouter.ai/keys","https://openrouter.ai/activity"
    quick,careful = ("anthropic/claude-haiku-5.5",),("anthropic/claude-sonnet-5.6",)
    searcher = "perplexity/sonar"       # searches and answers in about two seconds
    copies = 2
    mouth,says,price = "/api/v1/audio/speech","elevenlabs/eleven-v4-turbo",.00004
    voices = {"daniel":"daniel","river":"river","sarah":"sarah","george":"george","brian":"brian"}

    def speak(self,text,voice):
        return {**super().speak(text,voice),"provider":{"data_collection":"deny"}}

    def body(self,body):
        return body                     # It understands everything the app writes.

    def problem(self,status,raw):
        return status

    def search(self,question,brief,deep):
        return self.chat,{"model":self.searcher,"max_tokens":900 if deep else 600,"provider":{"data_collection":"deny"},
                          "web_search_options":{"search_context_size":"high" if deep else "low"},
                          "messages":[{"role":"system","content":brief},{"role":"user","content":question}]}

    def found(self,got):
        message = got["choices"][0]["message"]
        links = [a.get("url_citation",{}) for a in message.get("annotations") or [] if isinstance(a,dict)]
        return str(message.get("content") or ""),[(x.get("title"),x.get("url")) for x in links]


class Claude(Service):
    id,name,host = "anthropic","Claude","api.anthropic.com"
    chat,models,looks = "/v1/messages","/v1/models?limit=100",True
    plan = "https://claude.ai/settings/billing"     # where the bigger plans switch on their monthly money for keys
    keys,money = "https://platform.claude.com/settings/keys","https://platform.claude.com/usage"
    quick,careful = ("claude-haiku-5-5",),("claude-sonnet-5-6","claude-sonnet-5-5")
    family = r"claude-haiku-\d+(?:-\d+)*"
    copies = 2

    def headers(self,key,headers):
        headers["x-api-key"],headers["anthropic-version"] = key,VERSION

    def body(self,body):
        rules,turns = [],[]
        for m in body["messages"]:
            content = m["content"]
            if m["role"]=="system":
                rules += content if isinstance(content,list) else [{"type":"text","text":content}]
                continue
            if isinstance(content,list):
                content = [self.part(x) for x in content]
            turns.append({"role":m["role"],"content":content})
        out = {"model":body["model"],"max_tokens":body["max_tokens"],"messages":turns,"output_config":{"effort":"low"}}
        if rules:
            out["system"] = rules
        if body.get("stream"):
            out["stream"] = True
        return out

    @staticmethod
    def part(x):
        if x.get("type")!="image_url":
            return x
        kind,data = x["image_url"]["url"].removeprefix("data:").split(";base64,",1)
        return {"type":"image","source":{"type":"base64","media_type":kind,"data":data}}

    def piece(self,got):
        kind = got.get("type")
        if kind=="content_block_delta":
            return (got.get("delta") or {}).get("text"),None,False
        return None,got.get("usage") if kind=="message_delta" else None,kind=="error"

    def whole(self,got):
        return "".join(x.get("text","") for x in got["content"] if x.get("type")=="text")

    def search(self,question,brief,deep):
        return self.chat,{"model":self.quick_model,"max_tokens":3000,"system":brief,"output_config":{"effort":"low"},
                          "messages":[{"role":"user","content":question}],
                          "tools":[{"type":"web_search_20250305","name":"web_search","max_uses":4 if deep else 2}]}

    def found(self,got):
        links = {}
        for x in got["content"]:
            for cited in x.get("citations") or []:
                links[cited.get("url")] = cited.get("title")
        return self.whole(got),[(title,url) for url,title in links.items()]


class OpenAI(Service):
    id,name,host = "openai","OpenAI","api.openai.com"
    speech,hears,looks = "/v1/audio/transcriptions","gpt-4o-mini-transcribe",True
    keys,money = "https://platform.openai.com/api-keys","https://platform.openai.com/usage"
    quick,careful = ("gpt-6-luna","gpt-5.6-luna","gpt-5.4-mini"),("gpt-6.2-sol","gpt-6.1-sol","gpt-6-sol","gpt-6.1-terra","gpt-5.4")
    family = r"gpt-\d+(?:\.\d+)?-(?:luna|mini)"
    mouth,says = "/v1/audio/speech","gpt-4o-mini-tts"
    voices = {"daniel":"fable","river":"marin","sarah":"coral","george":"fable","brian":"cedar"}

    def body(self,body):
        out = super().body(body)
        out["max_completion_tokens"] = out.pop("max_tokens")
        return out

    def ears(self,names):
        fit = [n for n in names if "transcribe" in n and not re.search(r"realtime|diari",n)]
        return self.hears if self.hears in fit else next((n for n in sorted(fit,reverse=True) if "mini" in n),fit[0] if fit else "whisper-1")

    def search(self,question,brief,deep):
        return "/v1/responses",{"model":self.quick_model,"instructions":brief,"input":question,"store":False,"max_output_tokens":4000,
                                "reasoning":{"effort":"low"},"tools":[{"type":"web_search"}]}

    def found(self,got):
        text,links = "",{}
        for item in got.get("output") or []:
            for x in item.get("content") or [] if item.get("type")=="message" else []:
                text += x.get("text") or ""
                for mark in x.get("annotations") or []:
                    links[mark.get("url")] = mark.get("title")
        return text,[(title,url) for url,title in links.items()]


class ChatGPT(OpenAI):
    """The ChatGPT plan somebody already has, used the way OpenAI offers it to open-source apps. Its key is a plan.Plan."""
    id,name,chat = "chatgpt","your ChatGPT plan","/v1/responses"
    speech,hears,mouth = None,"",None
    keys,money = "https://chatgpt.com","https://chatgpt.com/settings/usage"
    help = {401:"ChatGPT signed you out. Open the menu, then Settings, Your AI, to sign in again.",
            402:"You've reached the limit of your ChatGPT plan for now. ChatGPT shows when it resets, under Settings, Usage. You can use another AI meanwhile.",
            403:"Your ChatGPT account doesn't allow its plan to be used in other apps. Pick another AI in the menu, under Settings, Your AI.",
            404:"That model isn't part of your ChatGPT plan. Open the menu, then Settings, Your AI, and sign in again."}

    def headers(self,key,headers):
        headers["Authorization"] = "Bearer "+key.token()

    def body(self,body):
        rules,turns = [],[]
        for m in plain(body["messages"]):
            content = m["content"]
            if m["role"]=="system":
                rules.append(content if isinstance(content,str) else "\n".join(x.get("text","") for x in content))
                continue
            kind = "output_text" if m["role"]=="assistant" else "input_text"
            parts = [{"type":"text","text":content}] if isinstance(content,str) else content
            turns.append({"role":m["role"],"content":[{"type":"input_image","image_url":x["image_url"]["url"]} if x["type"]=="image_url" else {"type":kind,"text":x["text"]} for x in parts]})
        return {"model":body["model"],"instructions":"\n\n".join(rules) or "Answer briefly.","input":turns,"reasoning":{"effort":"low"},"store":False,"stream":True}

    def piece(self,got):
        kind = got.get("type")
        if kind=="response.output_text.delta":
            return got.get("delta"),None,False
        if kind in ("response.failed","response.incomplete","error"):
            wrong = (got.get("response") or {}).get("error") or got.get("error") or got
            return None,None,self.help[402] if "usage_limit" in str(wrong.get("code")) else True
        return None,None,False

    def read(self,raw):
        """It only answers in a stream, so the pieces are put together here."""
        text,items,done = "",[],None
        for line in raw.decode("utf-8","replace").splitlines():
            if line.startswith("data:") and line[5:].strip()!="[DONE]":
                got = json.loads(line[5:])
                part,_,wrong = self.piece(got)
                if wrong:
                    raise RuntimeError(wrong if isinstance(wrong,str) else "The AI service had a problem. Try again.")
                text += part or ""
                if got.get("type")=="response.output_item.done":
                    items.append(got.get("item") or {})
                elif got.get("type")=="response.completed":
                    done = got.get("response") or {}
        if done is None:
            raise ValueError("cut off")
        return {"output":done.get("output") or items or [{"type":"message","content":[{"text":text}]}]}

    def whole(self,got):
        return self.found(got)[0]

    def problem(self,status,raw):
        text = raw[:4000].decode("utf-8","replace")
        for sign,number in (("usage_limit_exceeded",402),("not_eligible",403),("invalid_user",401),("not_authorized",401),("invalid_authorization",401)):
            if sign in text:
                return number
        return status

    def listed(self,got):
        rows = got.get("models") or got.get("data") or []
        return [str(x.get("slug") or x.get("id") or "") for x in rows if isinstance(x,dict) and x.get("visibility","list")=="list"]

    def choose(self,names):
        super().choose(names)
        if names and self.quick_model not in names:
            self.quick_model = self.careful_model = names[0]        # The plan decides what there is.
        self.hears = ""
        return self

    def search(self,question,brief,deep):
        return self.chat,{"model":self.quick_model,"instructions":brief,"input":[{"role":"user","content":question}],"store":False,"stream":True,
                          "reasoning":{"effort":"low"},"tools":[{"type":"web_search"}]}


class Gemini(Service):
    id,name,host = "google","Gemini","generativelanguage.googleapis.com"
    chat,models = "/v1beta/openai/chat/completions","/v1beta/openai/models"
    speech,looks = "chat",True          # it listens inside an ordinary request
    hears = "gemini-3.8-flash"
    keys,money = "https://aistudio.google.com/api-keys","https://aistudio.google.com/usage"
    quick,careful = ("gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash","gemini-3.5-flash"),("gemini-4-neon","gemini-4-hydrogen","gemini-3.8-flash")
    family = r"gemini-\d+(?:\.\d+)?-flash"
    mouth,says = "/v1beta/interactions","gemini-3.8-flash-lite-tts"
    voices = {"daniel":"Charon","river":"Schedar","sarah":"Achernar","george":"Iapetus","brian":"Algenib"}

    def speak(self,text,voice):
        return {"model":self.says,"input":[{"type":"user_input","content":[{"type":"text","text":text}]}],"stream":True,
                "response_format":{"type":"audio","mime_type":"audio/l16","sample_rate":24000},
                "generation_config":{"speech_config":[{"voice":self.voices.get(voice) or self.voices["daniel"]}]}}

    def sounds(self,reply):
        for line in reply:
            if not line.startswith(b"data:") or line[5:].strip()==b"[DONE]":
                continue
            got = json.loads(line[5:])
            if got.get("error"):
                raise RuntimeError("The voice had a problem.")
            part = got.get("delta") or {}
            if part.get("type")=="audio" and part.get("data"):
                yield base64.b64decode(part["data"])

    def ears(self,names):
        return self.quick_model

    def search(self,question,brief,deep):
        return f"/v1beta/models/{self.quick_model}:generateContent",{
            "systemInstruction":{"parts":[{"text":brief}]},"contents":[{"role":"user","parts":[{"text":question}]}],"tools":[{"google_search":{}}]}

    def headers(self,key,headers):
        headers["Authorization"],headers["x-goog-api-key"] = "Bearer "+key,key

    def found(self,got):
        one = got["candidates"][0]
        chunks = (one.get("groundingMetadata") or {}).get("groundingChunks") or []
        return "".join(x.get("text","") for x in one["content"]["parts"]),[(x["web"].get("title"),x["web"].get("uri")) for x in chunks if x.get("web")]


class DeepSeek(Service):
    id,name,host = "deepseek","DeepSeek","api.deepseek.com"
    chat,models = "/chat/completions","/models"
    keys,money = "https://platform.deepseek.com/api_keys","https://platform.deepseek.com/usage"
    quick = careful = ("deepseek-flash","deepseek-chat")
    family = r"deepseek-.*flash.*"

    def effort(self,body):
        return {"thinking":{"type":"disabled"}}


class Grok(Service):
    id,name,host = "xai","Grok","api.x.ai"
    keys,money = "https://console.x.ai","https://console.x.ai"
    quick = careful = ("grok-4.7","grok-4.6","grok-4.5")
    speech,hears,looks = "/v1/stt","grok-voice-transcribe-2.0",True
    mouth,says,price = "/v1/tts","grok-tts",.000015
    voices = {"daniel":"leo","river":"sal","sarah":"ara","george":"rex","brian":"atlas"}

    def speak(self,text,voice):
        return {"text":text,"voice_id":self.voices.get(voice) or self.voices["daniel"],"language":"auto","output_format":{"codec":"pcm","sample_rate":24000}}

    def spoken(self,model,language,prompt):
        return {"model":model,"language":language}

    def search(self,question,brief,deep):
        return "/v1/responses",{"model":self.quick_model,"input":[{"role":"system","content":brief},{"role":"user","content":question}],"store":False,
                                "tools":[{"type":"web_search"}],"include":["no_inline_citations"]}

    def found(self,got):
        text,links = OpenAI.found(self,got)     # Its titles are only numbers, so the name of the site says more.
        return text,[(urllib.parse.urlsplit(url or "").hostname if not title or str(title).isdigit() else title,url) for title,url in links]
    family = r"grok-\d+(?:\.\d+)?"

    def effort(self,body):
        return {}


class Own(Service):
    """A server the user runs or rents. Its address is theirs to give, never a web page's."""
    id,name = "own","Your own server"
    needs_key = False

    def __init__(self,quick=None,careful=None,address=""):
        super().__init__(quick,careful)
        self.address = address
        if address:
            self.at(address)

    def at(self,address):
        text = address.strip()
        if "://" not in text:
            text = ("http://" if re.match(r"(?:localhost|127\.|192\.168\.|10\.|\[::1\])",text) else "https://")+text
        try:
            parts = urllib.parse.urlsplit(text)
            host,port = parts.hostname,parts.port
        except ValueError:
            host = None
        if not host or parts.scheme not in ("http","https") or parts.username or parts.query or not host.isascii():
            raise Refused("That doesn't look like a server address. It should be like https://my-server.com/v1")
        self.secure = parts.scheme=="https"
        if not self.secure and not self.near(host):
            raise Refused("That address isn't encrypted, so others could read what you send. Use one that starts with https://")
        base = re.sub(r"/(?:chat/completions|models)/?$","",parts.path).rstrip("/") or "/v1"
        self.host,self.port,self.chat,self.models = host,port,base+"/chat/completions",base+"/models"
        self.address = f"{parts.scheme}://{'['+host+']' if ':' in host else host}{f':{port}' if port else ''}{base}"
        self.exposed = not self.secure and host not in ("localhost","127.0.0.1","::1")
        return self

    @staticmethod
    def near(host):
        try:
            return ipaddress.ip_address(host).is_private
        except ValueError:
            return host=="localhost" or host.endswith((".local",".lan",".home.arpa")) or "." not in host

    def effort(self,body):
        return {}

    def choose(self,names):
        if not self.quick_model:
            fit = [n for n in names if n and not re.search(r"embed|rerank|whisper|tts",n,re.I)]
            if not fit:
                raise Refused("That server answered, but it didn't say which AI it runs. Type the model's name too.")
            self.quick_model = fit[0]
        self.careful_model = self.careful_model or self.quick_model
        return self


MAKERS = OpenRouter,Claude,OpenAI,Gemini,DeepSeek,Grok        # the ones that give people a key
ALL = {x.id:x for x in (OpenRouter,ChatGPT,Claude,OpenAI,Gemini,DeepSeek,Grok,Own)}


def make(name,quick=None,careful=None,address="",hears=""):
    kind = ALL.get(name,OpenRouter)
    made = kind(quick,careful,address) if kind is Own else kind(quick,careful)
    if hears:
        made.hears = hears
    return made


def whose(key):
    """The services a key could belong to, going by how it starts. More than one means the user has to say, because a key is never tried on a stranger."""
    for start,names in (("sk-or-",("openrouter",)),("sk-ant-",("anthropic",)),(r"sk-(?:proj|svcacct|admin)-",("openai",)),
                        (r"sk-[0-9a-f]{32}$",("deepseek","openai")),("sk-",("openai","deepseek")),(r"AIza|AQ\.",("google",)),("xai-",("xai",))):
        if re.match(start,key):
            return names
    return ()


# ---- one small question, for setting up ---------------------------------------------

def ask(service,method,path,key=None,body=None,timeout=20):
    """(status, reply). Raises Refused when nobody answers."""
    try:
        conn = service.connection(timeout)
    except (OSError,ValueError):
        raise Refused(f"Can't reach {service.name}. Check the address.") from None
    try:
        headers = {"Accept":"application/json"}
        if key:
            service.headers(key,headers)
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method,path,None if body is None else json.dumps(body),headers)
        reply = conn.getresponse()
        raw = reply.read(3_000_000)
    except (OSError,http.client.HTTPException,ValueError):
        raise Refused("Can't reach your server. Check that it's running and the address is right." if service.id=="own" else
                      f"Can't reach {service.name}. Check your internet and try again.") from None
    finally:
        conn.close()
    try:
        found = service.read(raw) if reply.status==200 and body is not None else json.loads(raw)
    except ValueError:
        found = {}
    except RuntimeError as exc:
        raise Refused(str(exc)) from None
    return (reply.status if reply.status==200 else service.problem(reply.status,raw)),found if isinstance(found,dict) else {}


def sound(key):
    if not key or not key.isascii() or not key.isprintable() or " " in key or len(key)<12:
        raise Refused("That doesn't look like a key. Copy it again.")


def say(service,status):
    if status in service.help:
        return service.help[status]
    if status in (401,403):
        return "That key didn't work. Copy it again, or make a new one."
    if status==402:
        return f"The key works, but there's no credit in that {service.name} account yet. Add some there, then try again."
    if status==429:
        return f"{service.name} says that's too many requests right now. Try again in a minute."
    return f"{service.name} had a problem ({status}). Try again in a minute."


def check(service,key):
    """Make sure a key works before anything depends on it. Picks the models and asks the quick one a tiny question about a picture."""
    if isinstance(key,str) or key is None and service.needs_key:
        sound(key)
    status,got = ask(service,"GET",service.models,key)
    if status in (401,403):
        raise Refused(say(service,status))
    if status!=200 and (service.id!="own" or not service.quick_model):
        raise Refused("That server didn't list what it runs. Type the model's name too." if service.id=="own" else say(service,status))
    service.choose(service.listed(got) if status==200 else [])
    body = service.body({"model":service.quick_model,"max_tokens":400,"messages":[{"role":"user","content":[
        {"type":"text","text":"Answer with one word: OK"},{"type":"image_url","image_url":{"url":PIXEL}}]}]})
    status,got = ask(service,"POST",service.chat,key,body,60)
    if status in (400,404,415,422) and service.id=="own":
        raise Refused("That AI can't look at pictures, and Zenglide needs one that can see the screen.")
    if status!=200:
        raise Refused(say(service,status))
    try:
        service.whole(got)
    except (KeyError,IndexError,TypeError,AttributeError):
        raise Refused(f"{service.name} answered in a way Zenglide doesn't understand.") from None
    return service
