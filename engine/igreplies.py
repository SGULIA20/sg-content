"""Instagram comment replies on boosted Reels (founder, 1 Jan 2027: "automatic replies on boosted posts only") and trial Reels
(founder, 1 Jan 2027: "Yes, reply to trial Reel comments too").

Meta has no documented field that marks a trial Reel. A trial Reel is shown to non-followers only, not on the profile grid, so a Reel
of the last 14 days read back with is_shared_to_feed false is taken as a trial. What was read is kept in logs/ig-reels.json (ids,
dates, the flag, comment counts; no captions) so this can be checked against the trial Reels he actually posted.

Every hour: the Reels that carry a Meta ad made in the last 14 days (the daily boost and any boost he makes himself in the Instagram
app) get a short Hinglish reply, written by Gemini in SG's voice, to each new comment from the last 7 days, once each
(logs/ig-replies.json). Boosted Reels bring comments from people who do not follow yet; a reply that asks something back helps turn
them into followers. Spam and abuse get nothing. A comment that is risky to answer automatically (politics, a religious argument, a
complaint, a money question, anything about his family) gets no reply: the founder is told on Telegram instead.
If the token may not reply to comments, the founder is told once a day and nothing else happens.

python -m engine.igreplies
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import instagram, metaboost, secrets, telegram
from .config import ROOT

STATE = ROOT / "logs" / "ig-replies.json"
MODEL = "claude-haiku-5-5"            # only when a Claude client is passed in
GEMINI_MODEL = "gemini-3.8-flash"
WINDOW = timedelta(days=7)
BOOST_WINDOW = timedelta(days=14)
MAX_PER_RUN = 20
PROMPT = """You reply as SG (Sanjeev), the creator behind the Instagram Reels of "Learning with SG" (anything worth knowing,
explained plainly) and "SG-MYTH-WORLD" (the myths of the world and the reason behind each), to one comment on a Reel.
Write ONE short reply (at most 2 sentences) in HINGLISH: everyday Hindi written in Latin letters with the usual English words mixed in.
Always Hinglish, whatever language or script the person used; never Devanagari, never full English.
Warm and specific to what they said, and where it fits end with a short, easy question back, so they keep talking. Never salesy,
never mention any app, no hashtags, at most one emoji.
A short praise, a greeting, a devotional line or only an emoji still gets a brief warm thank-you.
Reply exactly SKIP if the comment is spam, an advertisement or abuse.
Reply exactly RISKY if answering could go wrong in public: politics, an argument about religion or caste, a complaint or an accusation,
a money or health question, anything about his family, or anything you are unsure about.

