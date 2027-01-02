"""The founder's 10-second avatar intro in front of every Short and long (founder, 4 Nov 2026: test C, then "now this is superb, lets
continue like this also with long videos ... always").

The piece is written, voiced, painted and assembled as before. Before the upload, the hook, one bridge line and the fixed closing
"Aaiye isko samajhte hain." become the intro script (at most 26 words, so it fits 10 seconds), and the founder gets it on Telegram with
the avatar prompt (body language, lighting, a prop for the topic). The piece waits as "intro-wait". His clip comes back through the
Studio bot as inbox/intro/<piece id>.mp4, is checked (8-12 s, the words), composed in the piece's own frame (title band, captions, badge,
progress bar, a chart when the intro compares figures, the music bed under his voice) and joined to the body from scene 2 with a straight
cut; then the piece uploads. No clip: the piece waits, the founder is reminded at the deadline, and a late clip publishes at once (5 Nov 2026).

python -m engine.intro --plan <id>      print the intro script and prompt (nothing sent)
python -m engine.intro --needed         exit 0 when a waiting piece has its clip or passed its deadline (the Studio workflow then sweeps)
python -m engine.intro --sweep          collect clips, compose, upload; the overdue reminder past the deadline
python -m engine.intro --redo <id>      an already-uploaded piece: compose with its clip, replace the YouTube video (same schedule)
python -m engine.intro --ask-scheduled  send the intro request for already-scheduled pieces due within 3 days (the produce run does this)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import captions, pieces, secrets, slots
from .config import CHANNELS, ROOT, VIDEO

CLOSING = "Ruko, asli khel baaki!"
CLOSINGS = ["Ruko, asli khel abhi baaki hai!",                      # founder, 7 Nov 2026: the intro must sound like a news reporter breaking a story
            "Suniye, twist yahan hai!",                              # (founder, 4 Nov: the same closing every time wears out, so rotate; the
            "Jawab sunkar hosh ud jayenge!",                         # purpose stays: come with me, stay to the end)
            "Ye baat koi nahi batata, suniye!",                      # founder, 17 Nov 2026: "this poora sach yahan is too boring": every
            "Aage jo hua, yakeen nahi hoga!",                        # "poora sach ..." closing is gone; each one now promises a surprise
            "Ye sunkar aap chaunk jayenge!",
            "Ruko mat, ye dekhna zaroori hai!",
            "Chalo, parda uthate hain!",
            "Asli raaz ab khulega!",
            CLOSING]


_ONES = ["zero", "ek", "do", "teen", "chaar", "paanch", "chhe", "saat", "aath", "nau", "das", "gyarah", "barah", "terah", "chaudah", "pandrah",
         "solah", "satrah", "atharah", "unnees", "bees", "ikkees", "baees", "teees", "chaubees", "pachchees", "chhabbees", "sattaees", "atthaees",
         "untees", "tees", "ikattees", "battees", "taintees", "chauntees", "paintees", "chhattees", "saintees", "adtees", "untaalees", "chaalees",
         "iktaalees", "bayaalees", "taintaalees", "chavaalees", "paintaalees", "chhiyaalees", "saintaalees", "adtaalees", "unchaas", "pachaas",
         "ikyaavan", "baavan", "tirpan", "chauvan", "pachpan", "chhappan", "sattaavan", "atthaavan", "unsath", "saath", "iksath", "baasath",
         "tirsath", "chaunsath", "painsath", "chhiyaasath", "sadsath", "adsath", "unhattar", "sattar", "ikhattar", "bahattar", "tihattar",
         "chauhattar", "pachhattar", "chhihattar", "sathattar", "athhattar", "unaasi", "assi", "ikyaasi", "bayaasi", "tiraasi", "chauraasi",
         "pachaasi", "chhiyaasi", "sattaasi", "atthaasi", "navaasi", "nabbe", "ikyaanve", "baanve", "tiraanve", "chauraanve", "pachaanve",
         "chhiyaanve", "sattaanve", "atthaanve", "ninyaanve"]


def spell_number(n: int) -> str:
    """An Indian number in Hinglish words (4 Nov 2026: the avatar misread "99,99,999" from digits)."""
    if n < 100:
        return _ONES[n]
    parts = []
    for unit, name in ((10_000_000, "crore"), (100_000, "lakh"), (1_000, "hazaar"), (100, "sau")):
        if n >= unit:
            parts.append(f"{spell_number(n // unit)} {name}")
            n %= unit
    if n:
        parts.append(_ONES[n])
    return " ".join(parts)


def sayable(n: int) -> str:
    """A number the founder can say in one breath (founder, 11 Nov 2026, on "pachaanve lakh tiraanve hazaar aath sau pachhattar rupaye":
    "change this"): an exact figure of more than four words is rounded and said as "lagbhag ...": to the lakh from one lakh up (the ten lakh from a crore up), to
    the thousand from ten thousand up. A figure that is already round, or small, is said as it is. The video itself shows the exact figure."""
    exact = spell_number(n)
    step = 1000000 if n >= 10000000 else 100000 if n >= 100000 else 1000 if n >= 10000 else 1
    if n % step == 0 or len(exact.split()) <= 4:                     # "ek lakh pachaas hazaar" is easy to say as it is
        return exact
    return "lagbhag " + spell_number(int(n / step + 0.5) * step)


def spoken(text: str, english: bool = False) -> str:
    """Numbers written with commas (25,000 or 99,99,999) become words, so the avatar says them right; plain digits stay. An English
    line (engine/lang.py) gets "about 96 lakh", not Hinglish number words."""
    from . import lang
    say = (lambda n: lang.say_number(n)) if english else sayable
    return re.sub(r"\b\d{1,3}(?:,\d{2,3})+\b", lambda m: say(int(m.group(0).replace(",", ""))), text)


def closing_for(piece) -> str:
    from . import lang
    return _pick(piece, lang.CLOSINGS_EN if lang.english(piece) else CLOSINGS, 5)
MAX_WORDS = 20                              # about 8 seconds (founder, 9 Nov 2026: shorter, the first real picture and fact sooner); the bridge line is dropped when over
BRIDGE_MAX_WORDS = 13
MIN_S, MAX_S = 6.0, 12.0                    # the clip the founder sends back
DEADLINE_HOURS = 3                          # before the earliest slot (Instagram or YouTube): the reminder goes then
HOOK_H = 270                                # the big hook line over the first two seconds of a new-style Short
MUSIC_LUFS = -26                            # the bed under the founder's voice: audible, below him (founder, 4 Nov 2026, preview 4)
TAIL_S = 0.35                               # after his last word the body starts (founder, 4 Nov 2026: "trim the 1-2 second pause at the end")
VOICE_LUFS = -16
INBOX = Path("inbox") / "intro"
SILENCE_DB, SILENCE_S = -35, 0.2
SONNET = "claude-sonnet-5-5"

# a prop the avatar can have on the table, from the topic's words (the founder's clip shows the subject in the first second)
PROPS = [
    (("sip", "mutual fund", "fund house", "nav"), "a printed mutual-fund statement and a yellow highlighter"),
    (("gold", "sona", "dhanteras", "jewell"), "a small gold coin and a jewellery box"),
    (("fd", "fixed deposit", "bank", "savings", "interest", "byaaj"), "a bank passbook and a pen"),
    (("loan", "emi", "home loan", "car loan"), "a loan statement with the EMI amount circled"),
    (("tax", "regime", "80c", "salary", "ctc"), "a Form 16 and a calculator"),
    (("insurance", "claim", "hospital", "policy"), "a health insurance policy booklet"),
    (("petrol", "diesel", "fuel", "crude"), "a bike key and a fuel receipt"),
    (("job", "layoff", "hiring", "notice period", "appraisal"), "an office ID card on a lanyard"),
    (("upi", "fraud", "scam", "otp"), "a printed bank alert slip with one line circled in red"),
    (("share", "stock", "dividend", "us stocks", "zerodha"), "a printed share certificate and a small notebook with one price circled"),
    (("credit card", "minimum due"), "a credit card statement with the minimum due highlighted"),
]
NEUTRAL_PROPS = ["a steel chai glass and a small notebook", "a pair of reading glasses on a folded newspaper", "a pocket diary and a pen",
                 "a small stack of printed bills held together with a clip", "a brass paperweight and a notepad", "a wooden abacus"]
MYTH_PROP = "a printed photograph or old map of the place, held up to the camera for a moment"


def enabled(piece) -> bool:
    """Every Short and every long of both channels, the news and extra Reels included (founder, 5 Nov 2026: compulsory, nothing is
    scheduled without the 10-second intro)."""
    topic = piece.topic or {}
    from . import config
    if not config.INTRO_WAIT:
        return False
    return piece.kind in ("short", "long") and piece.channel in CHANNELS and not topic.get("adopted") and not topic.get("no_intro")   # no_intro: the founder said not to wait for his clip for this one (28 Nov 2026, Napoleon)


# ---------- the script and the prompt ----------
def _ask_claude(prompt: str) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=secrets.get("ANTHROPIC_API_KEY"))
    r = client.messages.create(model=SONNET, max_tokens=120, messages=[{"role": "user", "content": prompt}])
    try:
        from . import writer
        writer.record_spend(r.usage, writer.SPEND_FILE, None, factor=writer.SONNET_VS_OPUS)
    except Exception:
        pass
    return "".join(getattr(b, "text", "") for b in r.content).strip()


def bridge(piece, ask=_ask_claude) -> str:
    """One Hinglish line (at most 13 words) that states the tension behind the question, in everyday words; empty when it cannot be had."""
    script = piece.script or {}
    body = " ".join(sc.get("vo", "") for sc in script.get("scenes", [])[:5])
    from . import lang
    if lang.english(piece):
        prompt = (f"An English money explainer for ordinary Indians opens with this question: \"{script.get('hook', '')}\"\n"
                  f"The script that follows: {body[:900]}\n\nWrite ONE bridge line in plain Indian English of at most {BRIDGE_MAX_WORDS} words "
                  f"that states the stake or the surprise behind the question the way an excited TV news reporter would say it: punchy, "
                  f"urgent, in words a 15-year-old knows, no numbers that are not in the script, no Hindi words. It must flow naturally "
                  f"before the closing line \"{closing_for(piece)}\". Output only the line.")
    else:
      prompt = (f"A Hindi/Hinglish money-or-history explainer for ordinary Indians opens with this question: \"{script.get('hook', '')}\"\n"
                f"The script that follows: {body[:900]}\n\nWrite ONE bridge line in Hinglish (Latin script) of at most {BRIDGE_MAX_WORDS} words that "
                f"states the stake or the surprise behind the question the way an excited TV news reporter would say it: punchy, urgent, in words a "
                f"15-year-old knows, no numbers that are not in the script, no English finance terms, no 'aaj hum baat karenge'. It must flow "
                f"naturally before the closing line \"{closing_for(piece)}\". Output only the line.")
    try:
        line = ask(prompt).strip().strip('"').strip("'").split("\n")[0].strip()
    except Exception as e:
        print(f"intro bridge: no line from Claude ({type(e).__name__}: {secrets.scrub(str(e))[:120]}); question and closing only", flush=True)
        return ""
    words = line.split()
    if not words or len(words) > BRIDGE_MAX_WORDS + 3:
        return ""
    return line if line[-1] in ".?!" else line + "."


PLACES = [                                                            # founder, 5 Nov 2026: the background matches the reel's subject
    (r"\brbi\b", "outside the RBI headquarters in Mumbai, the grey stone facade and its pillars behind, morning light"),
    (r"\b(sensex|nifty|share|stock|market gir|market bhaag|ipo|demat|mutual fund|sip)\b", "a broker's office, a wall of green and red tickers softly blurred behind"),
    (r"\b(fd|fixed deposit|bank|emi|loan|byaaj|passbook|cheque|atm)\b", "inside a bank branch, counters, a token display and a short queue softly blurred behind"),
    (r"\b(sabzi|mandi|dukaan|shop|bazaar|kirana|tamatar|pyaaz)\b", "a busy vegetable market, stalls heaped with produce and the crowd softly blurred behind"),
    (r"\b(insurance|hospital|claim|premium|bimari|doctor)\b", "a hospital lobby, the reception desk and a corridor of white light softly blurred behind"),
    (r"\b(gold|sona|gehna|jeweller|sovereign)\b", "a jeweller's shop, glass counters of gold under warm spotlights softly blurred behind"),
    (r"\b(upi|phonepe|paytm|qr|fraud|scam|otp)\b", "a street of small shops with a QR code sign at every counter, evening light"),
    (r"\b(petrol|diesel|pump)\b", "a petrol pump forecourt at dusk, the price board lit behind"),
    (r"\b(salary|office|hr|pf|epfo|gratuity)\b", "an open-plan office floor after hours, desks and monitors softly blurred behind"),
    (r"\b(tax|itr|gst|income tax)\b", "outside the income tax office, its name board and steps behind"),
    (r"\b(mandir|temple|moorti|moortiyan|stupa|devta|shiva|krishna|mata)\b", "the courtyard of the temple this video is about, carved stone and pillars behind, early morning light"),
    (r"\b(qila|fort|deewar|wall|ramparts|garh)\b", "the ramparts of the fort this video is about, the wall running away into mist behind"),
    (r"\b(pahad|hill|mountain|parbat)\b", "a rocky hillside path, the hill this video is about rising behind"),
    (r"\b(nadi|river|ghat|samundar|sea|setu)\b", "a riverbank at sunrise, the water and far bank of this video's place behind"),
    (r"\b(khudai|excavation|asi|archaeolog|rakhigarhi|harappa)\b", "the edge of an excavation trench, string grids and brick walls behind"),
]


def _place_name(script: dict) -> str:
    """The place a Myth video is about: the first capitalised word of the title (Asirgarh, Kumbhalgarh, Sanchi, Tirupati), never the emoji."""
    for w in re.sub(r"[*_,:?!]", " ", script.get("title", "")).split():
        if w[:1].isupper() and w.isascii() and len(w) > 3 and w.lower() not in ("china", "india", "isro", "asi", "rbi", "mahabharat", "kahan", "kaun", "kyun", "kya"):
            return w
    return ""


def setting_for(piece, p: dict | None = None) -> str:
    """The background that matches the subject: the title and hook, then the first scenes, are searched for a known place; a Myth
    place is named outright. Falls back to the rotating list."""
    script = piece.script or {}
    head = " ".join([script.get("title", ""), script.get("hook", "")]).lower()
    body = " ".join(sc.get("vo", "") for sc in (script.get("scenes") or [])[:3]).lower()
    name = _place_name(script)
    places = PLACES if piece.channel == "sglearning" else [x for x in PLACES if "this video" in x[1]] + [x for x in PLACES if "this video" not in x[1]]
    for text in (head, body):                                           # the title and hook decide first, the opening scenes after
      for pattern, place in places:                                     # a Myth piece looks for its place before any money word (karza, bank)
        if re.search(pattern, text):
            if piece.channel == "arthvan" and name and "this video" in place:
                place = place.replace("the temple this video is about", f"the {name} temple").replace("the fort this video is about", f"{name} fort") \
                             .replace("the hill this video is about", f"{name} hill").replace("of this video's place", f"at {name}")
            return place
    return _pick(piece, SETTINGS[piece.channel])


def plan(piece, ask=_ask_claude) -> dict:
    """{"question", "bridge", "closing", "text", "words", "aspect", "prompt"}; the question is the piece's own hook, so the body never contradicts it."""
    script = piece.script or {}
    from . import lang
    en = lang.english(piece)
    question = spoken((script.get("hook") or (script.get("scenes") or [{}])[0].get("vo", "")).strip(), en)
    b = spoken(bridge(piece, ask), en)
    closing = closing_for(piece)
    text = " ".join(x for x in (question, b, closing) if x)
    if len(text.split()) > MAX_WORDS:                                 # over 10 seconds: a shorter closing first, the bridge goes last
        closing = "The twist is coming!" if en else _pick(piece, [c for c in CLOSINGS if len(c.split()) <= 4], 5)
        text = " ".join(x for x in (question, b, closing) if x)
    if len(text.split()) > MAX_WORDS:
        b, text = "", " ".join((question, closing))
    aspect = "9:16" if piece.kind == "short" else "16:9"
    out = {"question": question, "bridge": b, "closing": closing, "text": text, "words": len(text.split()), "aspect": aspect}
    out["options"] = options(piece, out, ask)
    if out["options"][0]["text"] != out["text"]:                      # the hooks written to the founder's brief replace the planned line
        out.update({k: out["options"][0][k] for k in ("text", "question", "closing", "words")})
        out["bridge"] = ""
    out["prompt"] = prompt_for(piece, out)
    return out


