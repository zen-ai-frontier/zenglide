"""What a good helper knows about the jobs people ask for most: schoolwork, ordering, messages, explaining and checking.

Each piece is only told to the AI when the request is about it, so all other requests stay as short, fast and cheap as before.
Also here: whose browser profile is meant, reading Google's own documents whole, and saying no to extras nobody asked for."""
from difflib import SequenceMatcher
from pathlib import Path
import json
import os
import re
import sys
import urllib.parse

# subject: (words that mean it, what to know)
KNOW = {
"school":(re.compile(r"\b(?:homework|home work|assign?e?ments?|assignements?|classroom|classwork|coursework|essays?|worksheets?|quiz\w*|exams?|revis(?:e|ion)|stud(?:y|ying)|teachers?|lessons?|lectures?|syllabus|rubric|"
    r"(?:english|math\w*|history|biology|chemistry|physics|science|geography|arabic|art|computer science|cs) (?:class|work|project|paper|test)|my (?:class|classes|school|college|uni\w*)|hausaufgaben?|devoirs?|tareas?|deberes|compiti|ödev\w*|domashka)\b|واجب|مدرس|درس|作业|宿題|숙제|домашн\w*",re.I),
"""Schoolwork, done well:
- A school account: {"do":"open","app":"Google Classroom","account":"the address or school they named"}.
- If the window shows the class or the assignment already, carry on from there. Don't open Classroom again.
- In Classroom, click the class by its name (it may be further down, use its id), then Classwork. The newest assignment is the one posted last. Announcements and materials are not assignments.
- Open its full page (View instructions) and use page. Take note of what is asked, the length, the rubric and the date it is due. Then open EVERY attachment, one at a time, and use page on each. Something scanned or drawn needs a picture. Never draft from the title alone.
- Draft: answer each part asked, in its order, in the form and length asked, at the level of that class, in plain words a student would use. Use the given material and be right about facts. Never make up a source or quote. Where it needs their own experience or opinion, leave a short gap in [brackets] saying what goes there.
- Write where the assignment wants it: its own answer box or the document it gives them. Only with neither, a new one (url docs.new). Go back to the assignment first, and don't write until you see it. Then compare the draft with every instruction once and fix what is missing.
- Never press Turn in, Hand in or Mark as done unless they said to hand it in.
- End with one say: what is drafted and where, what they still need to fill in, and when it is due.
- If they want to understand or practise instead, explain step by step, or quiz them from their own material: one question with say, wait for the answer, then the next. Don't write it for them.
- "What's due?": in Classroom, go to the same address with /a/not-turned-in/all after the /u/ number (or click To-do), use page once, and say what is due in order of date. If it doesn't list any work, don't go back to it: open each class once, page, and note what has a due date still to come. Then say what you found and which classes you couldn't see. Offer nothing more, but set reminders if they ask, one for each, a day before unless they say otherwise."""),
"order":(re.compile(r"\b(?:order(?:ing)?|deliver\w*|talabat|deliveroo|careem|noon|instashop|doordash|uber ?eats|just ?eat|instacart|grubhub|swiggy|zomato|amazon|basket|cart|checkout|hungry|groceries|takeaway|take-?out|buy|purchase|shop for|bestell\w*|command(?:e|er) (?:une?|des|du)|pedir|pide|ordina\w*)\b|اطلب|طلب|توصيل|下单|注文",re.I),
"""Ordering, done well:
- Use the app or shop they named, else the one they usually use. Search for the shop, then the item inside it.
- Shops want the delivery address first. Set it once: type it without enter, wait, click the suggestion that fits, then the button that confirms it. Use the place they named or the one already set there, and ask when there is neither. Never make one up.
- Take exactly what they said: item, size, number, and what to leave out. What they did not mention stays as it is set. If it is sold out or the shop is closed, say so with the nearest choice, and add nothing instead.
- Never add extras: warranties, insurance, trials, memberships, tips, donations, "goes well with". Choose No thanks and go on.
- Write several steps at once where the next button is known, like the options and then Add to basket.
- Some shops sell only in their phone app. When a notice like “Switch to the app” comes back after closing it once, stop there: say in one sentence that this shop only takes orders in its app, and offer to look at a shop that sells on its website.
- If they want to see it first, stop on the page with the whole order and say: what is in it, the total with delivery, where it goes and when. Then wait for their word.
- Before the last button, check item, number, address and total against what they said. If the total or address is not what they would expect, tell them instead of going on."""),
"message":(re.compile(r"\b(?:messages?|text (?!of|on|in|from|box|file|size)\w+|whats ?app|telegram|imessage|dm|e-?mail (?!address)\w+|repl(?:y|ies)|respond|draft (?:a|an|my|me|the|some)?|write (?:to|back)|tell (?!me\b|us\b|you\b)\w+|let \w+ know|nachricht|schreib\w*|mensaje|réponds|répond\w*|rispondi)\b|رسالة|رد على|واتساب|消息|返信",re.I),
"""Messages, done well:
- Use the app they named, else the one where they already talk to that person. Find the person with the search box, open the chat, and check the name at the top before typing. If two people fit, ask which one.
- Read the last few messages first. Write as the user, to that person: "I'm running late", never "they are running late". Same language, same tone, about as long as they write there.
- Say everything they told you and nothing they did not: no new promises, times or reasons.
- "Draft" or "write a reply" means it stays in the box, unsent. "Tell", "message" or "send" with what to say means it is sent, once. Then see that it is there."""),
"explain":(re.compile(r"\b(?:explain|what am i (?:looking at|seeing)|what(?:'s| is| does) (?:this|that|it)(?: mean| say| do| about)?|what(?:'s| is) going on|(?:don'?t|do not|can'?t) (?:get|understand)|help me understand|make sense of|break (?:this|it) down|summari[sz]e|sum up|erklär\w*|expli(?:que|ca)\w*|spiega\w*)\b|اشرح|解释|説明",re.I),
"""Explaining, done well:
- See all of it first: page for the text, and a picture when it is a chart, diagram, photo, video, error or design.
- Here say may be up to 130 words. Start with what it is and its point, in one plain sentence. Then how it works or what it says, in a few short sentences in a sensible order, with the numbers that matter. Explain any word they may not know the moment you use it. One everyday comparison if the idea is hard. End with what it means for them, or what to do.
- For an error: what happened, whether it is serious, and the one thing to try first.
- When it helps, point at the part you are talking about."""),
"compare":(re.compile(r"\b(?:compare|cheap(?:er|est)|best (?:price|deal|value)|lowest price|which\b.{0,40}?\b(?:is (?:better|best)|(?:should|do|would) (?:i|you|we) (?:get|buy|pick|choose|take|recommend))|(?:is it|are they|is this|is that) worth (?:it|buying|the)|what should i (?:buy|get)|vergleich\w*|compara\w*|confronta\w*)\b|قارن|أرخص",re.I),
"""Comparing, done well:
- When the choices are on the screen or named by them, choose from those and look nothing up unless a fact is missing.
- The same thing in every shop: same model, size, new or used. Count delivery, and leave out prices that need a membership.
- Look in the shops of their country and in their currency. Use research first, then open the two or three best pages to see the price of today.
- Always pick one, by what they said matters to them (when it arrives, the price). Say the winner and its full price first, then the runner-up and why someone would take that one. Buy nothing."""),
"form":(re.compile(r"\b(?:fill (?:in|out|this|it|the|that)|application form|sign[- ]?up form|registration form|this form|the form|formular|formulaire|formulario|modulo)\b|استمارة|表格",re.I),
"""Forms, done well:
- Use page first to see every question, also on what is further down. Fill what they told you or what you find where they keep it (their CV, an earlier mail, what you remember). Write all fields you know in one go.
- Never guess a fact about them. Leave passwords, card and ID numbers and signatures to them.
- At the end check each field, stop before the last button unless they said to send it, and say which fields are still empty."""),
"check":(re.compile(r"\b(?:proof ?read|double[- ]?check|check (?:this|that|my|the|if|whether|it|for)|is (?:this|that|it) (?:right|correct|true|legit|real|safe|a scam)|look (?:over|through) (?:this|my)|find (?:the |any )?(?:mistakes?|errors?)|what'?s wrong with|find out|überprüf\w*|vérifie\w*|revisa\w*|controlla\w*)\b|تحقق|检查|確認",re.I),
"""Checking, done well:
- Go through all of it with page, not only what is on screen. Do sums again yourself. Look facts up with research.
- For an offer, message or site that may be a trick: look at the real address, who is behind it, the pressure in it and what it wants from them.
- Say the verdict first, then each problem with its fix, the most important first. If it is all right, say that and stop. Name what you could not check.
- Change nothing unless they asked you to fix it."""),
}


