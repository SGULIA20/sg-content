"""The one big comparison (founder, 30 Nov 2026: "compare more n more viral reels for both channels ... if we are taking action/steps then
lets take it one time"): for each channel, the month's most-viewed short videos and a few long ones in its field are WATCHED by Gemini with
the same questions as our own latest videos: the words (opening and ending word for word), the hook, the story shape, the first frame, the
pictures and how often they change, the text on screen, the sound. Claude then sets theirs beside ours and writes one playbook per channel:
what to change in the script, the pictures and the sound, most valuable first, and a brief the writer can be given.

Read-only: nothing in the engine is changed. Result: logs/viral-deep.json and logs/viral-deep.md.

    python scripts/viral_deep.py
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import gemini, secrets, youtube, ytresearch  # noqa: E402
from engine.config import ROOT  # noqa: E402

MODEL = "gemini-3.8-flash"
SHORTS, LONGS, OURS_N = 14, 4, 3
DAYS = 30
PER_MAKER = 2                                   # at most two videos of one channel, so one creator's habits are not read as the field's
SEARCHES = {
    "sglearning": {"short": ["explained in hindi shorts", "kya aap jante hain shorts", "paisa finance facts hindi shorts", "science facts hindi shorts",
                             "business case study hindi shorts", "scam kaise hua hindi shorts", "kaise kaam karta hai hindi shorts", "amazing facts hindi shorts"],
                   "long": ["explained in hindi", "case study hindi", "kaise hua pura sach hindi"]},
    "arthvan": {"short": ["mythology facts hindi shorts", "history mystery hindi shorts", "ramayan mahabharat facts shorts", "myth vs fact hindi shorts",
                          "rahasya hindi shorts", "pauranik katha shorts", "world history facts hindi shorts", "horror real story hindi shorts"],
                "long": ["rahasya explained hindi", "pauranik katha hindi", "history mystery explained hindi"]},
}
WATCH = """Watch this video with its sound{span}. Report only what you see and hear, never a number you cannot observe. Plain English, these headings:
A. WORDS: the first 20 seconds of speech word for word in the original language (Latin letters); the last 10 seconds word for word; about how
   many words are spoken per 10 seconds; are sentences long and flowing or short fragments.
B. HOOK: its type (a scene you are dropped into / a belief broken / an open question / a contrast / a shocking claim / a famous name / other);
   what it promises; in which second the promise is made.
C. STORY: the beats in order with times; is it ONE story or a LIST of points; who it is about (a named person, 'you', nobody); are numbers
   spoken inside the story or read as a list; in which second the main answer comes; how it ends (punchline, question to the viewer, call to
   comment/follow, moral, nothing).
D. FIRST FRAME AND FIRST 5 SECONDS: exactly what is on screen in the first frame (subject, how close, how bright, any big text and its words),
   then shot by shot to second 5.
E. PICTURES: kinds and rough shares (real footage, film/news clips, person to camera, screen recording, animation, AI moving video, AI stills
   with zoom, text cards); picture changes per 10 seconds at the start, middle and end; whether things move INSIDE the picture; camera moves;
   how close the subjects are (close-ups or wide); colour and light (dark, bright, saturated).
F. TEXT ON SCREEN: captions (one word, a few words, full lines; size; position; colours; animation), big headline text, labels, numbers shown.
G. SOUND: voice (human or synthetic, male/female, energy, speed, emotion, pauses); music (style, loudness, does it change with the story);
   sound effects and what they are timed to, about how many per 10 seconds.
H. EFFECTS: zoom punches, whip pans, shakes, flashes, speed changes, split screens, arrows/circles, memes; how often.
I. ONE THING: the single choice that most keeps a viewer watching, and the single weakest moment.
At most 420 words."""
PLAYBOOK = """You advise a one-person Hindi/Hinglish YouTube and Instagram channel whose founder says: "our presentation, hook, script is too poor ...
visualisation also too low ... users lose interest ... even I myself don't like what we are making". He wants ONE complete set of changes,
not another small weekly tweak.

Below are notes on {n} of the month's most-viewed videos in the channel's field (each watched once, same questions), then notes on {m} of the
channel's OWN latest videos watched with the same questions, then how the channel's videos are produced. Everything you propose must be
doable by one person with AI tools and code: a synthetic narrator voice, AI still pictures, a limited number of 10-second AI moving clips
(about 3 per 4 hours), drawn text and charts, music and sound effects; the founder appears only in an optional 8-second AI opening clip. Do
not propose copying any creator's footage, characters, music or catchphrases. Facts must stay true: no invented claims.