Reel caption: {caption}
Comment by {author}: {text}"""


def _when(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z")


def load_state(path: Path = STATE) -> dict:
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, ValueError):
        return {"done": {}, "told": ""}


def boosted_media(env=None, now: datetime | None = None, call=metaboost.call) -> set:
    """Instagram media ids of every Reel with a Meta ad made in the last 14 days, read from the ad account (GETs only)."""
    now = now or datetime.now(timezone.utc)
    token = secrets.get("META_ACCESS_TOKEN", env)
    acct = secrets.get("META_AD_ACCOUNT_ID", env)
    acct = acct if str(acct).startswith("act_") else f"act_{acct}"
    since = int((now - BOOST_WINDOW).timestamp())
    got = call("GET", f"/{acct}/ads", token, {
        "fields": "created_time,creative{effective_instagram_media_id,source_instagram_media_id}", "limit": "100",
        "filtering": json.dumps([{"field": "created_time", "operator": "GREATER_THAN", "value": since}])})
    out = set()
    for ad in got.get("data", []):
        c = ad.get("creative") or {}
        for k in ("effective_instagram_media_id", "source_instagram_media_id"):
            if c.get(k):
                out.add(str(c[k]))
    return out


def draft(comment: dict, caption: str, client=None) -> str:
    """The reply text, or 'SKIP' / 'RISKY'."""
    prompt = PROMPT.format(caption=(caption or "")[:300], author=comment.get("username") or "someone", text=comment.get("text") or "")
    if client is None:                  # Gemini (founder, 1 Jan 2027: "Switch to Gemini", after the Anthropic credit ran out)
        from . import gemini
        text = gemini.text(gemini.generate(GEMINI_MODEL, {"contents": [{"role": "user", "parts": [{"text": prompt}]}]})).strip()
    else:
        msg = client.messages.create(model=MODEL, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
    if not text:
        raise RuntimeError("no reply text")
    head = text.upper()
    return "SKIP" if head.startswith("SKIP") else "RISKY" if head.startswith("RISKY") else text[:500]


def trial_media(token: str, ig_id: str, now: datetime, call=instagram.call, log: Path | None = None) -> set:
    """Ids of the Reels of the last 14 days that are not shared to the feed (trial Reels); never raises."""
    try:
        got = call("GET", f"/{ig_id}/media", token, {"fields": "id,timestamp,media_product_type,is_shared_to_feed,comments_count", "limit": "50"})
    except instagram.InstagramError as e:
        print(f"trial Reels not read: {e}", flush=True)
        return set()
    rows = [m for m in got.get("data", []) if m.get("timestamp") and now - _when(m["timestamp"]) <= BOOST_WINDOW]
    out = {str(m["id"]) for m in rows if m.get("media_product_type") == "REELS" and m.get("is_shared_to_feed") is False}
    try:
        target = Path(log or ROOT / "logs" / "ig-reels.json")
        target.write_text(json.dumps({"at": now.isoformat(timespec="seconds"), "trial": sorted(out),
                                      "reels": [{k: m.get(k) for k in ("id", "timestamp", "media_product_type", "is_shared_to_feed", "comments_count")}
                                                for m in rows]}, indent=1))
    except OSError:
        pass
    return out


def run(env=None, now: datetime | None = None, call=instagram.call, meta_call=metaboost.call, client=None, notify=telegram.send,
        state_path: Path = STATE) -> dict:
    now = now or datetime.now(timezone.utc)
    state = load_state(state_path)
    done = state.setdefault("done", {})
    try:
        media_ids = boosted_media(env, now, meta_call)
    except (secrets.MissingSecret, metaboost.BoostError) as e:
        print(f"no boosted Reels read: {e}", flush=True)
        media_ids = set()
    try:
        token, ig_id = secrets.get("IG_ACCESS_TOKEN", env), secrets.get("IG_USER_ID", env)
    except secrets.MissingSecret as e:
        print(f"no Instagram token: {e}", flush=True)
        return {"replied": 0, "note": "no token"}
    trials = trial_media(token, ig_id, now, call, None if state_path == STATE else Path(state_path).with_name("ig-reels.json"))
    media_ids = set(media_ids) | trials
    if not media_ids:
        print("no boosted or trial Reels in the last 14 days", flush=True)
        return {"replied": 0}
    replied, risky, errors = [], [], []
    for mid in sorted(media_ids):
        try:
            m = call("GET", f"/{mid}", token, {"fields": "caption,permalink,username"})
            comments = call("GET", f"/{mid}/comments", token, {"fields": "id,text,timestamp,username,from,replies{username}",
                                                               "limit": "50"}).get("data", [])
        except instagram.InstagramError as e:
            errors.append(f"{mid}: {e}")
            continue
        own = sum(1 for c in comments if (c.get("from") or {}).get("id") == ig_id or c.get("username") == m.get("username"))
        print(f"reel {mid}: {len(comments)} comment(s) read, {own} by the account itself", flush=True)   # counts only, never text
        for c in comments:
            if len(replied) + len(risky) >= MAX_PER_RUN:
                break
            if c["id"] in done or (c.get("from") or {}).get("id") == ig_id or c.get("username") == m.get("username"):
                continue
            if now - _when(c["timestamp"]) > WINDOW:
                continue
            if any(r.get("username") == m.get("username") for r in ((c.get("replies") or {}).get("data") or [])):
                done[c["id"]] = {"at": now.isoformat(timespec="seconds"), "what": "already answered by hand"}
                continue
            try:
                text = draft(c, m.get("caption", ""), client)
            except Exception as e:                                      # noqa: BLE001  tried again next hour
                errors.append(f"draft: {str(e)[:120]}")
                continue
            if text == "SKIP":
                done[c["id"]] = {"at": now.isoformat(timespec="seconds"), "what": "skip"}
                continue
            if text == "RISKY":
                done[c["id"]] = {"at": now.isoformat(timespec="seconds"), "what": "risky, told the founder"}
                risky.append(f"\"{(c.get('text') or '')[:140]}\" ({m.get('permalink', '')})")
                continue
            try:
                call("POST", f"/{c['id']}/replies", token, {"message": text})
            except instagram.InstagramError as e:
                if any(k in str(e) for k in ("permission", "(#10)", "(#200)", "OAuth")) and state.get("told") != now.date().isoformat():
                    state["told"] = now.date().isoformat()
                    notify("⚠️ Instagram replies: the Instagram token may not reply to comments (needs instagram_business_manage_comments). "
                           "Nothing was posted.")
                errors.append(f"reply: {e}")
                break
            done[c["id"]] = {"at": now.isoformat(timespec="seconds"), "what": "replied", "text": text}
            replied.append(text)
    if risky:
        notify("💬 Instagram comments I did not answer (risky to answer automatically); reply yourself if you want:\n" + "\n".join(risky))
    Path(state_path).parent.mkdir(parents=True, exist_ok=True)
    Path(state_path).write_text(json.dumps(state, ensure_ascii=False, indent=1))
    print(f"boosted and trial Reels {len(media_ids)} (trial {len(trials)}), replied {len(replied)}, risky {len(risky)}, errors {len(errors)}", flush=True)
    for e in errors[:5]:
        print(secrets.scrub(e), flush=True)
    return {"replied": len(replied), "risky": len(risky), "errors": len(errors)}


def main(argv=None) -> int:
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
