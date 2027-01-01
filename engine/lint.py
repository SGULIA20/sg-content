"""Gates on the written piece before anything is voiced or posted (spec §4, §6.3-6.8). Pure functions, no I/O except load_lists."""
import re
from pathlib import Path

import yaml

from . import opening
from .config import CONTENT_DIR, is_story, story_words
from .pieces import Piece

DISCLAIMER = "Yeh investment advice nahi hai"
# The investment disclaimer belongs to money videos only (founder, 24 Nov 2026; fixed 7 Dec 2026 on his "Yes fix disclaimer" after it was
# spoken in a Voyager Short and printed under the Nigeria long). A piece is a money video when its topic names an investment or a money
# product; topic["money"] true or false settles it by hand.
MONEY = re.compile(r"\b(invest\w*|nivesh|share market|shares?|stocks?|mutual funds?|sip|ipo|bonds?|fd|fixed deposit|crypto\w*|bitcoin|dividend|"
                   r"portfolio|ppf|nps|epf|demat|trading|sensex|nifty|sona|chandi|gold|silver|returns?|insurance|bima|policy|premium|loans?|emi|"
                   r"tax|gst|byaaj|interest|rbi|sebi|ponzi|credit card|pension|rupee|dollar)\b", re.I)


def money(piece) -> bool:
    """True when this Learning with SG piece is about money, so it speaks and prints the investment disclaimer."""
    if piece.channel != "sglearning":
        return False
    topic = piece.topic or {}
    if "money" in topic:
        return bool(topic["money"])
    return bool(MONEY.search(str(topic.get("title") or "")))