Say only what the notes support and count it ("11 of 14"). Be blunt about what in OUR videos is weak. Reply with JSON only:
{{"verdict": "3 sentences: why theirs hold viewers and ours do not",
 "compare": [{{"aspect": "hook | first frame | story shape | sentences | numbers | ending | pictures | pace | motion | text on screen | voice | music and effects | length",
              "theirs": "what the viral ones do, with a count", "ours": "what ours do, from the notes on our own videos", "gap": "small | medium | large"}}],
 "script_rules": ["8-12 rules for the writer, each one concrete enough to check a script against, with the count it rests on"],
 "hook_patterns": [{{"pattern": "name", "count": "n of N", "example_from_notes": "their opening words", "our_version": "a new example line for THIS channel in Hinglish"}}],
 "visual_rules": ["8-12 rules for pictures, first frame, pace, motion, text on screen, each with its count"],
 "sound_rules": ["4-6 rules for voice direction, music and sound effects, each with its count"],
 "length": "what lengths and words-per-10-seconds the viral ones use, and what ours should use",
 "changes": [{{"change": "one concrete change", "part": "writer | pictures | assembly | sound | captions | thumbnail/first frame", "effort": "small | medium | large",
              "expected": "what it should move (3-second swipes, watch time, completion)", "risk": "what could go wrong"}}],
 "writer_brief": "a brief of at most 350 words that could be given to the script writer as its main instruction for this channel",
 "picture_brief": "a brief of at most 250 words for whoever writes the picture and moving-clip prompts",
 "do_not": ["things seen in the viral videos this channel should not copy, and why"],
 "caveat": "2 sentences on how far this sample can be trusted and what it cannot tell us"}}
Up to 12 changes, ordered by value for effort.

CHANNEL: {channel}

VIRAL VIDEOS
{theirs}

OUR OWN LATEST VIDEOS
{ours}

