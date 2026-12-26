"""Everyday knowledge that needs no AI: which names are websites, where they live, and what a plain request for one means."""
import re
import urllib.parse
import knowhow
import system

# name: (address, other names people say, how its tabs are titled when that is not the name)
SITES = {
    "Gmail":("https://mail.google.com/",("google mail","g mail","gmail inbox"),()),
    "Google":("https://www.google.com/",(),()),
    "Google Drive":("https://drive.google.com/",("gdrive",),("my drive",)),
    "Google Docs":("https://docs.google.com/document/",("google doc","gdocs"),()),
    "Google Sheets":("https://docs.google.com/spreadsheets/",("google sheet","gsheets"),()),
    "Google Slides":("https://docs.google.com/presentation/",("google slide",),()),
    "Google Calendar":("https://calendar.google.com/",("gcal",),()),
    "Google Maps":("https://www.google.com/maps",("maps","gmaps"),()),
    "Google Photos":("https://photos.google.com/",(),()),
    "Google Translate":("https://translate.google.com/",("translate",),()),
    "Google Meet":("https://meet.google.com/",(),("meet",)),
    "Google Classroom":("https://classroom.google.com/",("classroom",),("classwork",)),
    "Google Keep":("https://keep.google.com/",(),()),
    "Google Forms":("https://docs.google.com/forms/",(),()),
    "Google News":("https://news.google.com/",(),()),
    "Google Scholar":("https://scholar.google.com/",(),()),
    "Gemini":("https://gemini.google.com/app",("google gemini",),()),
    "NotebookLM":("https://notebooklm.google.com/",("notebook lm",),()),
    "YouTube":("https://www.youtube.com/",("you tube","yt"),()),
    "YouTube Music":("https://music.youtube.com/",("yt music",),()),
    "YouTube Studio":("https://studio.youtube.com/",(),()),
    "ChatGPT":("https://chatgpt.com/",("chat gpt",),()),
    "Claude":("https://claude.ai/",("claude ai",),()),
    "Grok":("https://grok.com/",(),()),
    "DeepSeek":("https://chat.deepseek.com/",("deep seek",),()),
    "Copilot":("https://copilot.microsoft.com/",("microsoft copilot",),()),
    "Perplexity":("https://www.perplexity.ai/",(),()),
    "OpenRouter":("https://openrouter.ai/",("open router",),()),
    "Hugging Face":("https://huggingface.co/",("huggingface",),()),
    "WhatsApp":("https://web.whatsapp.com/",("whatsapp web","whats app"),()),
    "Instagram":("https://www.instagram.com/",("insta","ig"),()),
    "Facebook":("https://www.facebook.com/",("fb",),()),
    "Messenger":("https://www.messenger.com/",("facebook messenger",),()),
    "X":("https://x.com/",("twitter","x.com"),()),
    "Threads":("https://www.threads.com/",(),()),
    "TikTok":("https://www.tiktok.com/",("tik tok",),()),
    "Snapchat":("https://www.snapchat.com/web",("snap",),()),
    "Reddit":("https://www.reddit.com/",(),()),
    "LinkedIn":("https://www.linkedin.com/",("linked in",),()),
    "Pinterest":("https://www.pinterest.com/",(),()),
    "Discord":("https://discord.com/app",(),()),
    "Telegram":("https://web.telegram.org/",("telegram web",),()),
    "Slack":("https://app.slack.com/client",(),()),
    "Twitch":("https://www.twitch.tv/",(),()),
    "Netflix":("https://www.netflix.com/",(),()),
    "Disney+":("https://www.disneyplus.com/",("disney plus",),()),
    "Prime Video":("https://www.primevideo.com/",("amazon prime video","amazon prime"),()),
    "Hulu":("https://www.hulu.com/",(),()),
    "Crunchyroll":("https://www.crunchyroll.com/",(),()),
    "Spotify":("https://open.spotify.com/",("spotify web",),()),
    "SoundCloud":("https://soundcloud.com/",("sound cloud",),()),
    "Amazon":("https://www.amazon.com/",(),()),
    "eBay":("https://www.ebay.com/",("e bay",),()),
    "Etsy":("https://www.etsy.com/",(),()),
    "AliExpress":("https://www.aliexpress.com/",("ali express",),()),
    "Shopify":("https://admin.shopify.com/",(),()),
    "PayPal":("https://www.paypal.com/",("pay pal",),()),
    "Airbnb":("https://www.airbnb.com/",(),()),
    "Booking.com":("https://www.booking.com/",("booking",),()),
    "Talabat":("https://www.talabat.com/",("talabat uae","tallabat","talabaat"),()),
    "Deliveroo":("https://deliveroo.com/",("delivery roo","deliver roo"),()),
    "Noon":("https://www.noon.com/",("noon food","noon minutes"),()),
    "Careem":("https://www.careem.com/",("kareem","careem food"),()),
    "DoorDash":("https://www.doordash.com/",("door dash",),()),
    "Instacart":("https://www.instacart.com/",(),()),
    "Zomato":("https://www.zomato.com/",(),()),
    "Swiggy":("https://www.swiggy.com/",(),()),
    "Uber Eats":("https://www.ubereats.com/",(),()),
    "Outlook":("https://outlook.live.com/mail/",("hotmail","outlook mail","outlook web"),()),
    "Yahoo Mail":("https://mail.yahoo.com/",(),()),
    "Proton Mail":("https://mail.proton.me/",("protonmail",),()),
    "iCloud":("https://www.icloud.com/",(),()),
    "Notion":("https://www.notion.so/",(),()),
    "Canva":("https://www.canva.com/",(),()),
    "Figma":("https://www.figma.com/",(),()),
    "Trello":("https://trello.com/",(),()),
    "Dropbox":("https://www.dropbox.com/home",(),()),
    "Zoom":("https://app.zoom.us/wc",(),()),
    "Microsoft Teams":("https://teams.microsoft.com/",("teams",),()),
    "OneDrive":("https://onedrive.live.com/",(),()),
    "Office":("https://www.office.com/",("microsoft 365","office 365"),()),
    "GitHub":("https://github.com/",("git hub",),()),
    "Stack Overflow":("https://stackoverflow.com/",(),()),
    "Wikipedia":("https://www.wikipedia.org/",("wiki",),()),
    "IMDb":("https://www.imdb.com/",(),()),
    "BBC News":("https://www.bbc.com/news",("bbc",),("bbc news","bbc")),
    "CNN":("https://www.cnn.com/",(),()),
    "ESPN":("https://www.espn.com/",(),()),
    "Duolingo":("https://www.duolingo.com/",(),()),
    "Quizlet":("https://quizlet.com/",(),()),
    "Khan Academy":("https://www.khanacademy.org/",(),()),
    "Coursera":("https://www.coursera.org/",(),()),
    "Grammarly":("https://app.grammarly.com/",(),()),
    "DeepL":("https://www.deepl.com/translator",("deep l",),()),
    "Medium":("https://medium.com/",(),()),
    "Substack":("https://substack.com/",(),()),
    "Kahoot":("https://kahoot.com/",(),()),
    "Roblox":("https://www.roblox.com/",(),()),
    "Chess.com":("https://www.chess.com/",("chess",),()),
    "Speedtest":("https://www.speedtest.net/",("speed test",),()),
    "Higgsfield":("https://higgsfield.ai/",(),()),
}
NAMES = {}
for _name,(_,_others,_) in SITES.items():
    for _x in (_name,*_others):
        NAMES[" ".join(re.sub(r"[^\w+. ]+"," ",_x.lower()).split())] = _name