def brief(words,most=2):
    """What to know for this request, or nothing."""
    found = [(m.start(),name,text) for name,(sign,text) in KNOW.items() for m in [sign.search(words)] if m]
    # Schoolwork and ordering are whole jobs, so they come before the small ones.
    found.sort(key=lambda x:(x[1] not in ("school","order"),x[0]))
    return "".join(text+"\n\n" for _,_,text in found[:most])


# ---- Whose browser it is -----------------------------------------------------------

ROOTS = {"win32":{"chrome.exe":"Google/Chrome/User Data","msedge.exe":"Microsoft/Edge/User Data","brave.exe":"BraveSoftware/Brave-Browser/User Data"},
         "darwin":{"chrome.exe":"Google/Chrome","msedge.exe":"Microsoft Edge","brave.exe":"BraveSoftware/Brave-Browser"},
         "linux":{"chrome.exe":"google-chrome","msedge.exe":"microsoft-edge","brave.exe":"BraveSoftware/Brave-Browser"}}
SCHOOL = re.compile(r"\b(?:school|college|uni\w*|student|class\w*|work|office|company|job|business)\b",re.I)


def base():
    if sys.platform=="win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")
    return Path.home()/("Library/Application Support" if sys.platform=="darwin" else ".config")


def people(browser="chrome.exe"):
    """[(folder, its name, e-mail address, whose school or company)] of the people set up in a browser. Only names, never sign-ins."""
    root = ROOTS.get(sys.platform,ROOTS["linux"]).get(browser)
    try:
        cache = json.loads((base()/root/"Local State").read_text(encoding="utf-8"))["profile"]["info_cache"] if root else {}
        return [(folder,str(p.get("name") or ""),str(p.get("user_name") or "").lower(),re.sub("NO_HOSTED_DOMAIN","",str(p.get("hosted_domain") or "")).lower())
                for folder,p in cache.items() if re.fullmatch(r"Default|Profile \d+",folder)]
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return []