HOOK_WORDS = (20, 23)                       # founder, 17 Nov 2026 ("yes, use this prompt"): every hook is 20-23 words, about 10 seconds
HOOKS = 5
HOOK_TRIES = 4
# The hook tournament (founder, 24 Nov 2026: "Build the hook tournament next"; part of the December test). The writer used to give five
# hooks and name its own favourite. It now writes a pool of HOOK_POOL, three simulated viewers score every one, and the five he is sent
# are the five the panel rated highest, best first.
HOOK_POOL = 12
HOOK_TOKENS = 16000
PANEL = """Three people are scrolling short videos on their phones in India. Each sees the opening line below spoken by a presenter in the first
ten seconds of a video on a channel about {field}.

- A: 22, scrolls fast, bored easily, stops only for something strange or shocking.
- B: 41, a parent with little time, stops when a line touches their own life, family or money.
- C: 33, sceptical, has heard every clickbait line, stops only when a line is specific and sounds true.

For EACH line give each person's score from 1 to 10 for one question: "Do I stop scrolling AND want to hear the next sentence?"
Judge only the line itself. A vague or generic line scores low with everyone; a line whose first three words carry the surprise scores high.
Do not reward length or fancy words.

Lines:
{lines}

Reply with JSON only: {{"scores": [{{"line": <number>, "a": <1-10>, "b": <1-10>, "c": <1-10>}}]}}"""


def _ask_hooks(prompt: str) -> str:
    """The hook writer and its panel. 26 Nov 2026: with a pool of twelve hooks and last week's lessons added to the brief, the trailer
    request's 4,000 tokens ran out before any hook was written (the model thinks first), four tries in a row, and the founder was sent
    one old-style line ("why only 1 hook"). Room for the thinking and the list."""
    import anthropic
    client = anthropic.Anthropic(api_key=secrets.get("ANTHROPIC_API_KEY"))
    r = client.messages.create(model=SONNET, max_tokens=HOOK_TOKENS, output_config={"effort": "low"}, messages=[{"role": "user", "content": prompt}])
    if r.stop_reason != "end_turn":
        print(f"intro hooks: the writer stopped with {r.stop_reason}", flush=True)
    try:
        from . import writer
        writer.record_spend(r.usage, writer.SPEND_FILE, None, factor=writer.SONNET_VS_OPUS)
    except Exception:
        pass
    return "".join(getattr(b, "text", "") for b in r.content).strip()


