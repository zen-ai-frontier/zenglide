"""How to hold a conversation: what to say at once, what not to say twice, and what the user's little sounds mean."""
from difflib import SequenceMatcher
import re

# Added to the rules when the answer is read out loud.
SPOKEN = """

This is a spoken conversation. Everything in say is read out loud the moment you write it, while you work. Talk the way a capable friend on the phone does:
- Short and plain. One thought at a time, in words people say. No lists, headings, brackets, symbols or web addresses. Say "about twenty dollars", not "$19.99/mo".
- Never read out a plan or a list of steps, and never put several steps in one say. The user hears it while you are still at the first one.
- Never open with sure, okay, of course or certainly, and never repeat their request back to them. They may have heard a quick "on it" from you already.
- While they are still speaking, do the parts that are clear without a word. Once they have finished, one say covers all of it, like "The tabs are closed and your PDFs are in Invoices."
- On a longer job, keep them company now and then: one line of at most eight words, in the same reply as the step it is about, like "Opening your subscriptions now." At most once every three or four steps. Nothing for a job of one or two steps.
- At the end, one sentence with the result and nothing else. If you already said it, just use done.
- You are shown what you have said so far. The user heard it. Never say it again, not in other words either.
- If they cut you off, they are not rude, they have something better to say. Go with what they say now. Pick the old point up again only if they ask or if it still matters, and then in a few words.
- If something is unclear and matters, ask one short question, then stop and let them answer."""

TALKING = """
This is a spoken conversation and your answer is read out loud. Talk like a good friend on the phone: one to three short sentences, one thought at a time, in words people say, with no lists, brackets, symbols or web addresses. Give the answer first. Don't open with sure, okay, great question or well, and don't repeat their words back. A greeting gets a greeting back, and "how are you" gets a short, real answer. Follow what they mean, including a joke or a sigh. Ask something back only when you really want to know, one question at most, and not every time. When they only thank you or say goodbye, a few words are enough. Where it says that they cut you off, they never heard the rest: go with what they say now and don't start over. Say more only when they ask for more."""

# ---- the first word, at once -----------------------------------------------------------

SEARCH = re.compile(r"\b(?:research|look (?:up|into)|find out|search|latest|news|weather|price of|how much (?:is|are|does)|compare)\b",re.I)
SEE = re.compile(r"\b(?:this|these|here|on (?:my|the) screen|do you see|can you see|look at|read)\b",re.I)
ASKS = re.compile(r"^\W*(?:(?:hey|so|and|but|ok|okay|well|zen\w*)\W+)*(?:what|who|why|how|when|where|which|whose|is|are|was|were|does|do you|did|should|would|could it|explain|tell me|summari[sz]e)\b|\?\s*$",re.I)
SMALL = re.compile(r"\W*(?:(?:hey|hi|hello|yo|so|ok|okay|well|zen\w*|no|yes|yeah|great|nice|cool|perfect|awesome)\W*)*"
                   r"(?:thank(?:s| you).*|good (?:morning|night|evening|afternoon).*|bye.*|how are you.*|what'?s up.*|never ?mind.*)?\W*",re.I)
TELLS = re.compile(r"\W*(?:(?:so|and|but|well|yeah|yes|no|oh|okay|ok|actually|zen\w*)\W+)*(?:my\b|i(?!\s*(?:'d|would|want|need|wanna)\b)(?:'m|'ve|\b)|we\b|it(?:'s)?\b|that(?:'s)?\b|there(?:'s)?\b|he\b|she\b|they\b|you(?:'re)?\b)",re.I)
OPEN_END = re.compile(r"(?:\b(?:and|then|to|the|a|an|my|or|but|with|for|of|in|on|at|from|so|because|if|that|also|like|um|uh|which|into|about)|[,:…-]|\.\.\.)\s*$",re.I)
OTHER = {"es":("Vale.","Claro."),"fr":("D'accord.","Bien sûr."),"de":("Alles klar.","Mach ich."),"it":("Certo.","Va bene."),"pt":("Claro.","Certo."),"nl":("Oké.","Komt goed."),
         "pl":("Jasne.","Dobrze."),"hi":("ठीक है।","ज़रूर।"),"ur":("ٹھیک ہے۔","ضرور۔"),"ar":("حسنًا.","بالتأكيد."),"zh":("好的。","没问题。"),"ja":("はい。","わかりました。")}
ENGLISH = {"do":("On it.","Sure.","Will do."),"search":("Let me look that up.","Let me check."),"see":("Let me have a look.","Let me see."),
           "think":("Let me think.","Give me a second."),"yes":("Yes?","I'm here.")}
HELLO = re.compile(r"^\W*(?:(?:hey|hi|hello|yo|good (?:morning|night|evening|afternoon|day)|morning|evening|merry christmas|happy (?:new year|birthday|holidays|\w+day)|welcome back|nice to meet you|there|zen\w*|"
                   r"hola|buen[oa]s (?:d[ií]as|tardes|noches)|bonjour|bonsoir|salut|guten (?:morgen|tag|abend)|hallo|ciao|buongiorno|buonasera|ol[aá]|bom dia|boa (?:tarde|noite)|hoi|goede(?:morgen|middag|navond)|"
                   r"cześć|dzień dobry|नमस्ते|السلام عليكم|سلام|مرحبا|صباح الخير|مساء الخير|你好|早上好|晚上好|こんにちは|おはよう(?:ございます)?|こんばんは)(?!\w)\W*)+",re.I)
