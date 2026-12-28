"""No repeated subjects across both channels (founder, 27 Dec 2026: "check no topic would be repeated which we already uploaded...
I strictly dont want any mistake on same"; "Yes add the repeat check").

The topic-id check in pipeline._used() let the same subject through under a new id (Kedarnath's snow marks twice, Ram Setu twice,
the "two sleeps" story on Learning and then in an SG-MYTH long). This compares a new script's distinctive names and numbers with
every uploaded video on both channels and refuses the script when it shares the subject. The one Short cut from its own long
(28 Nov 2026 rule; its topic id is the long's id + "#short") is not a repeat.

Measured on the 202 uploads of 27 Dec 2026: known repeats scored 0.44 to 0.76, unrelated pairs stayed under 0.40.

Titles are compared too (founder, 28 Dec 2026: "yes", after the 30 Dec onion-tears Short repeated the 13 Dec one): a Hinglish
script names few things in capital letters, so the name score missed "Pyaaz kaatne par aansu kyun aate hain?" written twice. Two
titles that share at least 2 uncommon words, making up half or more of the shorter title's own words, are the same subject. On the
uploads of 28 Dec this flagged Ram Setu, Chakravyuh, Kailasa, Sanchi, Kedarnath, the health-claim and the gold repeats.
"""
import math
import re
from pathlib import Path

from . import pieces

DONE = ("uploaded", "posted")
SCORE_MAX = 0.40           # share of the smaller script's distinctive weight found in the other one
MIN_SHARED = 3             # and at least this many distinctive names or numbers in common
COMMON_SHARE = 0.05        # a name in more than 5% of all scripts is not distinctive (India, RBI, Sensex ...)

STOP = set("""the and but this that these those here there what when where which who whom why how your you yours they them their
our ours we she her his him its was were are is been being have has had will would could should can may might must not now then than
also just only very more most much many some any all each every few other such same own into onto from with without about above below
over under after before again once ask send check pay reports cash one two three four five six seven eight nine ten painted grey
ek do teen chaar char paanch panch chhe chheh saat aath nau das gyarah barah sau hazaar hazar lakh crore""".split())
_CAP = re.compile(r"(?<![\w])([A-Z][a-zA-Z]{2,}|\d{3,}(?:[.,]\d+)?)")
_LOW = re.compile(r"(?<![\w])([a-z][a-z]{2,})")
TITLE_MIN, TITLE_SHARE, TITLE_COMMON = 2, 0.5, 4   # shared title words; their share of the shorter title; a word in more titles is common
TITLE_STOP = STOP | set("""kyun kyu kya kaise kab kaun kahan kisne kisko kitna kitne kitni hai hain tha the thi ho hota hoti hote hua
hui hue aate aata aati jaate jaata jaati karte karta karti kar ke ka ki ko se me mein par pe aur ya bhi nahi nahin na sach raaz rahasya
asli kahani sabut saboot saal din baar yeh woh ye wo is us in un apne apna apni aap hum log logo logon wala wali wale sabse bada badi
bade naya nayi phir ab toh hi bina""".split())
_TW = re.compile(r"[a-z\u0900-\u097f]{3,}")


def _text(script: dict) -> str:
    s = script or {}
    return " ".join([str(s.get("title", "")), str(s.get("hook", ""))] + [str(x.get("vo", "")) for x in s.get("scenes", [])])


def _names(text: str) -> set:
    return {w.lower() for w in _CAP.findall(text)} - STOP


def _title_words(script: dict) -> set:
    return set(_TW.findall(str((script or {}).get("title", "")).lower().replace("*", ""))) - TITLE_STOP


def _base(topic_id: str) -> str:
    return (topic_id or "").split("#", 1)[0]


def _pair(a, b) -> bool:
    """True for a long and the one Short cut from it (or the same piece)."""
    if a.id == b.id:
        return True
    ta, tb = (a.topic or {}).get("id") or "", (b.topic or {}).get("id") or ""
    return bool(ta and tb and ((ta.endswith("#short") and tb == _base(ta)) or (tb.endswith("#short") and ta == _base(tb))))


def check(piece, root: Path, done: list | None = None) -> list:
    """['repeat: ...'] when the piece's script shares its subject with an uploaded video on either channel; [] otherwise."""
    if not piece.script:
        return []
    done = done if done is not None else [p for p in pieces.list_all(root) if p.script and p.status in DONE]
    others = [p for p in done if not _pair(piece, p)]
    if not others:
        return []
    texts = {p.id: _text(p.script) for p in others}
    mine_text = _text(piece.script)
    lower = {}                                                       # words also written in small letters are ordinary words
    for t in list(texts.values()) + [mine_text]:
        for w in set(_LOW.findall(t)):
            lower[w] = lower.get(w, 0) + 1
    names = {pid: {w for w in _names(t) if lower.get(w, 0) < 3} for pid, t in texts.items()}
    mine = {w for w in _names(mine_text) if lower.get(w, 0) < 3}
    n = len(names) + 1
    df = {}
    for s in list(names.values()) + [mine]:
        for w in s:
            df[w] = df.get(w, 0) + 1
    keep = {w for w, c in df.items() if c <= max(6, n * COMMON_SHARE)}
    idf = {w: math.log(n / df[w]) for w in keep}
    mine = mine & keep
    w_mine = sum(idf[w] for w in mine)
    out = []
    tdf = {}
    for p in others:
        for w in _title_words(p.script):
            tdf[w] = tdf.get(w, 0) + 1
    my_title = _title_words(piece.script)
    for p in others:
        theirs_t = _title_words(p.script)
        shared_t = {w for w in my_title & theirs_t if tdf.get(w, 0) <= TITLE_COMMON}
        if len(shared_t) >= TITLE_MIN and len(shared_t) >= TITLE_SHARE * min(len(my_title), len(theirs_t)):
            title = str((p.script or {}).get("title", "")).replace("*", "")[:60]
            out.append((1.0, f"repeat: same title subject as {p.id} '{title}' (shared title words: {', '.join(sorted(shared_t))})"))
            continue
        theirs = names[p.id] & keep
        shared = mine & theirs
        w_theirs = sum(idf[w] for w in theirs)
        if len(shared) < MIN_SHARED or not w_mine or not w_theirs:
            continue
        score = sum(idf[w] for w in shared) / min(w_mine, w_theirs)
        if score >= SCORE_MAX:
            top = sorted(shared, key=lambda w: -idf[w])[:5]
            title = str((p.script or {}).get("title", "")).replace("*", "")[:60]
            out.append((score, f"repeat: same subject as {p.id} '{title}' (shared: {', '.join(top)}; {score:.2f})"))
    return [r for _s, r in sorted(out, reverse=True)[:2]]