def panel_scores(hooks: list, field: str, ask) -> dict:
    """{hook: mean score of the three viewers}; {} when the panel cannot be read (the writer's own order is then kept)."""
    import json as _json
    try:
        raw = ask(PANEL.format(field=field, lines="\n".join(f"{i}. {h}" for i, h in enumerate(hooks, 1))))
        data = _json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        out = {}
        for row in data.get("scores") or []:
            i = int(row.get("line") or 0) - 1
            marks = [float(row[k]) for k in ("a", "b", "c") if isinstance(row.get(k), (int, float))]
            if 0 <= i < len(hooks) and len(marks) == 3:
                out[hooks[i]] = round(sum(marks) / 3, 1)
        return out if len(out) >= max(2, len(hooks) // 2) else {}
    except Exception as e:
        print(f"hook panel: no scores ({type(e).__name__}: {secrets.scrub(str(e))[:100]})", flush=True)
        return {}

# The founder's own brief for the opening hook (17 Nov 2026), kept in his words; only the language line and the reply format are added.
HOOK_BRIEF = """Act as an expert YouTube Shorts scriptwriter specialising in {field}.

Based on the video summary I provide, write {n} alternative opening hooks in {tongue}.

Strict requirements:

1. Each hook must contain exactly {lo}-{hi} words.
2. Write each hook as three to five SHORT beats, not one long sentence: each beat is a sentence of two to seven words with its own full stop. Never one sentence joined by commas, "aur", "and" or "phir".
3. The shock comes in the first three words: the strangest fact, act or contrast of the story, stated flat. No setup, no "imagine", no scene-setting before it.
3a. The last beat is a short question of one to four words ("Kyun?", "Kaise?", "Kaun galat?", "Why?", "So who paid?").
3b. Model of the rhythm (do not copy the words): "Ek moorti chali. Poore 100 din. Apne pairon par. Sirf ek gawahi dene ke liye. Aur phir achanak ruk gayi. Kyun?"
4. Use powerful, cinematic and natural spoken language.
5. Make viewers feel they MUST watch till the end.
6. Avoid generic phrases like "Poora sach yahan", "Aap hairaan reh jayenge", "Video dekhiye", "the full truth is here", "you will be shocked", "watch this video".
7. Do not reveal the complete answer or climax.
8. Keep every hook unique, memorable and suitable for a 10-second YouTube Short opening.
9. Prioritise curiosity, retention and emotional impact over complicated vocabulary.
10. Use only names, places and numbers that are in the summary; add no new fact.

After writing all {n}, identify the strongest hook and make sure its word count is {lo}-{hi} words.

Reply with JSON only: {{"hooks": ["...", "..."], "strongest": <index from 0>, "why": "one short sentence"}}

VIDEO SUMMARY:
{summary}"""


def _summary(piece) -> str:
    script = piece.script or {}
    body = " ".join(sc.get("vo", "") for sc in script.get("scenes", []))
    return f"Title: {script.get('title', '')}\n{body[:2200]}"


def options(piece, first: dict, ask=_ask_claude, panel=None) -> list:
    """[{"text", "question", "closing", "words"}], the strongest first: the opening hooks written to the founder's brief, each a whole
    line of 20-23 words with no fixed closing. He says whichever he likes; check() accepts any of them and the captions follow the one
    he said. When the writer gives fewer than two usable hooks, the planned line (the script's hook and a closing) is the only option."""
    import json as _json
    from . import lang
    en = lang.english(piece)
    lo, hi = HOOK_WORDS
    field = ("the stories the world is talking about this week" if (piece.topic or {}).get("trend")
             else "money, personal finance and business stories for Indian households" if piece.channel == "sglearning"
             else "myths of the world and the reason behind them: mythology, history, mysteries and untold stories")
    live = ask is _ask_claude
    if panel is None and live:                                        # production: the panel is a second short request; tests pass their own or none
        panel = _ask_hooks
    pool = HOOK_POOL if panel else HOOKS
    brief = HOOK_BRIEF.format(field=field, tongue="plain Indian English (no Hindi words)" if en else "natural spoken Hinglish in Latin script",
                              n=pool, lo=lo, hi=hi, summary=_summary(piece))
    if live:                                                          # 24 Nov 2026: what last week's own videos taught (engine/postmortem.py)
        from . import postmortem
        learned = postmortem.lessons(piece.channel)
        if learned:
            brief += "\n\nWHAT LAST WEEK'S VIDEOS ON THIS CHANNEL TAUGHT (follow where it fits; never add a fact):\n" + "\n".join(f"- {x}" for x in learned)
    # founder, 19 Nov 2026 ("why only 1 option ... we decided for 5 minimum"): one reply rarely has five hooks of the right length (the
    # writer miscounts words), and a failed or cut-off reply left the planned line alone. Asked again, with the misses named, until five fit.
    good, strongest, prompt = [], None, brief
    for attempt in range(HOOK_TRIES):
        hooks, best = [], None
        try:
            if ask is _ask_claude:                                    # the bridge call's small allowance returns nothing for a list
                raw = _ask_hooks(prompt)
            else:
                raw = ask(prompt)
            data = _json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
            hooks = [spoken(str(x).strip(), en) for x in data.get("hooks", []) if str(x).strip()]
            best = int(data.get("strongest") or 0)
        except Exception as e:
            print(f"intro hooks, try {attempt + 1}: none from the writer ({type(e).__name__}: {secrets.scrub(str(e))[:100]})", flush=True)
        if strongest is None and best is not None and 0 <= best < len(hooks) and lo <= len(hooks[best].split()) <= hi:
            strongest = hooks[best]
        good += [h for h in hooks if lo <= len(h.split()) <= hi and h not in good]
        if len(good) >= pool or (attempt >= 1 and len(good) >= HOOKS):   # a full pool, or enough to send after a second request
            break
        missed = [f'"{h}" ({len(h.split())} words)' for h in hooks if not lo <= len(h.split()) <= hi][:5]
        prompt = (brief + f"\n\nYou already wrote these and they are kept, do not repeat them: {_json.dumps(good, ensure_ascii=False)}.\n"
                  + (f"These were rejected for their word count: {'; '.join(missed)}.\n" if missed else "")
                  + f"Write {max(HOOKS, pool - len(good))} MORE new hooks. Count every word of each hook before you answer: {lo} at least, {hi} at most.")
    if strongest in good:
        good.remove(strongest); good.insert(0, strongest)
    good = list(dict.fromkeys(good))
    scores = panel_scores(good, field, panel) if panel and len(good) > HOOKS else {}
    if scores:                                                        # the panel's five, best first; an unscored line goes last
        good.sort(key=lambda h: -scores.get(h, 0.0))
    out = [{"text": h, "question": h, "closing": "", "words": len(h.split()), **({"score": scores[h]} if h in scores else {})} for h in good][:HOOKS]
    if len(out) < 2:
        return [{"text": first["text"], "question": first["question"], "closing": first["closing"], "words": first["words"]}]
    return out

def prop_for(piece) -> str:
    if piece.channel == "arthvan":
        return MYTH_PROP
    blob = " ".join([str((piece.script or {}).get("title", "")), str((piece.script or {}).get("hook", "")),
                     str((piece.topic or {}).get("title", "")), str((piece.topic or {}).get("summary", ""))]).lower()
    for keys, prop in PROPS:
        if any(k in blob for k in keys):
            return prop
    return _pick(piece, NEUTRAL_PROPS, 5)


# Every Reel looks different (founder, 4 Nov 2026: "founder should change his clothes, position should move, walk or change background
# in every reel; all can't be the same"): the setting, outfit, pose and camera move rotate with the piece, so two days never repeat.
SETTINGS = {
    "sglearning": [
        "a bright modern Indian living room in the morning, clean background with depth (plant, bookshelf, softly blurred)",
        "a kitchen counter with a steel chai glass and a steaming kettle, warm morning light through the window",
        "a home study with a wooden desk, a desk lamp and a wall calendar, late-afternoon light",
        "the balcony of a city flat, railing and potted plants, soft overcast daylight, the street blurred below",
        "a bank branch waiting area, wooden benches and a counter blurred behind, clean light softened",
        "a quiet street outside a vegetable market, stalls and baskets blurred behind, golden evening light",
        "a metro station platform before the train, clean steel and glass, cool daylight",
    ],
    "arthvan": [
        "a study with a wooden bookshelf, old maps and a brass lamp, warm and calm, background softly blurred",
        "the stone corridor of an old temple, carved pillars receding, warm sunlight slanting in",
        "a museum gallery with a sandstone sculpture behind glass, dim gallery light, one spotlight",
        "the ramparts of a hill fort at dawn, mist in the valley, soft golden light",
        "a riverbank ghat at sunrise, steps and a temple spire behind, mist on the water",
        "an archaeological dig site with string grids and a tent, bright even daylight",
        "an old library reading room with tall shelves and a ladder, dust in a beam of light",
    ],
}
OUTFITS = ["a mustard kurta", "a white shirt with sleeves rolled and a dark waistcoat", "an olive green Nehru jacket over a cream shirt",
           "a maroon sweater over a white collar", "a black polo", "a rust-orange linen shirt", "a charcoal kurta with a white pocket square",
           "a teal half-sleeve shirt", "a cream Nehru jacket over a white shirt", "a brown corduroy jacket over a beige tee",
           "a plain white kurta", "a dark green polo", "a navy blazer over a white tee", "a light grey sweater over a maroon collar"]
POSES = ["walking four or five brisk steps toward the camera while already talking, like a TV news reporter on location, the camera tracking backward at the same pace, then slowing to a stop mid-frame, one hand sweeping toward the scene",
         "striding through the scene, turning sharply to the camera mid-step, leaning in, both hands moving",
         "standing right in the middle of the scene, leaning eagerly toward the lens, eyebrows high, one hand sweeping through the air",
         "pacing a few quick steps left and right in front of the camera, counting on his fingers, turning back to the lens",
         "walking and talking, then stopping suddenly and turning to face the camera on the key word, one open palm raised"]
# Delivery (founder, 7 Nov 2026: "my personality looks dull; it should be energetic like a news reporter, walking, talking in excitement"):
DELIVERY = ("Delivery: bubbling over with excitement like a TV news reporter who has just found an amazing story and cannot wait to share it: a warm, genuine "
            "smile and bright wide eyes, delighted and amazed, never angry; pitch jumps on the key word, a half-second pause before the number, a big grin on "
            "the reveal, open inviting gestures; no scowl, no frown, no glaring, no shouting at the viewer; never flat, never calm, never monotone")
CAMERAS = ["handheld tracking shot that walks backward with him, slight natural shake, medium shot to medium close-up",
           "a fast push-in from mid-shot to close-up on the first question, then handheld and steady",
           "handheld, a quick whip-pan to him mid-step, then following him in a medium close-up",
           "low angle, slightly below eye level, tracking him as he strides toward the lens",
           "orbiting a quarter-circle around him while he talks, handheld, medium close-up"]
BEATS = ["on the question, eyes wide and delighted, one open palm toward the lens; on the second line, lean in with a 'can you believe it' gesture and a grin; on \"{closing}\", a decisive wave that says follow me",
         "on the question, a delighted lift of the eyebrows and both hands thrown open; on the second line, a quick finger count, rising excitement; on \"{closing}\", a confident nod to the lens",
         "on the question, a quick step toward the camera and a raised open hand; on the second line, a secret-sharing lean and a half-whisper that turns loud; on \"{closing}\", a big grin and a hand sweeping toward the viewer",
         "on the question, an incredulous head shake and open palms; on the second line, a small beat of the open hand on each key word; on \"{closing}\", a wink-like nod and a hand beckoning the viewer in"]


ROTATION_STEP = 13     # prime and not a divisor of any list length here (4, 5, 6, 7, 10, 14): every list cycles through all its entries (7 Nov 2026: a step of 5 froze the lists of 5 and 10)


def _pick(piece, options: list, salt: int = 0):
    """A steady, different choice per piece: the day number and channel decide, so consecutive days never repeat an option."""
    n = piece.publish_day.toordinal() * ROTATION_STEP + salt + (0 if piece.channel == "sglearning" else len(options) // 2) + (0 if piece.kind == "short" else 4)
    return options[n % len(options)]


def prompt_for(piece, p: dict) -> str:
    """The avatar prompt in the founder's format: setting, lighting, body language in three beats, prop, camera, watermark; no captions.
    Setting, outfit, pose, camera and beats rotate per piece."""
    if STANDARD_PROMPT:
        return story_prompt(piece, p)
    short = piece.kind == "short"
    size = "9:16 vertical, 1080x1920" if short else "16:9 landscape, 1920x1080"
    handle = "@SGLearning" if piece.channel == "sglearning" else "@SGMythWorld"
    setting = p.get("setting") or setting_for(piece, p)
    outfit = _pick(piece, OUTFITS, 1)
    pose = _pick(piece, POSES, 2)
    camera = _pick(piece, CAMERAS, 3)
    beats = _pick(piece, BEATS, 4).format(closing=(p.get("closing") or CLOSING).rstrip("."))
    return (f"{size}, about 8 seconds, high-energy and cinematic, bright vivid colour. Setting: {setting}, colourful and lively, a shallow depth of field. "
            f"Lighting: bright high-key light, warm and punchy, crisp on the face, a gentle rim light on the hair; no dull or flat grey look. "
            f"SG [locked] {pose}, wearing {outfit}. Speaks from the first frame, mouth matched to the words, friendly eye contact with the lens. "
            f"{DELIVERY}. Body language in three beats: {beats}. "
            f"Prop: {prop_for(piece)}, held low at first and lifted toward the lens on the second line, then lowered. Camera: {camera}. {handle} watermark top right, white, bold, 80% opacity. No captions, no subtitles, "
            f"no other on-screen text. No laptop, tablet, monitor, TV or glowing blue screen anywhere in the frame; the only object in his hands or near him is the prop. "
            f"Export at {('1080x1920' if short else '1920x1080')}.")


STANDARD_PROMPT = True          # founder, 10 Nov 2026: "I want background like this in the prompt always, a moving background", both channels
# founder, 17 Nov 2026 (on the Jatayu prompt): "founder should be excited, energetic while presenting, not like sad or something".
# The 10 Nov wording ("calm, natural face ... no raised eyebrows ... measured, quiet intensity") made the avatar flat. The words below
# name no phrase of the line, because he now picks one of several lines.
FACE = ("Face and delivery: an excited, high-energy presenter breaking a big story, full of life, as if he cannot wait to tell you. "
        "Bright, wide-awake eyes, lively eyebrows that lift on the question, {base}. On the question his voice rises "
        "with excitement as he strides closer. On the last line {close}. Natural blinking, lively head movement. Never sad, gloomy, worried, "
        "tired, sleepy, flat or bored; never a frown, never a blank face. Voice: energetic, upbeat, punchy and clear, a brisk pace, rising "
        "on the question, with a quick beat before the last line")
# founder's clips, 10 Nov 2026: the automatic prompt put "a warm, assured smile" on a line about 50,000 people losing their savings and on
# a line about a killing. The tone follows the words now.
GRAVE = re.compile(r"\b(maar\w*|mara|mare|maut|hatya|khoon|qatl|katl|yudh|jung|shraap|shrap|qaid|kaid|jail|doob\w*|dooba|loot\w*|fraud|scam|ghotala|"
                   r"dhokha|thagi|crash|barbaad|tabah|bankrupt|diwaliya|nuksaan|nuksan|gawa(?!h)\w*|kho diya|jal\w*|bhasm|dead|death|kill\w*|died|lost)\b", re.I)
# founder, 11 Nov 2026: "founder sad face still coming": he is never sad, gloomy or worried on camera. A grim line gets a calm, composed,
# friendly face (no grin on it), every other line a warm smile.
TONE = {"warm": ("a big, bright, genuine smile", "a big confident smile, a quick nod and a point at the viewer"),
        "grave": ("an alert, bright, wide-awake face with a light, friendly smile", "a firm, energetic nod with bright, eager eyes")}


def tone_for(text: str) -> str:
    return "grave" if GRAVE.search(text or "") else "warm"


# an SG-MYTH-WORLD scene set in the past: the avatar tool once filled a Ramayan battle with European knights in plate armour (17 Nov clip)
ERA = ("If the scene shows the past of an Indian story, it is ancient India (a story from another country keeps that country's own dress and buildings): Indian people in dhotis, sarees and angavastram, warriors with bows, spears and "
       "bronze or leather armour, carved stone pillars, oil lamps; never European knights, plate armour, castles or anything medieval European")
# founder, 23 Nov 2026 (Sakshi Gopal clip, shot under a storm sky at dusk): "why founder is looking dull". The story's first picture can
# be dark; the clip he stands in never is, whatever the scene says.
BRIGHT = ("Time of day and light, overriding anything darker in the setting above: bright golden-hour sunlight or clear daylight, a blue or "
          "golden sky, warm saturated colours, his face and clothes fully lit; never night, dusk, storm clouds, lightning, fog, grey overcast, "
          "a dark or desaturated look")
# founder, 24 Nov 2026: "founder should be without tilak on face in prompt", then "No tilak only for sg learning only" (SG-MYTH keeps it)
FOREHEAD = "His forehead is clean and bare: no tilak, no bindi, no vermilion or sandal-paste mark, no dot or line of any colour on his face"
MOTION = ("The background is real and in motion behind him (as fits the place: waves, mist, leaves, flags, lamps flickering, people walking, traffic, "
          "light shifting); never a still, flat or heavily blurred backdrop")


def _scene_setting(piece) -> str:
    """The story's own first picture, as a place to stand in (the new-style Shorts describe a realistic view there); '' when it is not one."""
    from . import opening
    if not opening.is_trial(piece):
        return ""
    scenes = (piece.script or {}).get("scenes") or [{}]
    first = str((scenes[0].get("visual") or {}).get("prompt") or "").split("Correction after review:")[0]   # 26 Nov 2026: the review's note for the painter had leaked into his clip prompt
    scene = re.sub(r"(?i)\bphoto-?realistic\b[, ]*", "", first).strip().rstrip(".")
    return re.sub(r"(?i),?\s*no (text|people|logos?)\b[^,.]*", "", scene)


# places with screens or a blurred backdrop, as the older prompt asked for them: the standard prompt wants a clear place with life in it
MOVING_PLACES = {
    "a broker's office, a wall of green and red tickers softly blurred behind":
        "the street outside the Bombay Stock Exchange tower on Dalal Street in the morning, office-goers walking past, traffic and pigeons moving behind",
    "inside a bank branch, counters, a token display and a short queue softly blurred behind":
        "inside a busy bank branch, customers at the counters and a short queue moving behind, daylight through tall windows",
    "an open-plan office floor after hours, desks and monitors softly blurred behind":
        "the glass lobby of an office building at closing time, people with bags and ID cards walking out behind",
    "a bank branch waiting area, wooden benches and a counter blurred behind, clean light softened":
        "a bank branch waiting area, people on wooden benches and at the counter moving behind, clean daylight",
}


def _moving(setting: str) -> str:
    setting = MOVING_PLACES.get(setting, setting)
    return re.sub(r",? ?(softly |heavily )?blurred( behind| below)?", lambda m: " behind" if "behind" in m.group(0) else "", setting).replace("  ", " ").strip()


def _key_phrase(question: str) -> str:
    """The last few words of the opening line: where the look of intrigue lands."""
    words = re.sub(r"[?!.,]+$", "", question.strip()).split()
    return " ".join(words[-4:])


# founder, 11 Nov 2026: "I want blazers every time on SG Learning reels and traditional on SG-MYTH"
BLAZERS = ["a navy blazer over a white shirt, no tie", "a charcoal grey blazer over a light blue shirt", "a beige linen blazer over a white tee",
           "a dark green blazer over a cream shirt", "a white blazer over a white tee", "a maroon blazer over a black tee",
           "a light grey blazer over a navy polo", "a black blazer over a white shirt, top button open", "a tan blazer over a pale pink shirt",
           "a royal blue blazer over a white shirt"]
TRADITIONAL = ["a mustard kurta", "a cream silk kurta with a maroon Nehru jacket", "a white kurta with a saffron stole", "a deep blue kurta with a beige Nehru jacket",
               "an ivory bandhgala jacket", "a maroon kurta with a gold-bordered stole", "an olive green kurta", "a white kurta with a black Nehru jacket",
               "a rust-orange kurta with a cream stole", "a navy bandhgala jacket with a white pocket square"]


# founder, 27 Nov 2026: "can founder wear cloths as per background in SGMYTH world". SG-MYTH-WORLD now tells myths from every
# country, and a silk kurta in a space station or at an Egyptian dig looked out of place. He wears what a presenter would wear THERE:
# a traveller's or reporter's clothes for that place, never the dress of a god, priest, king or the people of the story (that would be
# a costume). An Indian temple, epic or festival keeps the traditional wear of 11 Nov 2026. First match wins.
PLACE_OUTFITS = [
    (r"space|astronaut|orbit|station|rocket|moon|chand\b|planet|galaxy", "a dark navy flight jacket over a plain white tee, like a science reporter at a space centre"),
    (r"egypt|pyramid|giza|pharaoh|sphinx|nile|misr|desert|registan|sahara|excavat|archaeolog|khudai",
     "a light khaki field shirt with the sleeves rolled, a sand-coloured cotton scarf and beige trousers, like a reporter at a desert dig"),
    (r"snow|himalaya|glacier|kedarnath|kailash|mountain|pahad|barf|arctic|viking|norse|iceland",
     "a dark quilted winter jacket with a woollen muffler, like a reporter in the cold mountains"),
    (r"sea\b|ocean|samundar|samudra|ship|jahaz|coast|island|beach|harbour|port|underwater|triangle",
     "a white linen shirt with the sleeves rolled and navy trousers, like a reporter on a harbour"),
    (r"forest|jungle|rainforest|amazon|safari|savanna|wildlife|animal|jaanwar|bird|ostrich|shuturmurg",
     "an olive green field jacket over a cream tee, like a wildlife reporter"),
    (r"china|great wall|japan|tokyo|kyoto|korea|samurai|pagoda|beijing", "a charcoal grey mandarin-collar jacket over a white shirt"),
    (r"greek|greece|rome|roman|athens|medusa|zeus|europe|england|london|paris|napoleon|france|castle|medieval",
     "a tan trench-style jacket over a white shirt, like a reporter on a European street"),
    (r"museum|library|laboratory|\blab\b|skeleton|fossil|brain|dimaag|hospital|science|vigyan|telescope",
     "a black blazer over a black round-neck tee, like a science presenter"),
]


def outfit_for(piece) -> str:
    if piece.channel == "sglearning":
        return _pick(piece, BLAZERS, 1)
    script = piece.script or {}
    scenes = script.get("scenes") or [{}]
    where = " ".join([str(script.get("title", "")), str((piece.topic or {}).get("title", "")), str((scenes[0].get("visual") or {}).get("prompt", ""))]).lower()
    for pattern, clothes in PLACE_OUTFITS:
        if re.search(pattern, where):
            return clothes
    return _pick(piece, TRADITIONAL, 1)


def story_prompt(piece, p: dict) -> str:
    """The avatar prompt, both channels, Shorts and longs (founder, 10 Nov 2026, after the Hanuman intro: "in prompt only we may set
    background", "always moving background", and a face that is not over-acted): he stands in a real, moving place that matches the
    subject, framed from the waist up with room above his head (the old clips were zoomed and cut), a calm presenter's face, empty hands,
    no watermark (the frame adds the badge) and a hard rule against the floating screen the avatar tool likes to draw."""
    short = piece.kind == "short"
    handle = "@SGLearning" if piece.channel == "sglearning" else "@SGMythWorld"
    size = "9:16 vertical, 1080x1920" if short else "16:9 landscape, 1920x1080"
    setting = _scene_setting(piece) or _moving(p.get("setting") or setting_for(piece, p))
    closing = (p.get("closing") or CLOSING).rstrip(".")
    base, close = TONE[tone_for(p.get("text") or p.get("question") or "")]
    face = FACE.format(base=base, close=close)
    era = f" {ERA}." if piece.channel == "arthvan" else ""
    forehead = f" {FOREHEAD}." if piece.channel == "sglearning" else ""     # founder, 24 Nov 2026: "No tilak only for sg learning only"
    return (f"{size}, about 8 seconds, photorealistic and cinematic, bright vivid colour. "
            f"Setting: {setting}. {BRIGHT}. {MOTION}.{era} "
            "Movement and framing: like a TV news reporter on location, he walks toward the camera while he speaks: he starts three or four "
            "steps back, seen from the knees up, walks steadily and confidently toward the lens, and stops at a medium shot from the waist up "
            "for the last words. His whole head and both shoulders stay inside the frame the whole time, with clear space above his hair and "
            "on both sides; do not crop the top of his head. "
            "Lighting: warm key light on the face, a soft rim light on the hair, matched to the scene; flattering, no harsh shadows, no dull or flat grey look. "
            f"SG [locked] walking tall and lively, shoulders open, energetic and confident, wearing {outfit_for(piece)}.{forehead} Speaks from the first frame, mouth matched "
            f"to the words, steady eye contact with the lens. {face}. "
            "Hands: energetic, natural gestures at chest height: a quick point toward the scene behind him on the question and an open palm "
            "toward the viewer on the last line; never limp, never hanging still by his sides. "
            "Camera: eye level, steady, holding its place as he walks up to it (a very slight slow push-in at most), slight handheld feel. "
            f"Empty hands, no prop. {handle} watermark in the top right corner, white, bold, 80% opacity. No captions, no subtitles, no other on-screen text. "
            "No hologram, no floating screen, no graph, no chart, no laptop, tablet, monitor, TV or glowing blue panel anywhere in the frame. "
            f"Export at {('1080x1920' if short else '1920x1080')}.")


def earliest_slot_utc(piece) -> datetime:
    """The first time the piece goes out anywhere: a Short's Instagram slot comes before its YouTube time."""
    yt = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
    if piece.kind != "short":
        return yt
    ig = slots.utc_for(piece.publish_day, CHANNELS[piece.channel].ig_slot_ist)
    return min(yt, ig)


def deadline_utc(piece) -> datetime:
    return earliest_slot_utc(piece) - timedelta(hours=DEADLINE_HOURS)


PLAIN_MINUTES = 60                          # this long before its first slot a video goes out without his opening


def plain_utc(piece) -> datetime:
    """When a video stops waiting for the founder's opening clip (founder, 28 Nov 2026: "If founder video not received then post
    videos without it"). With videos made a day ahead and longs the same morning, a missing clip would otherwise leave the day empty.
    This replaces "never the plain version" of 5 Nov 2026."""
    return earliest_slot_utc(piece) - timedelta(minutes=PLAIN_MINUTES)


def _wat(dt: datetime) -> str:
    return (dt + timedelta(hours=1)).strftime("%a %d %b %H:%M WAT")


def thumb_prompt(piece) -> str:
    """The long video's thumbnail prompt for the founder (5 Nov 2026: never the founder on the poster): the subject, the place or
    object the script is about, and two short text lines from the title, 1280x720."""
    from . import lang
    script = piece.script or {}
    title = re.sub(r"[*_]", "", script.get("title", "")).split("\n")[0].strip()
    title = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", title).strip(" :?!")
    summary = (script.get("captions") or {}).get("youtube", {}).get("description", "") or script.get("hook", "")
    place = _place_name(script) if piece.channel == "arthvan" else ""
    scene = (f"the real place, {place}, photoreal, at golden hour, with the one object or detail the video is about in sharp focus" if place
             else "the one everyday object or scene the video is about (a bill, a passbook, a phone screen, a shop, a home), photoreal, "
                  "dramatic side light")
    from . import postmortem
    look = postmortem.thumbnail_look(piece.channel)                    # 24 Nov 2026: what this week's viral thumbnails have in common
    look = f" Follow the look of this week's most-viewed thumbnails in this subject: {look} (Still no presenter and no other creator's picture.)" if look else ""
    return (f"🖼 Thumbnail for {piece.id} (16:9, 1280x720, no presenter)\nVideo summary: {summary[:300]}\n\nPrompt:\n"
            f"1280x720 YouTube thumbnail, photoreal, no people. Main image: {scene}. One small inset that shows the proof or the twist. "
            f"Bold {'English' if lang.english(piece) else 'Hindi-English'} text on the left in large white letters with a black outline, two short lines taken from: \"{title}\", "
            f"the key word in red or yellow. High contrast, clean composition. No other text, no watermark.{look}\n\n"
            f"Send it as a PHOTO with the caption:\nthumb {piece.id}")


def request_text(piece, p: dict) -> str:
    title = (piece.script or {}).get("title", "").replace("*", "")
    kind = "Short" if piece.kind == "short" else "long video"
    opts = p.get("options") or [p]
    if len(opts) > 1:                                                 # founder, 17 Nov 2026: 2-3 lines to choose from
        scored = any(o.get("score") for o in opts)                    # 24 Nov 2026: the five are the best of twelve, rated by three simulated viewers
        say = ("Say ONE of these, whichever you like (each 20-23 words, ~10 s; "
               + ("the best five of twelve, scored out of 10 by a panel of three simulated viewers; ⭐ = their top pick):\n" if scored else "⭐ = the writer's pick):\n")
               + "\n".join(f"{k}. {'⭐ ' if k == 1 else ''}\"{o['text']}\"" + (f" [{o['score']}]" if o.get("score") else "") for k, o in enumerate(opts, 1)))
    else:
        say = f"Say exactly ({p['words']} words, ~10 s):\n\"{p['text']}\""
    # 19 Nov 2026: with five hooks a long video's request ran to 4,750 characters and Telegram cut it at 4,000, so the thumbnail prompt
    # arrived half-written. The caption and deadline now come before the prompt, and the thumbnail goes as its own message.
    return (f"🎬 Intro for {piece.id} ({kind}: {title})\n\n{say}\n\n"
            f"Send the clip as a FILE (paperclip → File) with the caption:\nintro {piece.id}\n\nBy {_wat(deadline_utc(piece))}. If it has "
            f"not come by {_wat(plain_utc(piece))}, the video goes out without your opening.\n\nPrompt:\n{p['prompt']}")


TELEGRAM_ROOM = 3900                        # Telegram cuts a message at 4,096 characters; engine/telegram.py sends 4,000


def request_messages(piece, p: dict) -> list:
    """What the founder is sent, each item its own Telegram message: the clip request (split before the prompt if it would be cut),
    and for a long video the thumbnail prompt on its own (founder, 19 Nov 2026: "separate thumbnail ... a separate message")."""
    text = request_text(piece, p)
    out = [text]
    if len(text) > TELEGRAM_ROOM:
        head, _, prompt = text.partition("\n\nPrompt:\n")
        out = [head, f"🎬 Prompt for {piece.id}:\n{prompt}"]
    if piece.kind == "long":
        out.append(thumb_prompt(piece))
    return out


def pending_lines(root: Path, now: datetime | None = None) -> list:
    """For the morning summary and the evening card (founder, 6 Nov 2026: "are you going to remind me?"): every piece still waiting
    for its clip, soonest first, with its deadline in WAT; empty when nothing is pending."""
    now = now or datetime.now(timezone.utc)
    rows = []
    for p in waiting(root) + scheduled(root, now):
        if _usable_clip(root, p):
            continue                                               # the clip is in: the sweep does the rest
        kind = "Short" if p.kind == "short" else "long"
        need = "clip" + (" + thumbnail" if p.kind == "long" and not thumb_path(root, p).exists() else "")
        late = " OVERDUE" if now >= deadline_utc(p) else ""
        rows.append((deadline_utc(p), f"  {p.id} ({kind}): {need}, by {_wat(deadline_utc(p))}{late}"))
    if not rows:
        return []
    return [f"🎬 Intro clips pending: {len(rows)}"] + [r for _d, r in sorted(rows)]


def clip_path(root: Path, piece) -> Path:
    return Path(root) / INBOX / f"{piece.id}.mp4"


# ---------- the clip ----------
def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out or 0)


def speech_segments(path: Path, total: float | None = None) -> list:
    """[(start, end)] of speech, from the silences ffmpeg hears; the whole clip when nothing can be told."""
    total = total or duration(path)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_S}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", r.stderr)]
    silences = sorted(zip(starts, ends + [total] * (len(starts) - len(ends))))
    segs, t = [], 0.0
    for s, e in silences:
        if s - t > 0.15:
            segs.append((round(t, 3), round(s, 3)))
        t = e
    if total - t > 0.15:
        segs.append((round(t, 3), round(total, 3)))
    return segs or [(0.0, total)]