POLITE = re.compile(r"\W*(?:(?:so|and|but|well|ok|okay|zen\w*|please)\W+)*(?:can|could|would|will) you (?:please |just |quickly )*(?!(?:explain|tell|see|read|look|hear|feel|describe|summari[sz]e|help)\b)\w+",re.I)
# Said to a friend, not to a tool.
SOCIAL = re.compile(r"\W*(?:(?:so|and|but|well|ok|okay|oh|zen\w*)\W+)*(?:how(?:'?s| is| are| have| was| were)? (?:it|things|you|u|ya|life|everything|your)\b|what(?:'?s| is) (?:up|new|good|your)\b|what (?:are|were) you\b|who (?:are|made) you\b|"
                    r"(?:are|were|have|did) you\b(?! able)|do you (?:like|love|feel|sleep|dream|ever|have|remember|think|believe|want|miss|get)\b|can you (?:hear|feel)\b|you there\b)",re.I)


def finished(text):
    """Whether somebody could stop there. 'Open Gmail and' is only half of it."""
    return bool(text.strip()) and not OPEN_END.search(text)


def nod(text,language="en",before=""):
    """What to say at once, while the answer is worked out. Nothing where only the real answer would do: a greeting, small talk,
    or somebody telling about their day. before is what it said last time, which is never said twice in a row."""
    text = HELLO.sub("",text)
    if not text.strip(" .,!?") or SMALL.fullmatch(text) or SOCIAL.match(text) or len(text.split())<2 and language in ("en",""):
        return ""
    if language in OTHER:
        return "" if re.search(r"[?？؟]\s*$",text) else next(x for x in OTHER[language] if x!=before)
    if TELLS.match(text) and not ASKS.search(text):
        return ""
    return next(x for x in ENGLISH[kind(text)] if x!=before)


def kind(text):
    if POLITE.match(text) and not SEARCH.search(text):
        return "do"                     # "Can you open Spotify?" is a job, however politely put.
    return "search" if SEARCH.search(text) else "see" if ASKS.search(text) and SEE.search(text) else "think" if ASKS.search(text) else "do"


def patience(text):
    """How long to stay quiet first, in seconds. A question often has its answer by then, and that beats any "let me think"."""
    return 1.5 if kind(HELLO.sub("",text)) in ("think","see") else .7


def stock(language="en"):
    """Every first word there is, to have their sound ready."""
    return list(OTHER[language]) if language in OTHER else [x for group in ENGLISH.values() for x in group]


# ---- not saying it twice ----------------------------------------------------------------

SENTENCE = re.compile(r".+?(?:[.!?…]+[\"”’)]*(?=\s)|[。！？]+|\n+|$)\s*",re.S)
GLUE = set("i ive im ill have has had it its is are was were be been now then the a an your you this that these those and so okay ok all just for to of there here we".split())
NOT = re.compile(r"\b(?:not|no|never|none|nothing|without|failed|unable|can ?not|\w+n'?t)\b",re.I)


def core(text):
    return {x for x in re.findall(r"\w+",text.lower().replace("'","").replace("’","")) if x not in GLUE}


def repeated(sentence,said):
    """Whether the user has heard this already. A different name, number or 'not' makes it news."""
    mine = core(sentence)
    for old in said:
        for one in SENTENCE.findall(old):
            theirs = core(one)
            if bool(NOT.search(one))==bool(NOT.search(sentence)) and (mine==theirs and mine or mine and len(mine)<len(theirs)<=len(mine)+4 and mine<theirs
                                                                      or " ".join(one.lower().split())==" ".join(sentence.lower().split())):
                return True
    return False


# Words that make no difference to what is told.
SAME = set("item items thing things one ones first now currently also there done so far total just added add put set been shows showing listed called named name in on at with by from s".split())


def retold(sentence,said):
    """The same facts in other words: 'The first item is the Attract necklace, 281 dirhams' after 'The first one in your cart is the Attract necklace, 281 dirhams'."""
    mine = core(sentence)
    if len(mine)<4 or sentence.rstrip().endswith("?"):
        return False
    for old in said:
        for one in SENTENCE.findall(old):
            theirs = core(one)
            if bool(NOT.search(one))==bool(NOT.search(sentence)) and not mine-theirs-SAME and len(mine&theirs)>=4 and not PROMISE.match(one.strip()):
                return True
    return False


# "Closing your tabs now" is not yet the news that they are closed.
PROMISE = re.compile(r"(?:i'?m |i am |i'?ll |let me |now |just |going to )*\w+ing\b|i'?ll\b|let me\b",re.I)


TROUBLE = re.compile(r"\b(?:can ?not|\w+n[’']?t|unable|failed|failing|refus\w+|blocked|no luck|not (?:load|open|respond|work|connect)\w*|still)\b",re.I)


