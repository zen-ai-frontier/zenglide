"""Loudness, noise tags and stop words in many languages.

Taken from Freefall, copyright (c) 2026 Freefall contributors, MIT licence. See LICENSE.
"""
from __future__ import annotations

import array
import math
import re
import unicodedata


def rms_dbfs(pcm: bytes) -> float:
    s = array.array("h")
    s.frombytes(pcm[: len(pcm) // 2 * 2])
    if not s:
        return -120.0
    acc = sum(x * x for x in s) / len(s)
    if acc <= 0:
        return -120.0
    return 20 * math.log10(math.sqrt(acc) / 32768.0)


# [BLANK_AUDIO], [ Silence ], (coughs), (music), *laughs*, ♪ ... ♪
_TAGS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]+")


def clean_transcript(text: str) -> str:
    """The spoken words only; "" when the transcript holds nothing but noise tags."""
    words = _TAGS.sub(" ", text or "")
    if not any(unicodedata.category(ch)[0] in "LN" for ch in words):
        return ""
    return " ".join(words.split())


def _norm(text: str) -> str:
    """Lower case, no punctuation except ' and -, no combining marks (Arabic
    short vowels, decomposed accents), single spaces."""
    s = unicodedata.normalize("NFD", text.replace("’", "'").lower())
    s = "".join(
        " " if unicodedata.category(ch)[0] == "P" and ch not in "'-" else ch
        for ch in s
        if unicodedata.category(ch) != "Mn"
    )
    return " ".join(s.split()).strip(" '-")


_STOP_WORDS = {
    # English
    "stop",
    "stop it",
    "stop now",
    "stop that",
    "stop stop",
    "cancel",
    "cancel that",
    "cancel it",
    "abort",
    "halt",
    "never mind",
    "nevermind",
    "freeze",
    # French
    "arrête",
    "arrete",
    "arrêtez",
    "arretez",
    "arrête-toi",
    "arrête toi",
    "arrête ça",
    "stoppe",
    "annule",
    "annuler",
    # Spanish, Portuguese
    "para",
    "pare",
    "detente",
    "alto",
    "cancela",
    "basta",
    "parar",
    # German
    "stopp",
    "abbrechen",
    "aufhören",
    "hör auf",
    # Arabic (with and without the article and hamza forms)
    "توقف",
    "وقف",
    "قف",
    "أوقف",
    "اوقف",
    "كفى",
    "إلغاء",
    "الغاء",
    "ألغ",
    "الغ",
    # Hindi, Chinese, Japanese, Korean, Russian
    "रुको",
    "बंद करो",
    "रुक जाओ",
    "停",
    "停止",
    "停下",
    "别动",
    "取消",
    "止めて",
    "やめて",
    "ストップ",
    "止まれ",
    "멈춰",
    "그만",
    "정지",
    "стоп",
    "остановись",
    "хватит",
    "отмена",
}
_STOP_WORDS = {_norm(w) for w in _STOP_WORDS}
_POLITE = r"hey|ok|okay|please|freefall|s'il te plait|por favor|bitte|من فضلك"
_LEAD = re.compile(rf"^(?:(?:{_POLITE})\s+)+")
_TRAIL = re.compile(rf"(?:\s+(?:{_POLITE}))+$")

# "You can stop speaking now", "just stop scrolling", "stop doing that", "shut up"
_ENOUGH = re.compile(
    r"(?:(?:hey|ok|okay|please|no|oh|bro|man|dude|just|now|and|so|zen\w*|you can|you may|you should|can you|could you|would you|will you|you need to|i said|i want you to|i need you to) )*"
    r"(?:stop (?:speaking|talking|reading|scrolling|typing|clicking|moving|repeating|doing (?:that|this|it|so)|what you(?:'re| are) doing|saying (?:that|it|the same (?:thing|things))|"
    r"it|that|this|everything|now|already)(?: (?:to me|it|that|this|yourself|out loud|aloud|the same thing|over and over|again and again))*|stop|shut up|be quiet|quit it|cut it out)"
    r"(?: (?:now|please|ok|okay|right now|already|bro|man|dude|zen\w*|thanks|thank you))*"
)


def is_stop(text: str) -> bool:
    s = _norm(clean_transcript(text))
    s = _TRAIL.sub("", _LEAD.sub("", s)).strip()
    if s in _STOP_WORDS or _ENOUGH.fullmatch(s):
        return True
    # "What same result? You can stop speaking, okay?" The last thing said is what counts.
    ends = [x for x in re.split(r"[.!?。！？]+", clean_transcript(text)) if x.strip()]
    while len(ends) > 1 and _TRAIL.sub("", _LEAD.sub("", _norm(ends[-1]) + " ")).strip() in ("", "hey", "ok", "okay", "please", "thanks", "thank you"):
        ends.pop()
    if len(ends) > 1 and _ENOUGH.fullmatch(_norm(ends[-1])):
        return True
    # "stop, stop" / "arrête arrête"
    parts = s.split()
    return len(parts) in (2, 3) and len(set(parts)) == 1 and parts[0] in _STOP_WORDS