class TranscriptionDown(Exception):
    """The clip could not be heard at all (Gemini down or out of credit, 6 Nov 2026): not the clip's fault, so never a rejection."""


def check(clip: Path, p: dict, transcribe=None, seconds: float | None = None) -> list:
    """Empty = usable. Reasons: wrong length, missing words (the founder's own transcription check), no closing line."""
    from . import inbox
    reasons = []
    secs = duration(clip) if seconds is None else seconds
    if not MIN_S <= secs <= MAX_S:
        reasons.append(f"the clip runs {secs:.1f} s; it should be 6-12 s")
    try:
        heard = (transcribe or inbox.transcribe)(clip)
    except Exception as e:
        raise TranscriptionDown(f"transcription failed: {type(e).__name__}: {secrets.scrub(str(e))[:120]}") from e
    best = max(p.get("options") or [p], key=lambda o: recall(o["text"], heard))      # the line he chose: the one heard best
    if best.get("text") != p.get("text"):                              # the captions and the hook line follow what he said
        p.update({k: best[k] for k in ("text", "question", "closing", "words") if k in best})
    sim = recall(p["text"], heard)                                     # the script's words heard; extra words of his are fine
    if sim < inbox.SIMILARITY_MIN:
        reasons.append(f"missing words (only {sim:.0%} of the script heard): \"{heard[:120]}\"")
    if "closing" in p and not p["closing"]:                            # a hook written to the founder's brief has no fixed closing
        return reasons
    closing = p.get("closing") or CLOSING
    if heard_share(closing, heard) < 0.5 and "samajh" not in heard.lower() and "samjh" not in heard.lower():
        reasons.append(f"the closing line \"{closing}\" was not heard")
    return reasons