def said(text):
    """A spoken address the way it is written: 'green hill school dot org' is greenhillschool.org."""
    text = re.sub(r"\s+(?:dot|punkt|point|punto)\s+",".",re.sub(r"\s+at\s+(?=\S+(?:\.|\s+dot\s))","@",str(text).lower()))
    return re.sub(r"\s+","",text)


def person(who,browser="chrome.exe"):
    """The one browser profile that is meant by an address, a school or a name. None when there is none, a list when several fit alike."""
    want,all_ = said(who),people(browser)
    if not want:
        return None
    scores = []
    for p in all_:
        _,name,mail,firm = p
        there = mail.partition("@")[2]
        words = [x for x in (mail,there,firm,there.partition(".")[0],said(name)) if len(x)>2]
        score = max([1. if want==x else .93 if len(want)>3 and (want in x or len(x)>4 and x in want) else SequenceMatcher(None,want,x).ratio() for x in words] or [0])
        if SCHOOL.search(who) and firm and score<.9:
            score = .9                  # 'My school account': the one that belongs to an organisation.
        scores.append((score,p))
    best = max((s for s,_ in scores),default=0)
    hits = [p for s,p in scores if s==best]
    return None if best<.84 else hits[0] if len(hits)==1 else hits


MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
VOUCH = re.compile(r"\b(?:accounts?|profiles?|e-?mail address|signed in|logged in|konto|compte|cuenta|conta)\b|حساب|@|\w\.(?:com|org|net|edu|sch|ac|ae|uk|de|co|io|me|school)\b|\bdot (?:com|org|net|edu|ae)\b|"
                   r"\bmy (?:school|work|college|uni\w*|office|company|personal|private|business)\b",re.I)