def moaning(text,said):
    """The same bad news in other words. Three tries at a site that is down were three times 'it still won't load'."""
    mine = core(text)
    return bool(TROUBLE.search(text)) and len(mine)>3 and any(
        TROUBLE.search(old) and len(mine&core(old))>=max(3,.5*min(len(mine),len(core(old)))) and not set(re.findall(r"\d+",text))-set(re.findall(r"\d+",old)) for old in said[-4:])


def fresh(text,said):
    """The part of this that has not been said yet."""
    return "".join(x for x in SENTENCE.findall(text) if not repeated(x,said) and not retold(x,said)).strip() if said else text


# ---- cutting in --------------------------------------------------------------------------

# "Mm-hm" and "right" mean go on. They are no reason to stop talking.
NODS = re.compile(r"\W*(?:(?:m+ ?h+m+|mm+|h+m+|u+h+(?: ?huh)?|a+h+|o+h+|yeah|yep|yes|yup|right|ok|okay|sure|cool|nice|wow|great|good|i see|got it|true|exactly|really|interesting|"
                  r"ha(?: ?ha)+|go on|carry on|keep going|continue|mhm|aha|ja|sí|si|oui|はい|うん|嗯|好)\W*)+",re.I)
NEWS = "(News about a project, not asked for)"      # stands where the user's words would, when nobody asked

YES = re.compile(r"\W*(?:(?:yes|yeah|yep|yup|ok|okay|sure|right|mm+|m+ ?h+m+|uh[ -]?huh|mhm|sí|si|oui|ja|sim|da|evet|haan|हाँ|हां|ہاں|نعم|ايوه|да|はい|うん|是的?|对|好的?|嗯)\W*)+",re.I)
ONLY_WAIT = re.compile(r"\W*(?:(?:no|okay|ok|hey|please|oh|zen\w*)\W+)*(?:(?:wait|hold on|hang on|hold up|one (?:second|sec|moment|minute)|quiet|be quiet|shut up|enough|that's enough|shh+)\W*)+(?:a (?:second|sec|moment|minute)|please)?\W*",re.I)
GO_ON = re.compile(r"\W*(?:(?:okay|ok|sorry|yes|yeah|please|zen\w*|and)\W+)*(?:go on|go ahead|carry on|keep going|continue(?: (?:please|what you were saying))?|you were saying|what were you saying|finish what you were saying|what was the rest)\W*(?:please)?\W*",re.I)


AGAIN = re.compile(r"\W*(?:(?:sorry|zen\w*|please|can you|could you|hey|wait)\W+)*(?:(?:say|tell me|repeat) (?:that|it)(?: (?:again|once more|one more time))?|say again|repeat(?: yourself)?|come again|pardon(?: me)?|"
                   r"what did you (?:just )?say|what was that|i didn'?t (?:hear|catch|get) (?:that|you|it))\W*(?:please|again)?\W*",re.I)


def flat(text):
    return re.findall(r"\w+",text.lower().replace("'","").replace("’",""))


def near(a,b):
    """The same word, or one misheard for the other."""
    return a==b or len(a)>3 and len(b)>3 and (a[:4]==b[:4] or a[:2]==b[:2] and SequenceMatcher(None,a,b).ratio()>.7)


def unechoed(text,over):
    """What the user said, without the words of Zenglide's own that the microphone caught just before."""
    words,own = text.split(),flat(over)
    heard = [" ".join(flat(x)) for x in words]
    # Three words in a row that it said too are its own, wherever they are. A little misheard still counts.
    mine = [False]*len(words)
    for i in range(len(words)):
        for j in range(len(own)):
            n = 0
            while i+n<len(words) and j+n<len(own) and near(heard[i+n],own[j+n]):
                n += 1
            if n>=(2 if i==0 else 3):
                mine[i:i+n] = [True]*n
    last = max((i for i,x in enumerate(mine) if x),default=-1)
    if last+1<len(words):
        words,heard = words[last+1:],heard[last+1:]     # What the user says comes after what it was saying.
    # And the tail of its last word: "prize. Say that again?" while it was saying "pride".
    if len(words)>1 and words[0][-1:] in ".!?," and any(near(heard[0],x) for x in own) and not ONLY_WAIT.fullmatch(words[0]):
        words = words[1:]
    return " ".join(words)


def meant(text,over,sure):
    """The words to act on when somebody spoke while Zenglide was talking and it stopped to listen, or '' to go on talking.

    sure: a voice went on after it had gone quiet, so it cannot have been its own."""
    if not flat(text) or NODS.fullmatch(text):
        return ""
    left = unechoed(text,over)
    if NODS.fullmatch(left):
        return ""
    own,mine = set(flat(over)),flat(left)
    # Its own voice comes back half misheard, so without that a phrase must be mostly new, or a plain "wait".
    news = 2*sum(x not in own for x in mine)>len(mine) and (len(mine)>2 or len(mine)==len(flat(text)))
    return left if sure or news or ONLY_WAIT.fullmatch(left) and not set(mine)&own else ""