# Where a search inside a site goes, so nobody has to find the box first.
FIND = {
    "YouTube":"https://www.youtube.com/results?search_query=","Google":"https://www.google.com/search?q=","Google Maps":"https://www.google.com/maps/search/",
    "Gmail":"https://mail.google.com/mail/u/0/#search/","Amazon":"https://www.amazon.com/s?k=","eBay":"https://www.ebay.com/sch/i.html?_nkw=",
    "Etsy":"https://www.etsy.com/search?q=","Reddit":"https://www.reddit.com/search/?q=","Wikipedia":"https://en.wikipedia.org/w/index.php?search=",
    "GitHub":"https://github.com/search?q=","Spotify":"https://open.spotify.com/search/","Pinterest":"https://www.pinterest.com/search/pins/?q=",
    "X":"https://x.com/search?q=","TikTok":"https://www.tiktok.com/search?q=","Netflix":"https://www.netflix.com/search?q=","Google Drive":"https://drive.google.com/drive/search?q=",
    "YouTube Music":"https://music.youtube.com/search?q=","Stack Overflow":"https://stackoverflow.com/search?q=","IMDb":"https://www.imdb.com/find/?q=",
    "Google Scholar":"https://scholar.google.com/scholar?q=","LinkedIn":"https://www.linkedin.com/search/results/all/?keywords=","AliExpress":"https://www.aliexpress.com/wholesale?SearchText="}