DOORS = ("accounts.google.com","login.microsoftonline.com","login.live.com","login.microsoft.com","appleid.apple.com","idmsa.apple.com","accounts.youtube.com")


def vouched(words):
    """The user spoke of an account at all. 'My English class' is not one, whatever the AI makes of it."""
    return bool(VOUCH.search(words or ""))


def meant(label,words):
    """The user's own words name the account on this line, by its address or its school."""
    found = MAIL.search(label or "")
    if not found:
        return False
    mail,all_ = found[0].lower(),said(words)
    near,_,there = mail.partition("@")
    spoken = re.sub(r"\s+(?:dot|punkt|point|punto)\s+",".",str(words or "").lower())
    for near_,there_ in re.findall(r"([\w.+-]+)(?:@|\s+at\s+)([\w-]+(?:\.[\w-]+)+)",spoken):
        # A list may write the name right up against the address, so only the end has to fit.
        if there_.rstrip(".")==there and len(near_)>2 and near.endswith(near_):
            return True
    if "@" in all_:
        return False                    # A whole address was said, and it is not this one.
    if there.partition(".")[0] in ("gmail","googlemail","outlook","hotmail","live","yahoo","icloud","proton","protonmail"):
        return False                    # Everybody has one of those, so it says nothing about which.
    return any(SequenceMatcher(None,there,said(x)).ratio()>=.84 for x in re.findall(r"[\w-]+(?:\.[\w-]+)+",re.sub(r"\s+dot\s+",".",words or ""))) or there.partition(".")[0] in all_


def doorway(address,title=""):
    """A page where one signs in or picks an account."""
    host = (urllib.parse.urlsplit(address).hostname or "").lower()
    return host in DOORS or bool(re.search(r"\b(?:choose|pick|select) an account|\b(?:sign|log) ?in\b|konto auswählen|anmelden|choisi\w* un compte|elige una cuenta|اختيار حساب|تسجيل الدخول",title,re.I))


