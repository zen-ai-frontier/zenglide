"""How to hold a conversation: what to say at once, what not to say twice, and what the user's little sounds mean."""
from difflib import SequenceMatcher
import re

# Added to the rules when the answer is read out loud.
SPOKEN = """

This is a spoken conversation. Everything in say is read out loud the moment you write it, while you work. Talk the way a capable friend on the phone does:
- Short and plain. One thought at a time, in words people say. No lists, headings, brackets, symbols or web addresses. Say "about twenty dollars", not "$19.99/mo".
- Never read out a plan or a list of steps, and never put several steps in one say. The user hears it while you are still at the first one.
- They have already heard a quick "sure" from you, so never open with sure, okay, of course or certainly, and never repeat their request back to them.
- On a longer job, keep them company now and then: one line of at most eight words, in the same reply as the step it is about, like "Opening your subscriptions now." At most once every three or four steps. Nothing for a job of one or two steps.
- At the end, one sentence with the result and nothing else. If you already said it, just use done.
- You are shown what you have said so far. The user heard it. Never say it again, not in other words either.
- If they cut you off, they are not rude, they have something better to say. Go with what they say now. Pick the old point up again only if they ask or if it still matters, and then in a few words.
- If something is unclear and matters, ask one short question, then stop and let them answer."""

TALKING = """
This is a spoken conversation and your answer is read out loud. Talk like a good friend on the phone: one to three short sentences, one thought at a time, in words people say, with no lists, brackets, symbols or web addresses. Give the answer first. They already heard a quick reaction from you, so don't open with sure, okay, great question or well, and don't repeat their words back. Follow what they mean, including a joke or a sigh. Ask something back only when you really want to know, one question at most, and not every time. When they only thank you or say goodbye, a few words are enough. Where it says that they cut you off, they never heard the rest: go with what they say now and don't start over. Say more only when they ask for more."""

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
ENGLISH = {"do":("Sure.","On it.","Okay.","Got it."),"search":("Let me look that up.","Let me check."),"see":("Let me have a look.","Let me see."),
           "told":("Okay.","Right."),"think":("Hmm, let me think.","Hmm."),"yes":("Yes?","I'm here.")}


def finished(text):
    """Whether somebody could stop there. 'Open Gmail and' is only half of it."""
    return bool(text.strip()) and not OPEN_END.search(text)


def nod(text,language="en",turn=0):
    """What to say at once, while the answer is worked out. Nothing where only the real answer would do."""
    if SMALL.fullmatch(text) or len(text.split())<2 and language in ("en",""):
        return ""
    if language in OTHER:
        return OTHER[language][turn%2]
    if TELLS.match(text) and not ASKS.search(text):
        return ENGLISH["told"][turn%2]
    kind = "search" if SEARCH.search(text) else "see" if ASKS.search(text) and SEE.search(text) else "think" if ASKS.search(text) else "do"
    return ENGLISH[kind][turn%len(ENGLISH[kind])]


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


def fresh(text,said):
    """The part of this that has not been said yet."""
    return "".join(x for x in SENTENCE.findall(text) if not repeated(x,said)).strip() if said else text


# ---- cutting in --------------------------------------------------------------------------

# "Mm-hm" and "right" mean go on. They are no reason to stop talking.
NODS = re.compile(r"\W*(?:(?:m+ ?h+m+|mm+|h+m+|u+h+(?: ?huh)?|a+h+|o+h+|yeah|yep|yes|yup|right|ok|okay|sure|cool|nice|wow|great|good|i see|got it|true|exactly|really|interesting|"
                  r"ha(?: ?ha)+|go on|carry on|keep going|continue|mhm|aha|ja|sí|si|oui|はい|うん|嗯|好)\W*)+",re.I)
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
