"""Bringing Zenglide up from anywhere, and the few commands that need no AI."""
import re
from hotkey import BUSY,KEYS,MODS,TOGGLE,Summon,altgr,chord,claim,held,pretty,spelled

LEAD = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|please|(?:[zsx][ea]nd?|then)[ -]?(?:gl[iy]de?r?s?|cl[iy]de|slide|guide|lied)\b|can you|could you|now|just)\W+)*",re.I)
TAIL = re.compile(r"(?:\W+(?:please|now|for me|thanks|thank you))*\W*$",re.I)
INSTANT = [(re.compile("(?:"+p+")$",re.I),what,arg) for p,what,arg in (
    (r"(?:turn (?:it|the (?:volume|sound)|the music) up|(?:turn up|raise) the (?:volume|sound|music)|volume up|louder)","keys",("volumeup",5)),
    (r"(?:turn (?:it|the (?:volume|sound)|the music) down|(?:turn down|lower) the (?:volume|sound|music)|volume down|quieter)","keys",("volumedown",5)),
    (r"(?:un)?mute(?: (?:it|the (?:sound|volume)|my (?:pc|laptop|computer)))?","keys",("mute",1)),
    (r"(?:pause|play|resume|unpause)(?: the)? (?:music|song|video)","keys",("playpause",1)),
    (r"(?:next|skip(?: this)?|skip the)(?: (?:song|track))","keys",("nexttrack",1)),
    (r"(?:previous|last) (?:song|track)","keys",("prevtrack",1)),
    (r"(?:show (?:me )?(?:the |my )?desktop|minimi[sz]e (?:everything|all(?: windows)?))","keys",("win+d",1)),
    (r"(?:take|grab) a screen ?shot","keys",("win+printscreen",1)),
    (r"lock (?:my |the )?(?:pc|laptop|computer|screen)","lock",None),
    (r"(?:hide|go away|disappear|hide yourself)","hide",None),
    (r"(?:come here|come to me|bring (?:me )?(?:the|your) pointer(?: here| in| out)?|pointer come here)","come",None),
    (r"(?:go (?:back )?(?:home|to (?:the|your) dock)|dock(?: the pointer)?)","dock",None),
    # In the window that was in use. Tabs and going back only count in a browser.
    (r"(?:open )?(?:a )?new (?:browser )?tab|open (?:a |another )(?:new )?tab","browser",("ctrl+t",1)),
    (r"(?:close|shut) (?:this|the|that|my) (?:current )?tab","browser",("ctrl+w",1)),
    (r"(?:re-?open|bring back|undo close|restore) (?:the |my |that )?(?:last |closed |last closed )?tab","browser",("ctrl+shift+t",1)),
    (r"(?:go to (?:the )?)?next tab","browser",("ctrl+tab",1)),(r"(?:go to (?:the )?)?(?:previous|last) tab","browser",("ctrl+shift+tab",1)),
    (r"go back(?: a page| one page)?","browser",("alt+left",1)),(r"go forward(?: a page| one page)?","browser",("alt+right",1)),
    (r"(?:refresh|reload)(?: (?:this|the)? ?(?:page|tab|site))?","browser",("f5",1)),
    (r"zoom in","browser",("ctrl+plus",2)),(r"zoom out","browser",("ctrl+minus",2)),
    (r"(?:scroll|page) down(?: a (?:bit|little))?|keep scrolling","scroll",5),(r"(?:scroll|page) up(?: a (?:bit|little))?","scroll",-5),
    (r"(?:scroll|go) (?:all the way |right )?(?:down )?to the (?:bottom|end)(?: of (?:the|this) page)?","scroll",100),
    (r"(?:scroll|go) (?:all the way |right )?(?:back )?(?:up )?to the (?:top|start)(?: of (?:the|this) page)?","scroll",-100),
    (r"minimi[sz]e (?:this|it|the window|this window)","window","small"),(r"maximi[sz]e (?:this|it|the window|this window)","window","big"),
    (r"(?:what(?:'s| is) the time|what time is it)","time",None),
    (r"(?:what(?:'s| is) (?:the|today's) date|what day is it(?: today)?)","date",None),
)]