def chooser(url,who=""):
    """Google's own page for picking an account, which then goes on to the address."""
    mail = said(who)
    return "https://accounts.google.com/AccountChooser?"+urllib.parse.urlencode({"continue":url,**({"Email":mail} if re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+",mail) else {})})


def googles(url):
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host in ("google.com","youtube.com","docs.new") or host.endswith((".google.com",".youtube.com"))


# ---- Google's documents ----------------------------------------------------------------

PAPER = re.compile(r"(https://docs\.google\.com/(document|spreadsheets|presentation)/(?:u/\d+/)?d/[\w-]{20,})(?:/|$|\?)")
PLAIN = {"document":"mobilebasic","spreadsheets":"htmlview","presentation":"htmlpresent"}


def readable(address):
    """Google draws its documents as a picture. The same one as a normal page, which can be read whole, or nothing."""
    found = PAPER.match(str(address or ""))
    return f"{found[1]}/{PLAIN[found[2]]}" if found and not str(address).rstrip("/").endswith(PLAIN[found[2]]) else ""


# ---- Extras nobody asked for -------------------------------------------------------------

REFUSE = re.compile(r"\W*(?:no,? ?thanks?|no,? thank you|not now|not today|maybe later|not interested|(?:continue|proceed|add|check ?out) without (?:\w+ ?){1,4}|(?:decline|skip|no) (?:the )?(?:offer|coverage|cover|protection|warranty|insurance|trial|upgrade)|"
                    r"reject (?:all|optional|non-essential)(?: cookies)?|(?:only|accept only|use|allow) (?:necessary|essential|required)(?: cookies)?(?: only)?|(?:necessary|essential) (?:cookies )?only|decline (?:all|optional)(?: cookies)?|"
                    r"nein,? danke|nur notwendige.{0,20}|alle ablehnen|non,? merci|tout refuser|continuer sans accepter|no,? gracias|rechazar todo|no,? grazie|rifiuta tutto|nee,? bedankt|لا,? شكرا|رفض الكل)\W*",re.I)
OFFERS = {"cover":r"warrant\w*|protection|insurance|coverage|care plan|garantie|garantía|versicherung|ضمان","trial":r"free trial|prime|member(?:ship)?|subscri\w*|premium|plus\b",
          "news":r"newsletter|notif\w*|sign up for|e-?mails? (?:and|with|about)|offers|deals|updates from|اشعارات","app":r"get the app|open in (?:the )?app|download (?:the|our) app|better in the app",
          "cookies":r"cookies?|consent|كوكيز","rate":r"rate (?:us|this|your)|feedback|survey|enjoying","extra":r"goes well with|you may also|add .{1,30} for (?:only|just)|make it a|upgrade to|gift ?wrap\w*|donat\w*|tip\b"}
GRAVE = re.compile(r"\b(?:unsaved|save (?:changes|your)|delete\w*|recover\w*|back ?up|two[- ]step|2-step|verif\w*|password|passkey|security|restart|overwrite|replace|permission|allergy|allerg\w*|leave (?:this )?(?:page|site))\b",re.I)


def refusal(items,words,done=()):
    """(number, control, why) of a No thanks that can be pressed without thinking, or None. Only for offers, and never when the user spoke of them."""
    for i,e in enumerate(items):
        name = " ".join(str(e.name or "").split())
        if e.off or not e.enabled or e.kind not in ("button","link") or len(name)>60 or not REFUSE.fullmatch(name):
            continue
        a,b,r,d = e.box
        near = " ".join(str(x.name) for x in items if not x.off and x.name and x is not e and abs(x.center[1]-(b+d)/2)<430 and abs(x.center[0]-(a+r)/2)<620)[:4000]+" "+name
        why = next((k for k,sign in OFFERS.items() if re.search(rf"\b(?:{sign})",near,re.I)),None)
        if why and (name.lower(),why) not in done and not GRAVE.search(near) and not re.search(rf"\b(?:{OFFERS[why]})",words,re.I):
            return i,e,why
    return None


# ---- Shops have a site for each country ------------------------------------------------------

AMAZON = {"AE":"ae","SA":"sa","EG":"eg","GB":"co.uk","IE":"ie","DE":"de","AT":"de","FR":"fr","IT":"it","ES":"es","NL":"nl","BE":"com.be","SE":"se","PL":"pl","TR":"com.tr","IN":"in","JP":"co.jp","CA":"ca","MX":"com.mx","BR":"com.br","AU":"com.au","SG":"sg","ZA":"co.za"}


def country():
    """'AE', the country this computer is set to, or nothing."""
    try:
        if sys.platform=="win32":
            import ctypes
            out = ctypes.create_unicode_buffer(16)
            return out.value.upper() if ctypes.windll.kernel32.GetUserDefaultGeoName(out,16) else ""
        if sys.platform=="darwin":
            import Foundation
            return str(Foundation.NSLocale.currentLocale().countryCode() or "").upper()
        return (re.search(r"_([A-Z]{2})",os.environ.get("LC_ALL") or os.environ.get("LC_ADDRESS") or os.environ.get("LANG") or "") or ["",""])[1]
    except (OSError,ImportError,AttributeError):
        return ""


def nearby(url):
    """The shop's own site for this country."""
    end = AMAZON.get(country()) if "://www.amazon.com/" in url else None
    return url.replace("://www.amazon.com/",f"://www.amazon.{end}/") if end else url