BROWSERS = {"google chrome":"chrome.exe","chrome":"chrome.exe","microsoft edge":"msedge.exe","edge":"msedge.exe","firefox":"firefox.exe","brave":"brave.exe","opera":"opera.exe","vivaldi":"vivaldi.exe","safari":"safari.exe"}
KNOWN = {*BROWSERS.values(),"arc.exe","zen.exe","librewolf.exe","chromium.exe","opera_gx.exe"}
# What people name by its use instead of its brand.
USES = {"mail":("Gmail","Outlook","Yahoo Mail","Proton Mail","Mail","Outlook (new)","Outlook (classic)","Thunderbird"),
        "music":("Spotify","YouTube Music","Apple Music","SoundCloud","iTunes","Media Player"),
        "calendar":("Google Calendar","Calendar"),"chat":("WhatsApp","Discord","Telegram","Messenger","Slack","Microsoft Teams")}
USE = {"mail":r"(?:my |the )?(?:e-?mails?|mail|inbox|mailbox)","music":r"(?:my |the |some )?music(?: app)?","calendar":r"(?:my |the )?calendar"}
IN = re.compile(rf"^(?P<name>.+?)\s+(?:in|on|with|using)\s+(?:my |the |a )?(?:(?P<web>(?:web ?)?browser|web|internet)|(?P<browser>{'|'.join(sorted(BROWSERS,key=len,reverse=True))}))(?:\s+browser)?$",re.I)
TAB = re.compile(r"\s+(?:in|as)\s+(?:a |another )?new (?P<what>tab|window)$",re.I)
WEBBY = re.compile(r"\s+(?:web ?site|site|web ?page|web|on the web|online|\.com)$|(?<=\w)\.com$",re.I)
DOMAIN = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|org|net|io|ai|co|uk|de|fr|es|it|nl|pl|in|ae|pk|app|dev|gov|edu|tv|me|info|news|shop|store|us|ca|au|jp|cn|eu)(?:/[^\s]*)?$",re.I)


def plain(text):
    return " ".join(re.sub(r"[^\w+. ]+"," ",text.lower()).split()).strip(". ")


class Place:
    """What 'open X' means: the site if X is one, and how the user wants it."""
    def __init__(self,name,url="",browser="",new=False,web=False,site="",app=False):
        self.name,self.url,self.browser,self.new,self.web,self.site,self.app = name,url,browser,new,web,site,app


def place(said):
    """Read a name the way a person means it: 'gmail', 'gmail in chrome', 'the reddit website', 'bbc.co.uk'."""
    name,browser,new,web = " ".join(said.split()).strip(" .!?"),"",False,False
    for _ in range(3):
        m = TAB.search(name)
        if m:
            name,new = name[:m.start()],True
            continue
        m = IN.match(name)
        if m:
            name,web = m["name"],True
            browser = BROWSERS[m["browser"].lower()] if m["browser"] else browser
            continue
        m = WEBBY.search(name)
        if m and plain(name[:m.start()]) in NAMES or m and not DOMAIN.fullmatch(name):
            name,web = name[:m.start()],True
            continue
        break
    name = re.sub(r"^(?:the|my|a)\s+","",name,flags=re.I)
    bare = re.sub(r"\s+(?:app|application|program)$","",name,flags=re.I)
    site = NAMES.get(plain(name)) or NAMES.get(plain(bare))
    if site:
        return Place(site,knowhow.nearby(SITES[site][0]),browser,new,web,site,app=bare!=name and not web)
    if DOMAIN.fullmatch(name):
        return Place(name,name if "://" in name else "https://"+name,browser,new,True)
    return Place(name,"",browser,new,web)


HOMES = {"gmail.com":"Gmail",**{f"amazon.{end}":"Amazon" for end in knowhow.AMAZON.values()},"twitter.com":"X","instagram.com":"Instagram","outlook.com":"Outlook","hotmail.com":"Outlook","maps.google.com":"Google Maps",
         "chat.openai.com":"ChatGPT","notion.com":"Notion","threads.net":"Threads","claude.com":"Claude"}