MYTH_LABELS = {"scripture", "archaeology", "disputed", "legend", "documented"}
FINANCE_LABELS = {"reported", "official", "analyst-view"}
SHORT_WORDS = (90, 135)          # measured 20 Oct 2026: the clone speaks Hinglish at ~2.5 words/s; 135 words + pads ≈ 58 s
LONG_WORDS_PER_MIN = 140
AVATAR_MAX_SHARE = 0.25
SIMILARITY_MAX = 0.6
TITLE_MAX, IG_CAPTION_MAX, THREADS_MAX = 60, 2200, 500
LONG_TITLE_MAX = 100                    # founder, 13 Dec 2026: a long's title is the searched phrase plus an English tag
IG_TAGS = (5, 8)
SHARE = re.compile(r"\b(share|send|bhejo|bhej do|tag karo|forward)\b", re.I)
BIG_NUMBER_MAX = 12
PHONE = re.compile(r"(\+?\d[\d\s\-]{8,}\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


HOOK_WORDS_MAX_EN = 16           # English needs more small words for the same question (founder's English sample, 16 Nov 2026)
HOOK_WORDS_PLAYBOOK = 24         # the opening one or two sentences as spoken (playbook, 30 Nov 2026)
HOOK_WORDS_MAX = 12              # the first spoken line decides whether people stay (founder, 25 Oct 2026); Hinglish needs ke/ka/hai
SLOW_OPENING = re.compile(r"^\W*(subah|raat|shaam|dopahar|aaj|kal|ek din|ek baar|budhvaar|somvaar|mangalvaar|guruvaar|shukravaar|shanivaar|"
                          r"ravivaar|january|february|march|april|may|june|july|august|september|october|november|december|"
                          r"results ka din|bhai|papa|mummy|beta|beti|behen|wife)\b", re.I)


IMAGINE_OPENING = re.compile(r"^\W*(socho|sochiye|socho ki|imagine|kalpana|aapke ghar|aapne kabhi|ek din|ek baar|saal \d+|in \d{4}|dadi|nani|maa)\b", re.I)
EVERYDAY_FIRST = {"ek", "mandir", "ghar", "aap", "aapka", "aapke", "aapki", "hum", "hamare", "yeh", "woh", "kya", "kyun", "kaise", "jab", "agar",
                  "toh", "har", "koi", "kabhi", "sab", "log", "bachche", "school", "khaane", "raat", "subah", "the", "a", "your", "you", "when", "if"}
BELIEF_WRONG = re.compile(r"\b(nahi|galat|jhooth|myth|wrong|never|not)\b", re.I)


def check_opening(piece: Piece) -> list:
    """The first sentence of every Short, and of every long (founder, 10 Dec 2026: 'Yes 2nd': the hook rule enforced, not only advised;
    'Yes 1,3' the same evening: longs too). Shorts that
    opened with a famous name and a big number, or with 'the famous belief is wrong', lost about 39% of viewers in 3 seconds; those
    that opened with 'Socho...', a family scene or a set-up time lost 53-58% (logs/postmortem.json, 10 Dec 2026)."""
    hook = str((piece.script or {}).get("hook") or "").strip()
    first = re.split(r"(?<=[.?!])\s+", hook, maxsplit=1)[0] if hook else ""
    if not first:
        return []
    if IMAGINE_OPENING.search(first) or SLOW_OPENING.search(first):
        return ["opening: the first sentence sets a scene ('Socho...', a family member, a day or a year). Open on the famous name "
                "and its biggest number, or say flatly that the famous belief is wrong"]
    latin = re.findall(r"[A-Za-z]+", first)
    head = (latin[0] if latin else "")
    named = re.search(r"[\s'\"(][A-Z]", " " + first[1:]) or (head[:1].isupper() and head.lower() not in EVERYDAY_FIRST)
    if latin and not (re.search(r"\d", first) or named or BELIEF_WRONG.search(first)):
        return ["opening: the first sentence has no name, no number and no 'this belief is wrong'. Open on the famous name and its "
                "biggest number (e.g. 'Voyager 1 dharti se 25.9 arab km door hai'), or say flatly that the famous belief is wrong"]
    return []


def check_hook(piece: Piece) -> list:
    """Shorts open on the claim or the question: short, concrete, not a scene being set."""
    s = piece.script or {}
    hook = str(s.get("hook") or "").strip()
    first = str(((s.get("scenes") or [{}])[0]).get("vo") or "").strip()
    out = []
    if not hook:
        return ["hook: missing"]
    words = len(re.findall(r"\d[\d,.]*|[^\W\d_]+", hook))           # "5,000" is one word
    from . import lang
    from .config import playbook
    new = playbook(piece.id)          # 7 of 14 viral myth Shorts and all 4 longs open on a time, a place or a person: no longer turned down
    most = HOOK_WORDS_PLAYBOOK if new else HOOK_WORDS_MAX_EN if lang.english(piece) else HOOK_WORDS_MAX
    if words > most:
        out.append(f"hook: {words} words, at most {most}")
    if not new and SLOW_OPENING.search(hook):
        out.append("hook: opens by setting a scene (a time, a day or a character); open on the claim or the question")
    if not new and not ("?" in hook or re.search(r"\d", hook) or re.search(r"\s[A-Z]", hook)):
        out.append("hook: needs a question, a number or a name")
    if first and re.findall(r"\w+", first.lower())[:4] != re.findall(r"\w+", hook.lower())[:4]:
        out.append("hook: the first spoken line must start with the hook")
    return out


OPENER_SIMILAR = 0.35            # first pictures this alike look like a repeat to the viewer (founder, 25 Oct 2026)
CAST = ("bhai", "papa", "mummy", "beta", "beti", "behen", "wife", "sg", "bank uncle", "shopkeeper")
PHONE_WORDS = re.compile(r"\b(phone|screen|mobile|notification)\b", re.I)


SEND = re.compile(r"\b(bhejo|bhej do|bhejiye)\b", re.I)
SEND_EN = re.compile(r"\bsend (this|it)\b", re.I)            # English pieces (engine/lang.py): "Send this to your father, who ..."
SEND_WORDS_MAX = 14


def check_send(piece: Piece) -> list:
    """A Short ends by naming who to send it to: sends are Instagram's strongest signal for new viewers (founder, 25 Oct 2026)."""
    if piece.kind != "short":
        return []
    s = piece.script or {}
    line = str(s.get("end_question") or "").strip()
    scenes = s.get("scenes") or []
    last = str((scenes[-1] if scenes else {}).get("vo") or "")
    out = []
    from . import lang
    from .config import playbook
    send = SEND_EN if lang.english(piece) else SEND
    if not send.search(line):
        out.append("send: the Short must end with who to send it to ('Send this to your ..., who ...')" if lang.english(piece)
                   else "send: the Short must end with who to send it to ('... ko bhejo, jo ...')")
    elif len(re.findall(r"\w+", line)) > SEND_WORDS_MAX:
        out.append(f"send: the send line is longer than {SEND_WORDS_MAX} words")
    elif playbook(piece.id):          # 0 of 28 viral Shorts speak a send line; ours all did. It stays on the end card
        if send.search(last):
            out.append("send: the last spoken scene must be the story's last line (the answer, the twist or a question); the send line goes in "
                       "`end_question` only, it is shown on the end card and not spoken")
    elif not send.search(last):
        out.append("send: the last spoken scene must say the send line")
    return out


def check_opener(piece: Piece, recent: list) -> list:
    """The first picture is the thumbnail of the scroll: never a cast member staring at a phone, never close to the last Shorts' openers.
    `recent`: [(piece id, first-scene picture prompt)] of the same channel's last Shorts."""
    scenes = (piece.script or {}).get("scenes") or []
    prompt = str(((scenes[0] if scenes else {}).get("visual") or {}).get("prompt") or "")
    if not prompt or piece.kind != "short":
        return []
    out = []
    low = prompt.lower()
    if PHONE_WORDS.search(low) and any(re.search(rf"\b{c}\b", low) for c in CAST):
        out.append("opener: the first picture is a cast member with a phone again; open on the story's own object or moment")
    for pid, other in recent:
        if similarity(prompt, other) >= OPENER_SIMILAR:
            out.append(f"opener: the first picture is too close to {pid}'s; pick a different subject")
            break
    return out


_BANNED = None


def load_lists(root: Path = CONTENT_DIR) -> tuple:
    global _BANNED
    banned = yaml.safe_load((Path(root) / "banned.yaml").read_text())
    tags = yaml.safe_load((Path(root) / "hashtags.yaml").read_text())
    _BANNED = banned
    return banned, tags


def _tokens(text: str) -> set:
    return set(re.findall(r"[\wऀ-ॿ]+", text.lower()))


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def script_text(piece: Piece) -> str:
    s = piece.script or {}
    return " ".join([s.get("hook", "")] + [sc.get("vo", "") for sc in s.get("scenes", [])] + [s.get("end_question", "")])


def _phrase_re(phrase: str) -> re.Pattern:
    """Whole-phrase match: 'modi' must not hit 'commodity'. Word characters include Devanagari."""
    return re.compile(r"(?<![\w\u0900-\u097F])" + re.escape(phrase.strip().lower()) + r"(?![\w\u0900-\u097F])", re.IGNORECASE)


def _banned_hits(text: str, banned: dict, sections: list) -> list:
    out = []
    for section in sections:
        for phrase in banned.get(section, []):
            if _phrase_re(phrase).search(text):
                out.append(f"{section}: {phrase.strip()}")
    return out


def all_text(piece: Piece) -> str:
    """Everything the audience can read: script, captions, tags, cards (gates run over all of it)."""
    s = piece.script or {}
    c = s.get("captions", {})
    yt, ig, th = c.get("youtube", {}), c.get("instagram", {}), c.get("threads", {})
    cards = [f"{x.get('big_number', '')} {x.get('line', '')}" for x in s.get("cards", [])]
    cards += [f"{v['card'].get('big_number', '')} {v['card'].get('line', '')}" for v in (sc.get("visual") or {} for sc in s.get("scenes", [])) if v.get("card")]
    return " \n ".join([script_text(piece), yt.get("title", ""), yt.get("description", ""), " ".join(yt.get("tags", [])),
                        ig.get("caption", ""), th.get("text", ""), *cards])


JARGON = ["free cash flow", "cash flow", "capex", "liquidation", "liquidated", "leverage", "ebitda", "basis point", "bps", "bear market",
          "bull market", "hyperscaler", "valuation", "market cap", "guidance", "yield", "open interest", "derivative", "fii", "dii",
          "q1 ", "q2 ", "q3 ", "q4 ", "eps", "headwind", "tailwind", "macro", "fiscal deficit"]     # founder, 30 Oct 2026: plain words only
# Only for the Reels drawn in code (news, extras, Top 10); the daily painted Shorts are working and stay as they are (founder, 31 Oct 2026)
CARD_JARGON = ["mclr", "spread", "arpu", "dicgc", "nasdaq", "dow jones", "s&p", "cagr", "xirr", "nav", "aum", "ytm", "coupon", "tranche",
               "withdrawals", "exit price", "base rate", "quarter"]

NUM = re.compile(r"\d+(?:[.,]\d+)*")
FIGURES_MAX = {"roundup": 6, "news": 3}   # founder, 31 Oct 2026: "use figures in situation where it is really mandatory"


def _numbers(text: str) -> set:
    """Every figure in a text as a plain number string: '₹8,387 cr' -> {'8387'}, '-29.1%' -> {'29.1'}."""
    out = set()
    for m in NUM.findall(text or ""):
        v = m.replace(",", "")
        out.add(v[:-2] if v.endswith(".0") else v)
    return out


def _is_year(v: str) -> bool:
    return v.isdigit() and len(v) == 4 and 1900 <= int(v) <= 2099


def card_hits(piece: Piece) -> list:
    """Reels drawn in code only. A news card may only show a figure the voice says in that same scene (31 Oct 2026: cards showed 8.96%, Rs 4,715 and '3 guna'
    while the narration said something else)."""
    out = []
    if not drawn_in_code(piece):
        return out
    for i, sc in enumerate((piece.script or {}).get("scenes", [])):
        card = (sc.get("visual") or {}).get("card") or {}
        shown = _numbers(f"{card.get('big_number') or ''} {card.get('line') or ''}")
        missing = sorted(shown - _numbers(sc.get("vo", "")))
        if missing:
            out.append(f"card: scene {i} shows {', '.join(missing)} but its voice line does not say it; show only what is said, or leave big_number empty")
    return out


def drawn_in_code(piece: Piece) -> bool:
    """A news, extra or Top 10 Reel whose pictures are cards drawn in code (not a daily Short painted by Gemini)."""
    t = {**((piece.topic or {}).get("preset") or {}), **(piece.topic or {})}
    return piece.channel == "sglearning" and piece.kind == "short" and bool(t.get("graphics") or t.get("news") or t.get("extra") or t.get("roundup"))


def figure_hits(piece: Piece) -> list:
    """Too many figures in a Reel drawn in code: years do not count; the Top 10 may use 6, a news or extra Reel 3."""
    if not drawn_in_code(piece):
        return []
    t = {**((piece.topic or {}).get("preset") or {}), **(piece.topic or {})}
    kind = "roundup" if (t.get("roundup") or "TOP 10 ROUNDUP" in str(t.get("summary", ""))) else "news"
    figures = {v for sc in (piece.script or {}).get("scenes", []) for v in _numbers(sc.get("vo", "")) if not _is_year(v)}
    cap = FIGURES_MAX[kind]
    if len(figures) > cap:
        return [f"figures: {len(figures)} different numbers spoken ({', '.join(sorted(figures, key=float)[:10])}), allowed {cap}; keep only the "
                f"numbers the story cannot do without and say the rest in words (kaafi sasta, double, aadha)"]
    return []


FACT_FIGURES_MIN = 3        # distinct numbers or years a Learning with SG Short must speak
FACT_SCENES_SHARE = 0.5     # share of the scenes that must state a fact from the sheet (facts_used)
FACT_FIGURES_LONG, FACT_SCENES_SHARE_LONG = 12, 0.4    # a long (28 Nov 2026: today's gold long had 9 figures and 11 cited scenes of 66)


PLAYBOOK_FIGURES, PLAYBOOK_FIGURES_LONG, PLAYBOOK_SCENES_SHARE = 2, 8, 0.3


def fact_hits(piece: Piece) -> list:
    """A Learning with SG Short must carry the story's hard facts (founder, 28 Nov 2026, on the 2,000 note Short: 'where were the facts, worst
    script we uploaded ever'): its fact sheet held the 3.56 lakh crore in circulation, 97.26% returned and the 2016/2017 dates, and the script
    spoke none of them. At least FACT_FIGURES_MIN different numbers or years in the spoken lines, and at least half the scenes citing a fact."""
    if piece.channel != "sglearning" or piece.kind not in ("short", "long") or not (piece.script or {}).get("scenes"):
        return []
    scenes = piece.script["scenes"]
    figures = {v for sc in scenes for v in _numbers(sc.get("vo", ""))}
    cited = sum(1 for sc in scenes if sc.get("facts_used"))
    out = []
    need, share = (FACT_FIGURES_MIN, FACT_SCENES_SHARE) if piece.kind == "short" else (FACT_FIGURES_LONG, FACT_SCENES_SHARE_LONG)
    from .config import playbook
    if playbook(piece.id):            # the quotas turned scripts into lists of figures; the audit against the fact sheet still guards every claim
        need, share = (PLAYBOOK_FIGURES, PLAYBOOK_SCENES_SHARE) if piece.kind == "short" else (PLAYBOOK_FIGURES_LONG, PLAYBOOK_SCENES_SHARE)
    if len(figures) < need:
        out.append(f"facts: only {len(figures)} different numbers or years spoken, need at least {need}; put the strongest figures and dates of the "
                   f"fact sheet in the hook and the middle lines, in digits")
    if cited < len(scenes) * share:
        out.append(f"facts: only {cited} of {len(scenes)} scenes state a fact from the sheet (facts_used); a scene with no fact must be a question, "
                   f"the send line or the disclaimer, never an invented event")
    return out


def pack_hits(piece: Piece) -> list:
    """Every figure on the information-rich thumbnail must be one the video says or its fact sheet holds: the picture is a promise."""
    pack = ((piece.script or {}).get("thumbnail") or {}).get("pack")
    if not pack:
        return []
    norm = lambda t: {m.replace(",", "").rstrip(".") for m in re.findall(r"\d[\d,]*\.?\d*", str(t))}
    allowed = set()
    for sc in (piece.script or {}).get("scenes", []):
        allowed |= norm(sc.get("vo", ""))
    for f in piece.facts or []:
        allowed |= norm(f.get("text", "")) | norm(f.get("number", ""))
    for c in (piece.script or {}).get("cards", []):
        allowed |= norm(c.get("big_number", "")) | norm(c.get("line", ""))
    shown = []
    for k in ("l1", "l2", "l3"):
        shown.append(pack.get(k, ""))
    shown += [i.get("label", "") for i in pack.get("inset") or []] + [c for c in pack.get("chips") or []]
    doc = pack.get("doc") or {}
    shown += [x for r in doc.get("rows") or [] for x in r] + list(doc.get("total") or [])
    bad = sorted({n for t in shown for n in norm(t)} - allowed - {"0", "1", "2", "3", "5", "10", "100"})
    return [f"thumbnail: the figure(s) {', '.join(bad[:6])} on the thumbnail are not said in the video or on its fact sheet; use only the video's own figures"] if bad else []


def jargon_hits(piece: Piece) -> list:
    """Money and tech jargon in the spoken lines of a Learning with SG Short; each must be said in plain words instead."""
    if piece.channel != "sglearning" or piece.kind != "short":
        return []
    spoken = " " + " ".join(sc.get("vo", "") for sc in (piece.script or {}).get("scenes", [])).lower() + " "
    words = JARGON + (CARD_JARGON if drawn_in_code(piece) else [])
    found = [j.strip() for j in words if re.search(r"(?<![a-z])" + re.escape(j.strip()) + r"(?![a-z])", spoken)]
    return [f"jargon: say {', '.join(found)} in everyday words (founder: a 15-year-old must follow it)"] if found else []


def check_script(piece: Piece, banned: dict, prior_scripts: list) -> list:
    reasons = []
    s = piece.script or {}
    scenes = s.get("scenes", [])
    text = script_text(piece)
    reasons += _banned_hits(text, banned, ["politics", "communal", "advice"])
    reasons += jargon_hits(piece)
    reasons += card_hits(piece) + figure_hits(piece) + fact_hits(piece) + pack_hits(piece)
    if piece.channel == "arthvan":
        reasons += _banned_hits(text, banned, ["myth_forbidden"])
        for i, sc in enumerate(scenes):
            if sc.get("label") not in MYTH_LABELS and sc.get("facts_used"):      # a scene that states a fact must say what kind of evidence it is
                reasons.append(f"label: scene {i} has no evidence label")
    from . import lang
    from .config import playbook, PLAYBOOK_WORDS, STORY_WORDS, STORY_WORDS_BY_CHANNEL
    if piece.kind == "short" and money(piece) and lang.disclaimer(piece).lower() not in text.lower():
        reasons.append("disclaimer: finance script must speak the disclaimer line")
    elif piece.channel == "sglearning" and not money(piece) and lang.disclaimer(piece).lower() in text.lower():
        reasons.append("disclaimer: this is not a money video, so take the investment disclaimer out of the spoken lines")
    elif piece.kind == "short" and money(piece) and playbook(piece.id) and len(scenes) > 4 and \
            lang.disclaimer(piece).lower() in " ".join(sc.get("vo", "") for sc in scenes[-2:]).lower():
        reasons.append("disclaimer: say it once in the middle, at the end of the scene that names the risk, never in the last two scenes")
    words = len(re.findall(r"[\wऀ-ॿ]+", " ".join(sc.get("vo", "") for sc in scenes)))
    if piece.kind == "short":
        lo, hi = story_words(piece.channel, piece.topic) if is_story(piece.channel, piece.kind) else SHORT_WORDS
        if playbook(piece.id) and is_story(piece.channel, piece.kind) and (lo, hi) in (STORY_WORDS, STORY_WORDS_BY_CHANNEL.get(piece.channel)):
            lo, hi = PLAYBOOK_WORDS.get(piece.channel, (lo, hi))      # the ordinary Short only: a news item, an extra Reel and the Top 10 keep their own lengths
            from .config import length_arm, LENGTH_TEST
            if length_arm(piece.id):                                        # founder, 1 Jan 2027: the short arm of the length test
                lo, hi = LENGTH_TEST["words"].get(piece.channel, (lo, hi))
    else:
        target = int(piece.topic.get("target_minutes") or 15) * LONG_WORDS_PER_MIN
        lo, hi = int(target * 0.8), int(target * 1.2)
    if not lo <= words <= hi:
        reasons.append(f"length: {words} words, allowed {lo}-{hi}")
    if piece.kind == "short":
        reasons += check_hook(piece) + check_opening(piece)
    elif playbook(piece.id):                                          # founder, 10 Dec 2026 ('Yes 1,3'): longs too; 'Saal 1964, Botswana...'
        reasons += check_opening(piece)                               # and 'Saal 1929, Iraq...' opened the slow longs
    if scenes:
        share = sum(1 for sc in scenes if (sc.get("visual") or {}).get("type") == "avatar") / len(scenes)
        if share > AVATAR_MAX_SHARE:
            reasons.append(f"avatar: {share:.0%} of scenes, cap {AVATAR_MAX_SHARE:.0%}")
    for prior in prior_scripts:
        if similarity(text, prior) >= SIMILARITY_MAX:
            reasons.append("originality: too close to an earlier script")
            break
    return reasons


def check_captions(piece: Piece, hashtags: dict) -> list:
    reasons = []
    c = (piece.script or {}).get("captions", {})
    yt, ig, th = c.get("youtube", {}), c.get("instagram", {}), c.get("threads", {})
    allowed = hashtags.get(piece.channel, {})
    banned = load_lists()[0] if _BANNED is None else _BANNED
    public = all_text(piece)[len(script_text(piece)):]
    reasons += _banned_hits(public, banned, ["politics", "communal", "advice"] + (["myth_forbidden"] if piece.channel == "arthvan" else []))
    most = LONG_TITLE_MAX if piece.kind == "long" else TITLE_MAX
    if len(yt.get("title", "")) > most:
        reasons.append(f"title: {len(yt['title'])} chars, max {most}")
    if len(ig.get("caption", "")) > IG_CAPTION_MAX:
        reasons.append("instagram: caption too long")
    from . import lang
    if money(piece) and lang.disclaimer(piece).lower() not in ig.get("caption", "").lower():
        reasons.append("disclaimer: Instagram caption must carry the disclaimer")
    if piece.channel == "sglearning" and not money(piece) and lang.disclaimer(piece).lower() in ig.get("caption", "").lower():
        reasons.append("disclaimer: this is not a money video, so take the investment disclaimer out of the Instagram caption")
    if not SHARE.search(ig.get("caption", "")):
        reasons.append("share: Instagram caption needs one share line (share karo / bhejo) naming who to send it to")
    tags = ig.get("hashtags", [])
    if not IG_TAGS[0] <= len(tags) <= IG_TAGS[1]:
        reasons.append(f"hashtags: {len(tags)} Instagram tags, need {IG_TAGS[0]}-{IG_TAGS[1]}")
    unknown = [t for t in tags if t not in allowed.get("instagram", [])]
    if unknown:
        reasons.append(f"hashtags: not in the allowed list: {', '.join(unknown)}")
    if len(th.get("text", "")) > THREADS_MAX:
        reasons.append(f"threads: {len(th['text'])} chars, max {THREADS_MAX}")
    s = piece.script or {}
    bigs = [c.get("big_number", "") for c in s.get("cards", [])] + [(sc.get("visual") or {}).get("card", {}).get("big_number", "") for sc in s.get("scenes", []) if (sc.get("visual") or {}).get("card")]
    for b in bigs:
        if len(b) > BIG_NUMBER_MAX:
            reasons.append(f"card: big_number '{b}' is {len(b)} characters, max {BIG_NUMBER_MAX}")
    for name, blob in (("youtube", yt.get("description", "") + yt.get("title", "")), ("instagram", ig.get("caption", "")), ("threads", th.get("text", ""))):
        if PHONE.search(blob) or EMAIL.search(blob):
            reasons.append(f"pii: phone number or email in {name} text")
    return reasons