def _digits_spoken(text: str) -> str:
    """Numbers the transcriber wrote as digits ("50,000", "50000") become the words he said ("pachaas hazaar")."""
    return re.sub(r"\b\d[\d,]*\b", lambda m: spell_number(int(m.group(0).replace(",", ""))) if m.group(0).replace(",", "").isdigit() else m.group(0), text)


def heard_share(line: str, heard: str, close: float = 0.72) -> float:
    """How much of one short line was heard, forgiving the spellings a transcriber gives Hinglish (logon/logo, saath/sath, hazaar/hajar)
    and numbers written as digits. 10 Nov 2026: a correct clip was turned down because its last line came back spelled differently."""
    from difflib import SequenceMatcher
    from . import inbox
    want = inbox._tokens(_digits_spoken(line))
    got = set(inbox._tokens(_digits_spoken(heard)))
    if not want:
        return 0.0
    hit = sum(1 for w in want if w in got or any(SequenceMatcher(None, w, g).ratio() >= close for g in got))
    return hit / len(want)


def recall(script: str, heard: str) -> float:
    """How much of the script was heard (4 Nov 2026: Jaccard punished a clip that said the script plus a bridge line the plan lacked)."""
    from . import inbox
    want, got = set(inbox._tokens(script)), set(inbox._tokens(heard))
    return len(want & got) / len(want) if want else 0.0


def _phrases(text: str) -> list:
    """The body's phrase split, with a one-word tail ("hai?") joined to the phrase before it: never a caption of its own."""
    out = []
    for ph in captions._phrases(text.strip()):
        if out and len(ph.split()) == 1:
            out[-1] = f"{out[-1]} {ph}"
        else:
            out.append(ph)
    return out


def cues_for(text: str, segments: list, total: float) -> list:
    """Captions on the spoken phrases. One phrase per speech segment when the counts match; otherwise the phrases are dealt to the
    segments in order by their share of syllables against each segment's share of speech time (4 Nov 2026: the bridge segment once
    showed "hai?" on its own). Each caption holds until the next begins, the last until the clip ends."""
    phrases = _phrases(text)
    if not phrases or not segments:
        return []
    weights = [max(1, sum(captions.syllables(w) for w in ph.split())) for ph in phrases]
    if len(phrases) == len(segments):
        groups = [[i] for i in range(len(phrases))]
    else:                                                          # each phrase goes to the segment whose share of the speech time holds the
        speech = sum(e - s for s, e in segments) or 1.0            # phrase's share of the syllables (its midpoint), never moving backwards
        ends, acc = [], 0.0
        for s, e in segments:
            acc += (e - s) / speech
            ends.append(acc)
        groups, k, cum, total_w = [[] for _ in segments], 0, 0.0, float(sum(weights))
        for i, w in enumerate(weights):
            mid = (cum + w / 2) / total_w
            cum += w
            while k < len(segments) - 1 and mid > ends[k]:
                k += 1
            groups[k].append(i)
        last = len(phrases) - 1                                    # the closing line is always on the last segment, the question on the first
        if last not in groups[-1]:
            for g in groups:
                if last in g:
                    g.remove(last)
            groups[-1].append(last)
        if 0 not in groups[0]:
            for g in groups:
                if 0 in g:
                    g.remove(0)
            groups[0].insert(0, 0)
    cues = []
    for k, (seg, idx) in enumerate(zip(segments, groups)):
        if not idx:
            continue
        s0 = max(0.0, seg[0] - 0.05)
        seg_end = segments[k + 1][0] if k + 1 < len(segments) else total
        inner = seg[1] - seg[0]
        w_sum = sum(weights[i] for i in idx)
        t = s0
        for n, i in enumerate(idx):
            if n == len(idx) - 1:
                e = seg_end
            else:
                e = round(t + inner * weights[i] / w_sum, 3)
            cues.append((round(t, 3), round(e, 3), phrases[i]))
            t = e
    return cues


def _run(args: list) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def _norm_words(text: str) -> list:
    return re.findall(r"[a-z0-9]+", str(text).lower())


def body_cut(piece, out_dir: Path) -> float:
    """Where the body starts after the founder's intro. A Short: scene 2 (scene 1 is the hook). A long: right after the hook sentence,
    read from the caption timings, since its first scene carries the set-up too (4 Nov 2026, the Tanjore long: cutting the whole
    22-second scene made the video "start from between"). When the hook cannot be placed, a long starts from 0 (the hook is heard twice)."""
    if piece.kind == "short":
        return piece.timings[1] if len(piece.timings) > 1 else 0.0
    hook = _norm_words((piece.script or {}).get("hook", ""))
    ass = Path(out_dir) / "captions.ass"
    if not hook or not ass.exists():
        return 0.0
    heard = []
    for line in ass.read_text(errors="replace").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue
        heard += _norm_words(parts[9])
        if len(heard) >= len(hook):
            if heard[:len(hook)] == hook:
                h, m, sec = parts[2].split(":")
                return round(int(h) * 3600 + int(m) * 60 + float(sec), 3)
            return 0.0
    return 0.0