def host(url):
    try:
        return re.sub(r"^www\.","",(urllib.parse.urlsplit(url).hostname or "").lower())
    except ValueError:
        return ""


def of(url):
    """The site whose front page this address is, or None."""
    try:
        got = urllib.parse.urlsplit(url if "://" in url else "https://"+url)
        host,path = re.sub(r"^www\.","",(got.hostname or "").lower()),got.path.strip("/").lower()
    except ValueError:
        return None
    if got.query or got.fragment and got.fragment!="inbox":
        return None
    if not path and host in HOMES:
        return HOMES[host]
    for name,(home,_,_) in SITES.items():
        there = urllib.parse.urlsplit(home)
        if host==re.sub(r"^www\.","",there.hostname) and path in ("",there.path.strip("/").lower(),"mail/u/0"):
            if path or not there.path.strip("/") or name in ("Outlook","Gemini"):
                return name
    return None


def titled(site,title):
    """Whether a browser tab with this title is that site, not only an article about it."""
    _,_,more = SITES[site]
    # 'Inbox (3) - me@mail.com - Gmail', '(2) YouTube', 'Home / X', 'WhatsApp'. The name is a piece of its own, at an end.
    title = re.sub(r"^\(\d+\+?\)\s*","",title.strip())
    pieces = [plain(re.sub(r"\s*\(\d+\+?\)$","",x)) for x in re.split(r"\s+[-–—|·•/]\s+|:\s+",title) if x.strip()]
    if not pieces:
        return False
    names = {plain(site),*map(plain,more)}
    return pieces[-1] in names or pieces[0] in names and len(pieces)<=2


VERB = r"(?:open|play|click|send|tell|write|make|save|copy|show|give|read|add|buy|order|email|message|post|download|put|find|close|summari[sz]e|compare|pick|choose|go)"
MORE = re.compile(rf"(?:\s+|[,.;]\s*)(?:and|then|and then|after that)\s+(?:then\s+)?{VERB}\b|[.;?!]\s+\w",re.I)
LEAD = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|please|zenglide|can you|could you|would you|will you|now|just|i want you to|go and|quickly)\W+)*",re.I)
TAIL = re.compile(r"(?:\W+(?:please|now|for me|thanks|thank you|right now))*\W*$",re.I)
SEARCHES = (
    re.compile(r"^(?:search|look)(?: up)?(?: for)?\s+(?P<what>.+?)\s+(?:on|in)\s+(?P<where>[\w. +]+)$",re.I),
    re.compile(r"^search\s+(?P<where>[\w. +]+?)\s+for\s+(?P<what>.+)$",re.I),
    re.compile(r"^(?P<where>google|youtube)\s+(?P<what>.+)$",re.I))
ROUTE = re.compile(r"^(?:(?:get |give |show )?(?:me )?(?:the )?directions|navigate|take me|how do i get) to\s+(?P<what>.+)$",re.I)
VAGUE = re.compile(r"\b(?:this|that|it|these|those|him|her|them|here|same|one)\b",re.I)


BARE = re.compile(r"^(?:search|look)(?: up)?(?: for)?\s+(?P<what>.+)$",re.I)
OWN = re.compile(r"\b(?:my|our|file\w*|folder\w*|download\w*|desktop|documents?|e-?mails?|inbox|tabs?|page|screen)\b",re.I)


# "Can you look for..." is only the start of it.
HALF = re.compile(r"^(?:search|look|google|find)(?: up| on| in| for| the| a| an| some| me| my| about)*$|\b(?:for|the|a|an|some|about|and|or|to|of|with|called|named)$",re.I)


def google(what):
    """A Google search in the language Windows is in. Otherwise a new browser gets the language of the country."""
    code = system.language()
    return FIND["Google"]+urllib.parse.quote_plus(what)+("&hl="+code.split("_")[0] if code else "")


def address(site,what):
    if site=="Google":
        return google(what)
    return knowhow.nearby(FIND[site])+(urllib.parse.quote if FIND[site].endswith("/") else urllib.parse.quote_plus)(what)