SMALL = {x:i for i,x in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split())}|{
    "a":1,"an":1,"twenty":20,"twenty five":25,"thirty":30,"forty":40,"forty five":45,"fifty":50,"sixty":60,"ninety":90,"half an":.5}
SPAN = r"(?P<n>\d+(?:\.\d+)?|"+"|".join(sorted(SMALL,key=len,reverse=True))+r")[ -](?P<unit>second|sec|minute|min|hour|hr)s?"
TIMERS = (re.compile(rf"(?:set |start )?(?:a |an )?(?:timer|alarm) (?:for |of )?{SPAN}(?: (?:for|to|called) (?P<text>.+))?$",re.I),
          re.compile(rf"(?:set |start )?(?:a |an )?{SPAN} timer$",re.I),
          re.compile(rf"remind me in {SPAN} (?:to|about|that) (?P<text>.+)$",re.I),re.compile(rf"remind me (?:to|about|that) (?P<text>.+?) in {SPAN}$",re.I))
SUM = re.compile(r"(?:what(?:'s| is)|how much is|calculate|work out)?\s*(?P<sum>[-(]*\d[\d,.]*(?:\s*(?:[-+*/x×÷^()%]|plus|minus|times|multiplied by|divided by|over|percent of|per cent of|of|\d[\d,.]*))+)\s*=?$",re.I)


def total(text):
    """The answer to a sum somebody typed or said, or None when it is not plainly one."""
    said = text.lower()
    for a,b in (("percent of","%of"),("per cent of","%of"),("multiplied by","*"),("divided by","/"),("times","*"),("plus","+"),("minus","-"),("over","/"),("×","*"),("x","*"),("÷","/"),("^","**")):
        said = said.replace(a,b)
    said = re.sub(r"(?<=\d),(?=\d{3}\b)","",said)
    said = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*",r"\1/100*",said)
    if not re.fullmatch(r"[\d.\s+\-*/()]+",said) or not re.search(r"\d\s*[-+*/]",said) or re.search(r"\d\s+\d|\d{13}|\*\*\s*\d{3}|\*\*.*\*\*",said) or re.fullmatch(r"\d+(?:[-/]\d+)+",said.strip()):
        return None                     # Dates, phone numbers and huge powers are not sums.
    try:
        got = eval(compile(said.strip(),"sum","eval"),{"__builtins__":{}})      # Only digits, dots, brackets and + - * / get this far.
        if isinstance(got,complex) or abs(got)>1e15:
            return None
    except (SyntaxError,ArithmeticError,ValueError,TypeError,MemoryError):
        return None
    got = round(got,6)
    return f"{int(got) if got==int(got) else got:,}"


def instant(text):
    """(what, detail) for a command that needs no thinking, or None."""
    plain = TAIL.sub("",LEAD.sub("",text.strip().replace("’","'")))
    for rule in TIMERS:
        found = rule.match(plain)
        if found:
            n = SMALL.get(found["n"].lower()) if found["n"].lower() in SMALL else float(found["n"])
            minutes = n*{"s":1/60,"m":1,"h":60}[found["unit"][0].lower()]
            what = found.groupdict().get("text")
            return ("timer",(minutes,f"{n:g} {found['unit'].lower()}{'s'*(n!=1)}",what)) if .05<=minutes<=1440 else None
    found = SUM.match(text.strip().rstrip("?= ")) or SUM.match(plain)       # an opening bracket is part of the sum
    answer = found and total(found["sum"])
    if answer:
        return "sum",f"{' '.join(found['sum'].split())} = {answer}"
    return next(((what,arg) for rule,what,arg in INSTANT if rule.match(plain)),None)