def compose(piece, clip: Path, out_dir: Path, size: tuple | None = None) -> Path:
    """The founder's clip in the piece's own frame, then the body from scene 2, a straight cut. Replaces out/<id>/reel.mp4 (long.mp4),
    keeps the plain file as reel-plain.mp4, refreshes story.mp4 and the Instagram cover (his face with the title band)."""
    from . import assemble, cards, layers, music, storyframe
    out_dir = Path(out_dir)
    p = (piece.topic or {}).get("intro") or plan(piece, ask=lambda _p: "")
    short = piece.kind == "short"
    size = size or VIDEO["short" if short else "long"]
    w, h = size
    from . import opening as _opening
    source_clip = clip
    rate = _opening.speed(piece)
    if rate > 1.001:                                                # the founder speaks at the narration's pace: picture and sound together, lips in step
        fast = out_dir / "intro-fast.mp4"
        out_dir.mkdir(parents=True, exist_ok=True)
        _run(["-i", str(clip), "-filter_complex", f"[0:v]setpts=PTS/{rate:.3f}[v];[0:a]atempo={rate:.3f}[a]", "-map", "[v]", "-map", "[a]",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k", str(fast)])
        clip = fast
    full = duration(clip)
    segments = speech_segments(clip, full)
    secs = round(min(full, segments[-1][1] + TAIL_S), 3)         # the silent tail after the last word is cut; the body starts at once
    band_h = int(h * storyframe.TOP)
    title_png = out_dir / "title.png"
    if not title_png.exists():
        title = (piece.script or {}).get("title") or (piece.script or {}).get("hook", "")
        cards.render("storytitle", {"title_html": storyframe.title_html(title), **storyframe.brand(piece.channel, piece),
                                    "pad": storyframe.TITLE_PAD_SHORT if short else 60, "strip": "none" if short else "flex"}, title_png, (w, band_h))
    shade = None
    if short:
        shade = out_dir / "shade.png"
        if not shade.exists():
            cards.render("storyshade", {}, shade, (w, storyframe.SHADE_H + storyframe.LIFT))
    from . import cutout, opening
    full = opening.is_trial(piece)                                  # the new style (10 Nov 2026): full screen, no band, no centre watermark
    geo = storyframe.geometry(size, short, full)
    bottom_y = geo["cap_y"]
    if full and not short:                                          # a full-screen long: captions on a shade, as the body has them
        shade = out_dir / "shade.png"
        if not shade.exists():
            cards.render("storyshade", {}, shade, geo["shade"])
    keyword = (re.search(r"\*(.+?)\*", (piece.script or {}).get("title", "")) or [None, ""])[1]
    overlays = []
    for k, (s, e, text) in enumerate(cues_for(p["text"], segments, secs)):
        png = out_dir / "cues" / f"intro-{k:02d}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        if short or full:
            cards.render("storycap2", {"text_html": storyframe.caption_html(text, keyword)}, png, geo["cap"])
        else:
            cards.render("storycap", {"text": text}, png, (w, band_h))
        overlays.append((png, 0, bottom_y, s, e))
    if full and short:                                              # the hook, big, over the first two seconds (a long's wide frame has his face there)
        hook_png = cards.render("hookline", {"title_html": storyframe.title_html((piece.script or {}).get("title") or p.get("question", ""))},
                                out_dir / "hookline.png", (w, HOOK_H))
        # 10 Nov 2026: at the top it covered his forehead (his clip fills the screen now); it sits on his chest, just above the captions
        overlays.append((hook_png, 0, geo["cap_y"] - HOOK_H + 20, 0.0, min(2.4, secs)))
    background = out_dir / storyframe.INTRO_BG
    if full and short and opening.cutout_on() and background.exists() and cutout.available():
        # the founder cut out of his clip, the story's first pictures moving behind him (they already carry the badge and the AI tag)
        mask = cutout.mask_video(clip, secs, out_dir / "intro-mask.mp4", fps=VIDEO["fps"])
        video = cutout.over(background, clip, mask, secs, size, out_dir / "intro-video.mp4",
                            overlays=[(shade, 0, h - storyframe.SHADE_H - storyframe.LIFT), *overlays], fps=VIDEO["fps"])
        mask.unlink(missing_ok=True)
    elif full:                                                      # no cut-out tool or no pictures: his clip as recorded, full screen, not zoomed
        video = storyframe.scene(clip, secs, size, out_dir / "intro-video.mp4", storyframe.blank_png(out_dir / "blank.png", w), overlays,
                                 logo_png=storyframe.logo(piece.channel), punch=False, shade_png=shade, full=True,
                                 shade_y=geo["shade_y"], top=geo["top"], side=geo["side"])
        arm = opening.picture_first(piece)
        if arm is not None:
            piece.ids["open_test"] = "picture" if arm and short and background.exists() else "founder"
        if piece.ids.get("open_test") == "picture":
            video = picture_open(video, background, overlays, size, out_dir / "intro-video-pic.mp4", opening.PICTURE_S)
    else:
        if short:                                                   # the first 10 seconds carry graphics too (founder, 4 Nov 2026)
            n = len((piece.script or {}).get("scenes") or []) + 1
            overlays += layers.scene_overlays(p["text"], 0, n, size, out_dir / "layers", top=band_h, side=storyframe.SAFE_SIDE,
                                              chart_y=band_h + 230, dur=secs)
        video = storyframe.scene(clip, secs, size, out_dir / "intro-video.mp4", title_png, overlays, logo_png=storyframe.logo(piece.channel),
                                 watermark_png=storyframe.logo(piece.channel, 600), punch=False, shade_png=shade)
    # audio in separate passes: loudnorm buffers about 3 s, and a mixer that stops at the first input's end lost the last line (4 Nov 2026)
    voice = out_dir / "intro-voice.wav"
    _run(["-t", f"{secs:.3f}", "-i", str(clip), "-vn", "-af", f"aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={VOICE_LUFS}:TP=-1.5:LRA=11,aresample=48000",
          "-c:a", "pcm_s16le", str(voice)])
    bed = out_dir / "intro-music.wav"
    _run(["-i", str(music.bed("light", secs + 5)), "-af", f"aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={MUSIC_LUFS}:TP=-6:LRA=7,"
          f"aresample=48000,atrim=0:{secs:.3f}", "-c:a", "pcm_s16le", str(bed)])
    mixed = out_dir / "intro-audio.wav"
    _run(["-i", str(voice), "-i", str(bed), "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[a]",
          "-c:a", "pcm_s16le", str(mixed)])
    if abs(duration(mixed) - secs) > 0.3:
        raise RuntimeError(f"intro audio is {duration(mixed):.2f} s for a {secs:.2f} s clip")
    part_a = out_dir / "intro-part.mp4"
    _run(["-i", str(video), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(part_a)])
    plain = out_dir / ("reel.mp4" if short else "long.mp4")
    keep = out_dir / ("reel-plain.mp4" if short else "long-plain.mp4")
    if not keep.exists():
        shutil.copy2(plain, keep)
    cut = body_cut(piece, out_dir)
    part_b = out_dir / "intro-body.mp4"
    _run(["-ss", f"{cut:.3f}", "-i", str(keep), "-vf", f"scale={w}:{h},setsar=1,fps={VIDEO['fps']},format=yuv420p",
          "-af", "aresample=48000,aformat=channel_layouts=stereo", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", str(part_b)])
    va = duration(part_a)
    _run(["-i", str(part_a), "-i", str(part_b), "-filter_complex",
          f"[0:v]setsar=1[v0];[1:v]setsar=1[v1];[0:a]atrim=0:{va:.3f},asetpts=PTS-STARTPTS[a0];[v0][a0][v1][1:a]concat=n=2:v=1:a=1[v][a]",
          "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
          "-movflags", "+faststart", str(plain)])
    part_b.unlink(missing_ok=True)                                  # an intermediate the size of the whole video: never kept (a 114 MB one sank run 10's push)
    if short:
        assemble.story_copy(plain, out_dir / "story.mp4")
    from .config import playbook
    if not (playbook(piece.id) and (out_dir / "cover.jpg").exists()):   # a playbook Short keeps its question cover (founder, 30 Nov 2026: "Yes covers")
        _run(["-ss", "1.0", "-i", str(plain), "-frames:v", "1", "-q:v", "2", str(out_dir / "cover.jpg")])
    founder_thumb = out_dir.parent.parent / "inbox" / "thumb" / f"{piece.id}.jpg"
    if founder_thumb.exists():                                      # the founder's own thumbnail goes up with the upload (longs, 4 Nov 2026)
        shutil.copy2(founder_thumb, out_dir / "thumb.jpg")
    piece.ids["intro"] = {"clip": str(Path(source_clip).name), "seconds": round(secs, 2), "clip_seconds": round(full, 2),
                          "composed": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return plain


def picture_open(video: Path, background: Path, overlays: list, size: tuple, out: Path, seconds: float) -> Path:
    """The same opening with the story's first picture over its first `seconds`: the picture (moving, with its badge) carries the
    hook line and the captions that were on him, his voice runs underneath untouched, then the cut to him. Same length, no silence."""
    w, h = size
    early = [o for o in overlays if o[3] < seconds]
    inputs = ["-i", str(video), "-i", str(background)]
    chain = f"[1:v]trim=0:{seconds:.3f},setpts=PTS-STARTPTS,scale={w}:{h},setsar=1,fps={VIDEO['fps']}[b0]"
    for k, (png, x, y, s, e) in enumerate(early):
        inputs += ["-loop", "1", "-t", f"{seconds:.3f}", "-i", str(png)]
        chain += f";[b{k}][{k + 2}:v]overlay={x}:{y}:enable='between(t,{s:.3f},{e:.3f})'[b{k + 1}]"
    chain += f";[0:v][b{len(early)}]overlay=0:0:eof_action=pass[v]"
    _run([*inputs, "-filter_complex", chain, "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)])
    return out


# ---------- the wait, the collection, the sweep ----------
def request(piece, root: Path, notify, ask=_ask_claude, now: datetime | None = None) -> dict:
    """Plans the intro once and sends it to the founder once; returns the plan."""
    if not (piece.topic or {}).get("intro"):
        piece.topic["intro"] = plan(piece, ask)
    if not piece.ids.get("intro_sent"):
        [notify(m) for m in request_messages(piece, piece.topic["intro"])]
        piece.ids["intro_sent"] = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    return piece.topic["intro"]


def resend(piece_id: str, root: Path, notify, ask=_ask_claude, now: datetime | None = None) -> str:
    """Plans the intro of a waiting piece afresh and sends the request again (founder, 17 Nov 2026: "send revised prompt ... on
    telegram now", after the hook brief and the walking-reporter delivery). A piece whose clip is already merged is left alone."""
    piece = pieces.load(piece_id, root)
    if piece is None or piece.status != "intro-wait":
        return "not waiting for an intro; nothing sent"
    if piece.ids.get("intro"):
        return "its clip is already merged; nothing sent"
    piece.topic.pop("intro", None)
    for k in ("intro_sent", "intro_rejected", "intro_rejected_why", "intro_checked", "intro_unheard"):
        piece.ids.pop(k, None)
    p = request(piece, root, notify, ask, now)
    pieces.save(piece, root)
    return f"sent again with {len(p.get('options') or [])} line(s) to choose from"


def before_upload(piece, root: Path, out_dir: Path, notify=None, now: datetime | None = None, transcribe=None, compose_fn=None, ask=_ask_claude) -> str:
    """What to do with a finished piece: "compose" (his clip is in and checked: composed in place), "wait" (asked, before the deadline),
    or "plain" (deadline passed, or a bad clip past the deadline)."""
    now = now or datetime.now(timezone.utc)
    notify = notify or (lambda t: None)
    clip = clip_path(root, piece)
    if _usable_clip(root, piece):
        if not (piece.topic or {}).get("intro"):
            piece.topic["intro"] = plan(piece, ask)
        # a clip the redo already checked is not checked again after the 25-minute rebuild: the transcription varies between calls,
        # and a second verdict threw away a rebuilt long (6 Nov 2026, Nalanda)
        try:
            problems = [] if piece.ids.get("intro_checked") == _sha(clip) else check(clip, piece.topic["intro"], transcribe)
        except TranscriptionDown as e:
            from . import config as _c
            if not _c.INTRO_WAIT:                                    # nothing waits any more (1 Dec 2026): his clip goes in unchecked
                problems = []                                        # rather than the video going out without it
            elif piece.ids.get("intro_unheard") != _sha(clip):
                piece.ids["intro_unheard"] = _sha(clip)
                notify(f"⏳ {piece.id}: your clip is in but could not be checked yet ({e}); it is tried again at the next poll.")
            if _c.INTRO_WAIT:
                return "wait"
        if not problems:
            piece.ids["intro_checked"] = _sha(clip)
            (compose_fn or compose)(piece, clip, out_dir)
            piece.ids.setdefault("intro", {"clip": clip.name, "composed": now.isoformat(timespec="seconds")})
            return "compose"
        piece.ids["intro_rejected"] = _sha(clip)
        piece.ids["intro_rejected_why"] = "; ".join(problems)
        notify(f"🎬 {piece.id}: the intro clip was not used: " + "; ".join(problems) + f". Send a new one with the caption intro {piece.id}.")
    from . import config
    if now >= plain_utc(piece) or not config.INTRO_WAIT:                     # founder, 28 Nov 2026: it goes out without his opening;
        piece.ids["intro_skipped"] = now.isoformat(timespec="seconds")       # 1 Dec 2026 ('do not wait for founder clip'): at once, nothing is asked
        return "plain"
    if now >= deadline_utc(piece) and not piece.ids.get("intro_overdue"):
        piece.ids["intro_overdue"] = now.isoformat(timespec="seconds")
        notify(f"🚨 {piece.id}: no opening clip yet and the slot is {_wat(slots.publish_at(piece.channel, piece.kind, piece.publish_day))}. "
               f"Send it with the caption intro {piece.id} by {_wat(plain_utc(piece))}; after that the video goes out without your opening.")
    request(piece, root, notify, ask, now)
    return "wait"


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:16]


def collect(piece, deps, root: Path, now: datetime | None = None, notify=None, transcribe=None, compose_fn=None, find=None) -> tuple:
    """One waiting piece: ("uploaded-intro" | "uploaded-plain" | "waiting" | "rejected" | "rebuilt-<status>", piece). A piece whose plain
    video is not on this machine (a long: out/**/long.mp4 is never in git) is rebuilt by the pipeline from the voice and picture caches,
    which compose and upload at its end."""
    from . import pipeline, youtube
    now = now or datetime.now(timezone.utc)
    notify = notify or (lambda t: None)
    out_dir = Path(root) / "out" / piece.id
    video = out_dir / ("reel.mp4" if piece.kind == "short" else "long.mp4")
    thumb = out_dir / "thumb.jpg"
    from . import config
    if not _usable_clip(root, piece) and now < plain_utc(piece) and config.INTRO_WAIT:      # INTRO_WAIT off: a piece already waiting goes up plain now
        if now >= deadline_utc(piece) and not piece.ids.get("intro_overdue"):
            before_upload(piece, root, out_dir, notify, now, transcribe, compose_fn)      # the one overdue reminder
            pieces.save(piece, root)
        return "waiting", piece
    if not video.exists():
        old = piece.ids.get("yt_id")
        found = (find or (lambda pc: existing_upload(pc, youtube.access_token(pc.channel), after=_last_change(pc))))(piece)
        if found and found != old:                                 # an earlier run already re-made and uploaded it, then its git push failed
            piece.ids["yt_id"], piece.ids["yt_id_replaced"] = found, old      # (4 Nov 2026, the Tanjore long): adopt it, no second 35-minute build
            piece.ids.setdefault("intro", {"clip": clip_path(root, piece).name, "adopted": now.isoformat(timespec="seconds")})
            pieces.save(pieces.transition(piece, "uploaded", f"intro merged; adopted the upload {found} an earlier run made"), root)
            try:                                                   # the superseded copies go, or the slot would publish twice (4 Nov 2026)
                token = youtube.access_token(piece.channel)
                gone = [old] if old and youtube.delete(token, old) else []
                gone += remove_duplicates(piece, found, token_for=lambda ch: token)
                piece.ids["yt_duplicates_removed"] = sorted(set(piece.ids.get("yt_duplicates_removed", []) + gone))
                pieces.save(piece, root)
            except Exception as e:
                gone = []
                notify(f"🎬 {piece.id}: the earlier upload(s) could not be removed ({secrets.scrub(str(e))[:120]}).")
            notify(f"🎬 {piece.id}: your intro is merged; the piece keeps the re-scheduled upload (YouTube {found})"
                   + (f"; removed {', '.join(gone)}." if gone else "."))
            return "adopted-intro", piece
        # 10 Nov 2026: a kept reel-plain.mp4 / long-plain.mp4 from the earlier build would be joined to the intro in place of the new body
        (out_dir / ("reel-plain.mp4" if piece.kind == "short" else "long-plain.mp4")).unlink(missing_ok=True)
        piece.status = "drawn"                                     # script, facts and timings stay; voice and pictures come from the caches
        pieces.save(piece, root)
        piece = pipeline.make(piece, deps, root)
        if piece.status == "uploaded" and old and piece.ids.get("yt_id") != old:
            try:
                youtube.delete(youtube.access_token(piece.channel), old)
                piece.ids["yt_id_replaced"] = old
                pieces.save(piece, root)
            except Exception as e:
                notify(f"🎬 {piece.id}: re-uploaded, but the earlier upload {old} could not be removed ({secrets.scrub(str(e))[:120]}).")
        if piece.status == "uploaded" and not getattr(find, "test_only", False):
            try:                                                   # stray private copies of the same slot (4 Nov 2026) go too
                gone = remove_duplicates(piece, piece.ids["yt_id"])
                if gone:
                    pieces.save(piece, root)
                    notify(f"🎬 {piece.id}: {len(gone)} duplicate scheduled upload(s) removed: {', '.join(gone)}.")
            except Exception as e:
                notify(f"🎬 {piece.id}: duplicate uploads could not be checked ({secrets.scrub(str(e))[:120]}).")
        return f"rebuilt-{piece.status}", piece
    action = before_upload(piece, root, out_dir, notify, now, transcribe, compose_fn)
    if action == "wait":
        pieces.save(piece, root)
        return "rejected" if piece.ids.get("intro_rejected") else "waiting", piece
    pipeline.finish_upload(piece, deps, root, video, thumb, out_dir)
    _drop_other_copies(piece, root, notify)
    notify(f"🎬 {piece.id}: " + ("your intro is merged and the piece is scheduled for its slot." if action == "compose"
                               else "no opening clip came in time, so it is scheduled for its slot without your opening."))
    return ("uploaded-intro" if action == "compose" else "uploaded-plain"), piece


def audit_channels(root: Path, call=None, token_for=None, out=print) -> dict:
    """Every private or scheduled video on both channels against what the repo recorded (6 Nov 2026: YouTube Studio showed several different
    videos for one day). Prints one line per video, grouped by publish day; videos no piece recorded are marked NOT IN REPO.
    Read-only."""
    from . import youtube
    call = call or youtube.call
    token_for = token_for or (lambda ch: youtube.access_token(ch))
    known = {}
    for p in pieces.list_all(root):
        for k in ("yt_id", "yt_id_replaced"):
            if p.ids.get(k):
                known[p.ids[k]] = p.id
        for v in p.ids.get("yt_duplicates_removed", []) or []:
            known[v] = p.id + " (removed copy)"
    try:
        from . import orphans
        for m in orphans.load_plan():
            known.setdefault(m["video"], f"moved to {m['date']}")
    except Exception:
        pass
    data = "https://www.googleapis.com/youtube/v3"
    result = {}
    for ch in CHANNELS:
        token = token_for(ch)
        status, _h, me = call("GET", f"{data}/channels?part=contentDetails&mine=true", token)
        if status != 200:
            out(f"{ch}: channel lookup failed ({status})"); continue
        uploads = me["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids, page = [], ""
        while len(ids) < 400:
            status, _h, body = call("GET", f"{data}/playlistItems?part=contentDetails&maxResults=50&playlistId={uploads}" + (f"&pageToken={page}" if page else ""), token)
            if status != 200:
                break
            ids += [i["contentDetails"]["videoId"] for i in body.get("items") or []]
            page = body.get("nextPageToken", "")
            if not page:
                break
        rows = []
        for i in range(0, len(ids), 50):
            status, _h, body = call("GET", f"{data}/videos?part=snippet,status,contentDetails&id={','.join(ids[i:i + 50])}", token)
            for v in (body.get("items") or []) if status == 200 else []:
                st = v.get("status") or {}
                if st.get("privacyStatus") == "private" or st.get("publishAt"):
                    rows.append({"id": v["id"], "title": (v.get("snippet") or {}).get("title", ""), "publishAt": st.get("publishAt", ""),
                                 "duration": (v.get("contentDetails") or {}).get("duration", ""), "uploaded": (v.get("snippet") or {}).get("publishedAt", ""),
                                 "piece": known.get(v["id"], "")})
        rows.sort(key=lambda r: (r["publishAt"], r["uploaded"]))
        result[ch] = rows
        out(f"=== {ch}: {len(rows)} private or scheduled videos")
        for r in rows:
            out(f"{(r['publishAt'] or 'no date')[:16]}  {r['id']}  {r['duration']:10}  up {r['uploaded'][5:16]}  {r['title'][:58]:58}  {r['piece'] or 'NOT IN REPO'}")
    return result


def _drop_other_copies(piece, root: Path, notify) -> list:
    """After an upload: every other private copy scheduled for this slot goes (5 Nov 2026: two sweeps in parallel had uploaded
    the same piece twice, and YouTube Studio showed two and three copies). Never raises."""
    try:
        gone = remove_duplicates(piece, piece.ids["yt_id"])
        if gone:
            pieces.save(piece, root)
            notify(f"🎬 {piece.id}: {len(gone)} duplicate scheduled upload(s) removed: {', '.join(gone)}.")
        return gone
    except Exception as e:
        notify(f"🎬 {piece.id}: duplicate uploads could not be checked ({secrets.scrub(str(e))[:120]}).")
        return []


def tidy_all(root: Path, notify=None) -> list:
    """Every uploaded piece with a recorded YouTube id: the other private copies of its slot are removed. [(id, [gone])]."""
    out = []
    for p in pieces.list_all(root):
        if p.status == "uploaded" and p.ids.get("yt_id") and enabled(p):
            gone = _drop_other_copies(p, root, notify or (lambda t: None))
            if gone:
                out.append((p.id, gone))
    return out


def thumb_path(root: Path, piece) -> Path:
    return Path(root) / "inbox" / "thumb" / f"{piece.id}.jpg"


def pending_thumbs(root: Path) -> list:
    """Uploaded pieces whose founder thumbnail in inbox/thumb/ has not been set on YouTube yet."""
    out = []
    for jpg in sorted((Path(root) / "inbox" / "thumb").glob("*.jpg")):
        p = pieces.load(jpg.stem, root)
        if p and p.ids.get("yt_id") and p.ids.get("thumb_sha") != _sha(jpg):
            out.append(p)
    return out


def set_thumbs(root: Path, env=None, notify=None, set_thumb=None, token_for=None) -> list:
    """Puts each pending founder thumbnail on its YouTube video; records the file's hash so it is done once per file."""
    from . import youtube
    from . import once
    notify = notify or (lambda t: None)
    out = []
    for p in pending_thumbs(root):
        jpg = thumb_path(root, p)
        tok = (token_for or youtube.access_token)(p.channel, env)
        ok = (set_thumb or youtube.set_thumbnail)(tok, p.ids["yt_id"], jpg)
        if ok:
            p.ids["thumb_sha"] = _sha(jpg)
            if (Path(root) / "out" / p.id).exists():
                shutil.copy2(jpg, Path(root) / "out" / p.id / "thumb.jpg")
            pieces.save(p, root)
            notify(f"🖼 {p.id}: your thumbnail is set on YouTube ({p.ids['yt_id']}).")
        elif once.fresh(f"thumb-refused:{p.id}", _sha(jpg), hours=72, root=root):       # 24 Nov 2026: this was sent every five minutes
            notify(f"🖼 {p.id}: YouTube refused the thumbnail (JPG under 2 MB, 1280x720?). Send another and I try again.")
        out.append((p.id, "thumb-set" if ok else "thumb-refused"))
    return out


def waiting(root: Path) -> list:
    return sorted((p for p in pieces.list_all(root) if p.status == "intro-wait"), key=lambda p: p.publish_day)


ASK_AHEAD_DAYS = 3                           # already-scheduled pieces are asked for in a rolling window, not all at once


def scheduled(root: Path, now: datetime | None = None) -> list:
    """Pieces already uploaded for a coming slot that have no intro yet (founder, 4 Nov 2026: "whatever scheduled can be replaced with
    the new one"): their intro is asked for up to ASK_AHEAD_DAYS ahead, and the clip re-uploads the piece in the same slot."""
    now = now or datetime.now(timezone.utc)
    out = []
    for p in pieces.list_all(root):
        if p.status != "uploaded" or not enabled(p) or p.ids.get("intro") or not p.ids.get("yt_id"):
            continue
        if earliest_slot_utc(p) - timedelta(hours=1) <= now:             # too close to its first posting: leave it
            continue
        out.append(p)
    return sorted(out, key=lambda p: p.publish_day)


def ask_scheduled(root: Path, notify, now: datetime | None = None, ask=_ask_claude) -> list:
    """Sends the intro request for scheduled pieces due within ASK_AHEAD_DAYS that have not been asked; skips one whose clip is already in."""
    now = now or datetime.now(timezone.utc)
    asked = []
    from . import config
    if not config.INTRO_WAIT:                                           # 1 Dec 2026: no opening clip is asked for (and no hook options are written for one)
        return asked
    for p in scheduled(root, now):
        if (p.publish_day - now.date()).days > ASK_AHEAD_DAYS or p.ids.get("intro_sent") or clip_path(root, p).exists():
            continue
        request(p, root, notify, ask, now)
        pieces.save(p, root)
        asked.append(p.id)
    return asked


def has_clip(root: Path, p) -> bool:
    """His clip for this piece is in and not turned down (used even though nothing waits for one, founder 1 Dec 2026)."""
    return _usable_clip(root, p)


def _usable_clip(root: Path, p) -> bool:
    clip = clip_path(root, p)
    return clip.exists() and _sha(clip) != p.ids.get("intro_rejected")


def needed(root: Path, now: datetime | None = None) -> bool:
    """Cheap: does a waiting piece have a fresh clip, or has one passed its deadline?"""
    now = now or datetime.now(timezone.utc)
    from . import config
    for p in waiting(root):
        if not config.INTRO_WAIT:                                       # 1 Dec 2026: the wait is off, so a piece still waiting goes up now
            return True                                                 # (without this the sweep never started and seven videos sat an hour)
        if _usable_clip(root, p) or (now >= deadline_utc(p) and not p.ids.get("intro_overdue")) or now >= plain_utc(p):
            return True
    return any(_usable_clip(root, p) for p in scheduled(root, now)) or bool(pending_thumbs(root))


SWEEP_BUDGET_S = 40 * 60     # 1 Dec 2026: seven videos were released at once (four long ones, each re-made from the caches in about
                             # 35 minutes); one sweep would have run past the job's 120 minutes and its single commit at the end would
                             # have been lost with every upload it had made. A sweep now starts no new video after 40 minutes.


def sweep(root: Path, deps, now: datetime | None = None, notify=None, transcribe=None, compose_fn=None, env=None, delete=None, find=None,
          set_thumb=None, token_for=None) -> list:
    """Waiting pieces are collected; scheduled pieces whose clip has come are re-uploaded with it; founder thumbnails are set. Never raises."""
    from . import once
    now = now or datetime.now(timezone.utc)
    out = []
    try:
        out += set_thumbs(root, env, notify, set_thumb, token_for)
    except Exception as e:
        if once.fresh("thumbs-error", type(e).__name__, root=root):                       # 24 Nov 2026: once a day, not every five minutes
            (notify or print)(f"🖼 thumbnails: {type(e).__name__}: {secrets.scrub(str(e))[:160]}")
    import time
    began = time.monotonic()
    for p in waiting(root):
        if time.monotonic() - began > SWEEP_BUDGET_S:                # the rest go in the next sweep, five minutes later, after this one is committed
            out.append((p.id, "next sweep"))
            continue
        try:
            action, p = collect(p, deps, root, now, notify, transcribe, compose_fn)
        except Exception as e:
            action = f"failed: {type(e).__name__}: {secrets.scrub(str(e))[:160]}"
            if once.fresh(f"intro-failed:{p.id}", action[:60], root=root):
                (notify or print)(f"🎬 {p.id}: intro step failed ({action}); it stays waiting.")
        out.append((p.id, action))
    for p in scheduled(root, now):
        if not _usable_clip(root, p):
            continue
        try:
            action = redo_piece(p, deps, root, env, notify, transcribe, compose_fn, delete, find)
        except Exception as e:
            action = f"failed: {type(e).__name__}: {secrets.scrub(str(e))[:160]}"
            if once.fresh(f"redo-failed:{p.id}", action[:60], root=root):
                (notify or print)(f"🎬 {p.id}: re-upload with the intro failed ({action}); the scheduled version stays.")
        out.append((p.id, action))
    return out


def existing_uploads(piece, token: str, call=None) -> list:
    """Every private upload scheduled with this piece's title and publish time, newest upload first:
    [{"id", "uploaded" (the upload moment, UTC), "duration"}]. Empty when YouTube cannot be asked."""
    from . import youtube
    call = call or youtube.call
    want_title = youtube.metadata(piece, slots.publish_at(piece.channel, piece.kind, piece.publish_day))["snippet"]["title"]
    want_at = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
    data = "https://www.googleapis.com/youtube/v3"
    status, _h, ch = call("GET", f"{data}/channels?part=contentDetails&mine=true", token)
    if status != 200:
        return []
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    status, _h, body = call("GET", f"{data}/playlistItems?part=contentDetails&maxResults=50&playlistId={uploads}", token)
    ids = [i["contentDetails"]["videoId"] for i in (body.get("items") or [])] if status == 200 else []
    if not ids:
        return []
    status, _h, body = call("GET", f"{data}/videos?part=snippet,status,contentDetails&id={','.join(ids)}", token)
    found = []
    for v in (body.get("items") or []) if status == 200 else []:
        at = str((v.get("status") or {}).get("publishAt", ""))
        try:
            same_time = datetime.fromisoformat(at.replace("Z", "+00:00")) == want_at
        except ValueError:
            same_time = False
        if (v.get("snippet") or {}).get("title") == want_title and (v.get("status") or {}).get("privacyStatus") == "private" and same_time:
            found.append({"id": v["id"], "uploaded": _utc((v.get("snippet") or {}).get("publishedAt", "")),
                          "duration": (v.get("contentDetails") or {}).get("duration", "")})
    return sorted(found, key=lambda f: f["uploaded"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)


def _utc(text: str):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def existing_upload(piece, token: str, call=None, after: datetime | None = None) -> str:
    """The newest private upload with this piece's title and publish time, made after `after` (4 Nov 2026: a redo whose final git
    push failed had replaced the video on YouTube; running it again must adopt that upload, not add a second one). Only an upload
    newer than the piece's last recorded change can be that one: run 15 adopted an older stray copy and never rebuilt."""
    for f in existing_uploads(piece, token, call):
        if after is None or (f["uploaded"] and f["uploaded"] > after):
            return f["id"]
    return ""


def _last_change(piece) -> datetime | None:
    return _utc(piece.updated) if piece.updated else None


def remove_duplicates(piece, keep: str, token_for=None, delete=None, uploads=None) -> list:
    """After a (re)upload: every other private copy scheduled for this piece's slot is removed, so one slot never publishes twice.
    Returns the ids removed."""
    from . import youtube
    token = (token_for or youtube.access_token)(piece.channel)
    delete = delete or (lambda vid: youtube.delete(token, vid))
    gone = []
    for f in (uploads or existing_uploads)(piece, token):
        if f["id"] != keep and delete(f["id"]):
            gone.append(f["id"])
    if gone:
        piece.ids["yt_duplicates_removed"] = piece.ids.get("yt_duplicates_removed", []) + gone
    return gone


def redo_piece(piece, deps, root: Path, env=None, notify=None, transcribe=None, compose_fn=None, delete=None, find=None) -> str:
    """An already-uploaded piece gets its intro: compose with the clip, delete the scheduled YouTube video, upload the new one in the
    same slot (the publish time comes from the piece as before). The plain file is kept as reel-plain.mp4."""
    from . import pipeline, youtube
    notify = notify or (lambda t: None)
    clip = clip_path(root, piece)
    if not (piece.topic or {}).get("intro"):
        piece.topic["intro"] = plan(piece)                            # the real plan, bridge line included (bridge() falls back to none)
    try:
        problems = [] if piece.ids.get("intro_checked") == _sha(clip) else check(clip, piece.topic["intro"], transcribe)
    except TranscriptionDown as e:
        if piece.ids.get("intro_unheard") != _sha(clip):
            piece.ids["intro_unheard"] = _sha(clip)
            pieces.save(piece, root)
            notify(f"⏳ {piece.id}: your clip is in but could not be checked yet ({e}); it is tried again at the next poll.")
        return "waiting"
    if problems:
        piece.ids["intro_rejected"] = _sha(clip)
        piece.ids["intro_rejected_why"] = "; ".join(problems)
        pieces.save(piece, root)
        notify(f"🎬 {piece.id}: the intro clip was not used: " + "; ".join(problems) + f". Send a new one with the caption intro {piece.id}.")
        return "rejected"
    piece.ids["intro_checked"] = _sha(clip)                           # checked once; the rebuild path does not check again
    piece.ids.pop("intro_rejected", None)                             # an earlier check turned this same clip down; it has passed now
    piece.ids.pop("intro_rejected_why", None)
    out_dir = Path(root) / "out" / piece.id
    plain_video = out_dir / ("reel.mp4" if piece.kind == "short" else "long.mp4")
    if not plain_video.exists():                                    # a long: rebuilt from the caches, composed and re-uploaded by collect()
        since = _last_change(piece)                                   # before this run's own save: an upload newer than this is a failed run's
        pieces.save(pieces.transition(piece, "intro-wait", "re-made from the caches to carry the founder's intro"), root)
        action, piece = collect(piece, deps, root, None, notify, transcribe, compose_fn,
                                find=find or (lambda pc: existing_upload(pc, youtube.access_token(pc.channel, env), after=since)))
        return action
    (compose_fn or compose)(piece, clip, out_dir)
    piece.ids.setdefault("intro", {"clip": clip.name, "composed": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    old = piece.ids.get("yt_id")
    found = (find or (lambda pc: existing_upload(pc, youtube.access_token(pc.channel, env), after=_last_change(pc))))(piece)
    if found and found != old:                                        # an earlier redo already replaced the video: adopt it, upload nothing
        piece.ids["yt_id"], piece.ids["yt_id_replaced"] = found, old
        piece.topic["look"] = piece.topic.get("look") or ""
        pieces.save(pieces.transition(piece, "uploaded", f"intro merged; adopted the upload {found} an earlier run made"), root)
        try:                                                      # the superseded copies go, or the slot would publish twice (4 Nov 2026)
            rm = delete or (lambda ch, vid: youtube.delete(youtube.access_token(ch, env), vid))
            gone = [old] if old and (rm(piece.channel, old) or delete) else []
            gone += remove_duplicates(piece, found, token_for=lambda ch: youtube.access_token(ch, env),
                                      delete=(lambda vid: rm(piece.channel, vid) or True) if delete else None)
            piece.ids["yt_duplicates_removed"] = sorted(set(piece.ids.get("yt_duplicates_removed", []) + gone))
            pieces.save(piece, root)
        except Exception as e:
            gone = []
            notify(f"🎬 {piece.id}: the earlier upload(s) could not be removed ({secrets.scrub(str(e))[:120]}).")
        notify(f"🎬 {piece.id}: your intro is merged; the piece keeps the re-scheduled upload (YouTube {found})"
               + (f"; removed {', '.join(gone)}." if gone else "."))
        return "adopted-intro"
    if old:
        (delete or (lambda ch, vid: youtube.delete(youtube.access_token(ch, env), vid)))(piece.channel, old)
        piece.ids["yt_id_replaced"] = old
    video = out_dir / ("reel.mp4" if piece.kind == "short" else "long.mp4")
    pipeline.finish_upload(piece, deps, root, video, out_dir / "thumb.jpg", out_dir)
    if not delete:
        _drop_other_copies(piece, root, notify)
    notify(f"🎬 {piece.id}: your intro is merged and the piece is re-scheduled for its slot (YouTube {piece.ids['yt_id']}, the earlier upload removed).")
    return "re-uploaded-intro"


def redo(piece_id: str, root: Path = ROOT, env=None, deps=None, notify=None) -> str:
    from . import pipeline
    piece = pieces.load(piece_id, root)
    if piece is None:
        return f"{piece_id}: no such piece"
    if not clip_path(root, piece).exists():
        return f"{piece_id}: no clip at {clip_path(root, piece)}"
    return f"{piece_id}: " + redo_piece(piece, deps or pipeline.real_deps(root, env), root, env, notify)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan"); ap.add_argument("--needed", action="store_true"); ap.add_argument("--sweep", action="store_true"); ap.add_argument("--redo")
    ap.add_argument("--ask-scheduled", action="store_true"); ap.add_argument("--uploads", help="piece id: list its private scheduled uploads on YouTube")
    ap.add_argument("--tidy", help="piece id: remove every private scheduled copy on YouTube except the recorded yt_id")
    ap.add_argument("--audit", action="store_true", help="list every private or scheduled video on both channels against the repo's records (read-only)")
    a = ap.parse_args(argv)
    if a.plan:
        piece = pieces.load(a.plan, ROOT)
        p = plan(piece)
        print(request_text(piece, p)); return 0
    if a.needed:
        ok = needed(ROOT); print("sweep needed" if ok else "nothing to do"); return 0 if ok else 3
    if a.redo and a.redo.startswith("resend:"):                         # studio.yml redo=resend:<id>[,<id>]: a fresh plan and request
        from . import telegram
        for pid in [x.strip() for x in a.redo[len("resend:"):].split(",") if x.strip()]:
            print(f"{pid}: {resend(pid, ROOT, telegram.send)}")
        return 0
    if a.sweep:
        from . import pipeline, telegram
        for pid, action in sweep(ROOT, pipeline.real_deps(ROOT), notify=telegram.send):
            print(f"{pid}: {action}")
        return 0
    if a.ask_scheduled:
        from . import telegram
        print("asked:", ask_scheduled(ROOT, telegram.send) or "nothing"); return 0
    if a.audit:
        audit_channels(ROOT); return 0
    if a.tidy == "all":
        for pid, gone in tidy_all(ROOT, print):
            print(f"{pid}: removed {', '.join(gone)}")
        return 0
    if a.tidy:
        piece = pieces.load(a.tidy, ROOT)
        gone = remove_duplicates(piece, piece.ids["yt_id"])
        pieces.save(piece, ROOT)
        print(f"{a.tidy}: kept {piece.ids['yt_id']}, removed {', '.join(gone) or 'nothing'}"); return 0
    if a.uploads:
        from . import youtube
        piece = pieces.load(a.uploads, ROOT)
        for f in existing_uploads(piece, youtube.access_token(piece.channel)):
            print(f"{f['id']}  uploaded {f['uploaded']:%Y-%m-%d %H:%M} UTC  {f['duration']}" if f["uploaded"] else f"{f['id']}  {f['duration']}")
        print("recorded:", piece.ids.get("yt_id"), "replaced:", piece.ids.get("yt_id_replaced")); return 0
    if a.redo:
        from . import telegram
        print(redo(a.redo, ROOT, notify=telegram.send)); return 0
    ap.print_help(); return 2


if __name__ == "__main__":
    sys.exit(main())