def search(text,at=""):
    """(site, what, address) when the whole sentence is one search on a site. Anything with more to it is for the AI.

    at is the site just asked for, so 'open YouTube and search for cats' is one step."""
    said = TAIL.sub("",LEAD.sub("",text.strip().replace("’","'")))
    if not said or MORE.search(said) or plain(said) in NAMES or HALF.search(said):
        return None
    found = ROUTE.match(said)
    if found and not VAGUE.search(found["what"]):
        return "Google Maps",found["what"],"https://www.google.com/maps/dir/?api=1&destination="+urllib.parse.quote_plus(found["what"])
    for rule in SEARCHES:
        found = rule.match(said)
        where = found and NAMES.get(plain(re.sub(r"^(?:the )?(?:web|internet|google chrome|chrome|browser)$","google",found["where"].strip(),flags=re.I)))
        if where and where in FIND and not VAGUE.search(found["what"]) and len(found["what"])<200:
            what = found["what"].strip(" \"'“”")
            return where,what,address(where,what)
    found = at in FIND and BARE.match(said)
    if found and not VAGUE.search(found["what"]) and not OWN.search(found["what"]) and len(found["what"])<200:
        return at,found["what"].strip(" \"'“”"),address(at,found["what"].strip(" \"'“”"))
    return None


def use(name):
    """The kind of thing 'my email' or 'some music' asks for, or None."""
    said = plain(name)
    return next((kind for kind,rule in USE.items() if re.fullmatch(rule,said)),None)


# 'No, in Chrome', 'I meant the app': the last thing opened was opened the wrong way.
RIGHT = re.compile(rf"^\W*(?:no|nope|nah|not (?:that(?: one)?|there|the app|the (?:web ?)?site)|wrong(?: one)?|i (?:meant|said|want(?:ed)?))\b[ ,.]*"
                   rf"(?:(?:i (?:meant|said|want(?:ed)?)|open it|do it|not (?:the app|that|there))\W+)*(?:(?:in|on|with|as|using)\s+)?(?:(?:the|my|a)\s+)*(?:new\s+)?"
                   rf"(?:(?P<browser>{'|'.join(sorted(BROWSERS,key=len,reverse=True))})(?: tab)?|(?P<web>(?:web ?)?browser|web ?site|web|tab)|(?P<app>(?:desktop |real |actual )?app))\W*$",re.I)

RESEARCH = re.compile(r"\b(?:research\w*|deep dive|look (?:it |this |that |them |\w+ )?(?:up|into|online)|search (?:it |this |that |\w+ )?(?:up|online|the web|the internet)|google (?:it|this|that|for|what|how|why|who|when|where|whether)|check online|(?:on|from) the (?:web|internet)|browse|investigat\w*|find out (?:about|more|everything)|recherch\w*|investiga\w*|ricerc\w*)\b",re.I)
TOPIC = re.compile(r"^(?:(?:research|look (?:it )?up|look online|search (?:it )?up|google(?: it)?|find out)(?:,| and)? (?:tell|show|explain to|let) me(?: know)?(?: about)?|look up|search up|search (?:the web|online|the internet) for|google(?=\s+(?:what|how|why|who|when|where|which|whether|is|are|does|can)\b)|do (?:me )?(?:a bit of |some |a |the |deep |quick |more )*research|research|look into|find out (?:more )?about|(?:do )?a deep dive|investigate)\s+(?:(?:on|about|into|for me|whether|if|the topic of)\s+)*(?P<what>.{4,})$",re.I|re.S)


def topic(text):
    """What to look up when a request starts with asking for research. The rest of the sentence is for later."""
    found = TOPIC.match(TAIL.sub("",LEAD.sub("",text.strip().replace("’","'"))))
    if not found:
        return None
    what = MORE.split(found["what"]+" ",maxsplit=1)[0].strip(" ,.")
    return what[:200] if len(what)>3 and not VAGUE.search(what) and not OWN.search(what) else None


ASKING = re.compile(r"^\W*(?:(?:hey|ok|okay|so|and|zenglide|please|can you|could you)\W+)*(?:what|who|why|how|when|where|which|whose|is|are|was|were|does|do(?!\s+(?:my|the|it|this|that)\b)|did|should|explain|tell me|summari[sz]e|compare|research|look into|look up|find out|"
                    r"do my homework|solve|give me|help me (?:understand|decide|choose|with)|recommend|suggest|check my|read)\b|\?\s*$",re.I)