HOW OURS ARE PRODUCED NOW: an optional 8-second AI clip of the presenter speaking the hook; then 9-13 scenes, each an AI still (cut into
framings of about 2.5 seconds with a slow zoom) or a 10-second AI moving clip; a synthetic Hinglish narrator; two-line captions at the bottom
with one word highlighted; source pills and number cards; one quiet music track; Shorts 85-125 words (45-70 seconds), longs 8-14 minutes. The
script writer is held to: at least 3 figures, figures in half the scenes, sources spoken in the line, a spoken 'not investment advice' line
on finance, and a fixed 'send this to...' last line."""


def candidates(channel: str, token: str, plan: dict) -> tuple:
    since = datetime.now(timezone.utc) - timedelta(days=DAYS)
    rows = {}
    for v in (plan.get("viral") or {}).get(channel, []):
        if v.get("id"):
            rows[v["id"]] = {"id": v["id"], "title": v.get("title", ""), "views": int(v.get("views") or 0), "channel": v.get("channel", ""), "seconds": v.get("seconds")}
    for kind, dur in (("short", "short"), ("long", "medium"), ("long", "long")):
        for q in SEARCHES[channel][kind]:
            for r in ytresearch.search(token, q, since, n=15, duration=dur) or []:
                if not r.get("error") and r.get("id"):
                    rows.setdefault(r["id"], r)
    ids = [i for i, r in rows.items() if not r.get("seconds")]
    for i in range(0, len(ids), 50):
        status, _h, body = youtube.call("GET", f"https://www.googleapis.com/youtube/v3/videos?part=contentDetails,snippet&id={','.join(ids[i:i + 50])}", token)
        for v in (body.get("items") or []) if status == 200 else []:
            rows[v["id"]]["seconds"] = ytresearch._seconds(v["contentDetails"].get("duration", ""))
            rows[v["id"]]["channel"] = rows[v["id"]].get("channel") or v["snippet"].get("channelTitle", "")

    def top(pool, n):
        out, per = [], {}
        for r in sorted(pool, key=lambda r: -r["views"]):
            if per.get(r.get("channel"), 0) >= PER_MAKER:
                continue
            per[r.get("channel")] = per.get(r.get("channel"), 0) + 1
            out.append(r)
            if len(out) == n:
                break
        return out
    shorts = top([r for r in rows.values() if 15 <= (r.get("seconds") or 0) <= 180], SHORTS)
    longs = top([r for r in rows.values() if 300 <= (r.get("seconds") or 0) <= 1800], LONGS)
    return shorts, longs


def ours(channel: str) -> list:
    out = []
    for f in sorted((ROOT / "pieces").glob(f"*-{channel}-*.json"), reverse=True):
        d = json.loads(f.read_text())
        yt = (d.get("ids") or {}).get("yt_id")
        if yt and d.get("status") in ("posted", "uploaded") and d.get("kind") == "short":
            out.append({"id": yt, "title": ((d.get("script") or {}).get("title") or ""), "views": 0, "seconds": None, "piece": d["id"]})
        if len(out) == OURS_N:
            break
    return out


def watch(v: dict) -> dict:
    long = (v.get("seconds") or 0) > 300
    part = {"file_data": {"file_uri": f"https://www.youtube.com/watch?v={v['id']}"}}
    span = ""
    if long:
        part["video_metadata"] = {"start_offset": "0s", "end_offset": "150s"}
        span = " (only its first 150 seconds: where 'last 10 seconds' is asked, say 'not watched')"
    body = {"contents": [{"parts": [part, {"text": WATCH.format(span=span)}]}], "generationConfig": {"maxOutputTokens": 4000, "temperature": 0.2}}
    try:
        return {**v, "notes": gemini.text(gemini.generate(MODEL, body)).strip()}
    except Exception as e:                                    # noqa: BLE001  a video Gemini cannot open is skipped, the study goes on
        print(f"could not watch {v['id']}: {type(e).__name__}: {secrets.scrub(str(e))[:160]}", flush=True)
        return {**v, "notes": ""}


def playbook(channel: str, theirs: list, mine: list) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=secrets.get("ANTHROPIC_API_KEY"))
    fmt = lambda rows: "\n\n".join(f"[{r['views']:,} views, {r.get('seconds')} s, by {r.get('channel', 'us')}] {r['title']}\n{r['notes']}" for r in rows)  # noqa: E731
    r = client.messages.create(model="claude-opus-5-5", max_tokens=16000, messages=[{"role": "user", "content": PLAYBOOK.format(
        n=len(theirs), m=len(mine), channel=channel, theirs=fmt(theirs), ours=fmt(mine) or "(none could be watched)")}])
    try:                                # founder, 12 Dec 2026: every Claude call records its cost
        from engine import writer
        writer.record_spend(r.usage, writer.LOGS_DIR / "claude-spend-viral-deep.json", None)
    except Exception:
        pass
    raw = "".join(getattr(b, "text", "") for b in r.content)
    return json.loads(re.search(r"\{.*\}", raw, re.S).group(0))


def markdown(out: dict) -> str:
    lines = [f"# Viral comparison, {out['made'][:10]}", ""]
    for ch in ("sglearning", "arthvan"):
        p = out[ch].get("playbook") or {}
        lines += [f"## {ch}: {len(out[ch]['theirs'])} viral videos against {len(out[ch]['ours'])} of ours", "", p.get("verdict", out[ch].get("playbook_error", "")), ""]
        if p.get("compare"):
            lines += ["| Aspect | Theirs | Ours | Gap |", "|---|---|---|---|"] + [f"| {c.get('aspect')} | {c.get('theirs')} | {c.get('ours')} | {c.get('gap')} |" for c in p["compare"]] + [""]
        for key, head in (("script_rules", "Script rules"), ("visual_rules", "Picture rules"), ("sound_rules", "Sound rules"), ("do_not", "Do not copy")):
            lines += [f"### {head}"] + [f"- {x}" for x in p.get(key, [])] + [""]
        lines += ["### Hook patterns"] + [f"- **{h.get('pattern')}** ({h.get('count')}): \"{h.get('example_from_notes')}\" → ours: \"{h.get('our_version')}\"" for h in p.get("hook_patterns", [])] + [""]
        lines += ["### Changes, most valuable first"] + [f"{i}. **{c.get('change')}** [{c.get('part')}, {c.get('effort')}]: {c.get('expected')}. Risk: {c.get('risk')}" for i, c in enumerate(p.get("changes", []), 1)] + [""]
        lines += [f"**Length:** {p.get('length', '')}", "", "### Writer brief", p.get("writer_brief", ""), "", "### Picture brief", p.get("picture_brief", ""), "", f"*{p.get('caveat', '')}*", "",
                  "### Watched"] + [f"- {r['views']:,} views, {r.get('seconds')} s: {r['title'][:80]} (https://youtu.be/{r['id']})" for r in out[ch]["theirs"]] + [""]
    return "\n".join(lines)


def main() -> int:
    plan = json.loads((ROOT / "content" / "weekly-plan.json").read_text())
    out = {"made": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for channel in ("sglearning", "arthvan"):
        shorts, longs = candidates(channel, youtube.access_token(channel), plan)
        mine = ours(channel)
        print(f"{channel}: {len(shorts)} short and {len(longs)} long viral videos, {len(mine)} of ours", flush=True)
        with ThreadPoolExecutor(4) as pool:
            watched = list(pool.map(watch, shorts + longs + mine))
        theirs = [w for w in watched[:len(shorts) + len(longs)] if w["notes"]]
        mine = [w for w in watched[len(shorts) + len(longs):] if w["notes"]]
        out[channel] = {"theirs": theirs, "ours": mine}
        if len(theirs) >= 5:
            try:
                out[channel]["playbook"] = playbook(channel, theirs, mine)
            except Exception as e:                            # noqa: BLE001
                out[channel]["playbook_error"] = f"{type(e).__name__}: {secrets.scrub(str(e))[:200]}"
        (ROOT / "logs" / "viral-deep.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")      # saved per channel: a late failure keeps the first
    (ROOT / "logs" / "viral-deep.md").write_text(markdown(out) + "\n")
    print({ch: (len(out[ch]["theirs"]), len(out[ch]["ours"]), "playbook" in out[ch]) for ch in ("sglearning", "arthvan")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
