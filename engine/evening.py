"""The evening scorecard (founder, 21 Oct 2026): his planning table with every "Yes" replaced by what actually happened today,
Posted or NOT POSTED, sent to Telegram and saved as logs/evening-latest.txt so the app poster's bot can relay the same text.

Rows and cells follow the founder's table exactly:
  ScoreMyBiz / Waypoint (alternate days)  Reel: YouTube (own channel) + Instagram   Post: Instagram + Threads + LinkedIn   Story: Instagram
  SG-LEARNING  long (Wed, Sat): YouTube      Short (daily): YouTube + Instagram + Threads + LinkedIn
  SG-MYTH      long (Thu, Sun): YouTube      Short (daily): YouTube + Instagram + Threads + LinkedIn
  SG-LEARNING extra Reels (-x1, -x2 ...): same cells as the Short
  LinkedIn post Mon/Wed/Fri
Sources: this repo's piece records, and the app poster's public log (logs/posts.jsonl in SGULIA20/arthvan-media)."""
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import pieces, secrets, slots, telegram, trialcheck
from . import config
from .config import CHANNELS, ROOT, today_ist

APP_LOG_URL = "https://raw.githubusercontent.com/SGULIA20/arthvan-media/main/logs/posts.jsonl"
APP_EPOCH = date(2026, 10, 11)                               # Waypoint day; the apps alternate from here (arthvan-media rule)
APP_YT = {"scoremybiz": "youtube:sglearning", "waypoint": "youtube:arthvan"}
APP_NAMES = {"scoremybiz": "ScoreMyBiz", "waypoint": "Waypoint"}
LINKEDIN_WEEKDAYS = (0, 2, 4)                                # founder's LinkedIn post Mon/Wed/Fri (founder, 29 Oct 2026); arthvan-media POST_WEEKDAYS
APP_POST_WEEKDAYS = tuple(range(7))                          # every day again (founder, 28 Oct 2026); arthvan-media content/apps.json _global.post_weekdays
OK, NO, NA = "✅ Posted", "🔴 NOT POSTED", "—"
LATEST = ROOT / "logs" / "evening-latest.txt"
STATE = ROOT / "logs" / "evening.json"


def app_for(day: date) -> str:
    return "waypoint" if (day - APP_EPOCH).days % 2 == 0 else "scoremybiz"


def fetch_app_log(url: str = APP_LOG_URL) -> list:
    try:
        with urllib.request.urlopen(url, timeout=30, context=secrets.ssl_context()) as r:
            text = r.read().decode("utf-8", "replace")
    except Exception as e:                                                        # the card still goes out; the app rows say the log was unreadable
        print(f"app log not read: {secrets.scrub(str(e))[:120]}", flush=True)
        return []
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _later(cells: dict, due: datetime, now: datetime | None) -> dict:
    """A cell still NOT POSTED before its time is not missing yet (founder, 11 Dec 2026: 'Why all this red?', on a card GitHub sent at
    11:07 WAT instead of 21:03): it reads '⏳ due HH:MM WAT'."""
    if now is None or now >= due:
        return cells
    when = f"⏳ due {due.astimezone(WAT):%H:%M} WAT"
    return {k: (when if v == NO else v) for k, v in cells.items()}


def _app_rows(day: date, log: list, now: datetime | None = None) -> list:
    """Three rows for the app whose day it is: Reel, Post, Story. App posts go out on APP_POST_WEEKDAYS; on other days
    there are no app rows unless something did go out (a festival post), so a day off is never reported as NOT POSTED."""
    today = [e for e in log if e.get("date") == day.isoformat() and e.get("status") == "published"]
    posted = [e.get("app") for e in today if e.get("app") in APP_NAMES]
    if day.weekday() not in APP_POST_WEEKDAYS and not posted:
        return []
    app = posted[0] if posted else app_for(day)
    insta = {}
    for e in today:
        if e.get("app") == app and not e.get("channel") and isinstance(e.get("ids"), dict):
            insta.update(e["ids"])
    chan = {e["channel"] for e in today if e.get("channel")}
    name = APP_NAMES[app]
    cell = lambda ok: OK if ok else NO
    due = datetime(day.year, day.month, day.day, 15, 40, tzinfo=WAT)          # the app set goes out at 15:40 WAT
    return [(f"{name} Reel", _later({"YouTube": cell(APP_YT[app] in chan), "Instagram": cell(bool(insta.get("reel")))}, due, now)),
            (f"{name} Post", _later({"Instagram": cell(bool(insta.get("post"))), "Threads": cell("threads" in chan)}, due, now)),   # no LinkedIn: founder, 22 Oct 2026
            (f"{name} Story", _later({"Instagram": cell(bool(insta.get("story")))}, due, now))]


def _yt_cell(piece, now: datetime) -> str:
    if not piece or not piece.ids.get("yt_id"):
        return NO
    slot = piece.topic.get("slot_ist")                                    # an extra Reel publishes at its own time
    due = slots.utc_for(piece.publish_day, slot) if slot else slots.publish_at(piece.channel, piece.kind, piece.publish_day)
    return OK if now >= due or piece.ids.get("unlisted") else "⏳ scheduled"


def _short_cells(p, now: datetime) -> dict:
    ids = p.ids if p else {}
    if p and p.topic.get("adopted"):                                      # a video moved in from YouTube: no Instagram, Threads or LinkedIn files
        return {"YouTube": _yt_cell(p, now)}
    story = ids.get("ig_story_id") or ""
    skipped = story.startswith("skipped")
    if not ids.get("ig_reel_id"):
        ig = NO if (skipped or not story) else "🔴 Story only"
    elif skipped:
        ig = "✅ Reel (no Story: over 60 s)"
    else:
        ig = OK if story else "🔴 Reel only"
    cells = {"YouTube": _yt_cell(p, now), "Instagram": ig, "Threads": OK if ids.get("threads_id") else NO}
    if config.LINKEDIN_VIDEOS:
        cells["LinkedIn"] = OK if ids.get("linkedin_id") else NO
    return cells


def _channel_rows(day: date, now: datetime, root: Path) -> list:
    rows = []
    for key, label in (("sglearning", "SG-LEARNING"), ("arthvan", "SG-MYTH")):
        ch = CHANNELS[key]
        if day in slots.publish_dates(key, "long", day, 1):                  # includes the extra long days (slots.EXTRA_LONG_DAYS)
            p = pieces.load(slots.piece_id(day, key, "long"), root)
            rows.append((f"{label} long video", _later({"YouTube": _yt_cell(p, now)}, slots.publish_at(key, "long", day), now)))
        if day.weekday() in ch.short_days:
            cells = _short_cells(pieces.load(slots.piece_id(day, key, "short"), root), now)
            cells = _later({k: v for k, v in cells.items() if k == "YouTube"}, slots.publish_at(key, "short", day), now) | \
                _later({k: v for k, v in cells.items() if k != "YouTube"}, slots.utc_for(day, ch.ig_slot_ist), now)
            rows.append((f"{label} Short", cells))
        if key == "sglearning":                                           # extra Reels from the research cycle (founder, 29 Oct 2026)
            n = 1
            while (p := pieces.load(f"{day.isoformat()}-{key}-x{n}", root)) is not None:
                rows.append((f"{label} extra Reel {n} ({_wat(p.topic.get('slot_ist') or '00:00')} WAT)", _short_cells(p, now)))
                n += 1
    return rows


def _personal_row(day: date, log: list, now: datetime | None = None) -> tuple:
    done = any(e.get("date") == day.isoformat() and e.get("channel") == "linkedin_personal" and e.get("status") == "published" for e in log)
    return ("LinkedIn post", _later({"LinkedIn": OK if done else NO}, datetime(day.year, day.month, day.day, 8, 10, tzinfo=WAT), now))


WAT = timezone(timedelta(hours=1))


def _wat(hhmm_ist: str) -> str:
    """An India clock time as Lagos time (IST is 4 h 30 min ahead of WAT)."""
    h, m = (int(x) for x in hhmm_ist.split(":"))
    t = (h * 60 + m - 270) % (24 * 60)
    return f"{t // 60:02d}:{t % 60:02d}"


def tomorrow_plan(day: date) -> str:
    """What goes out tomorrow and when, in Lagos time (founder, 22 Oct 2026: a 21:00 WAT note on both bots)."""
    t = day + timedelta(days=1)
    app = APP_NAMES[app_for(t)]
    rows = [(_wat(CHANNELS["sglearning"].ig_slot_ist), "Instagram + Threads", "Learning with SG Reel and Story")]
    if t.weekday() in LINKEDIN_WEEKDAYS:
        rows.append(("08:10", "LinkedIn", "your post" + (" (document)" if t.weekday() == 2 else "") + ", reply in the first hour"))
    for key, label in (("sglearning", "Learning with SG"), ("arthvan", "SG-MYTH-WORLD")):
        ch = CHANNELS[key]
        if t in slots.publish_dates(key, "long", t, 1):
            rows.append((_wat(ch.long_publish_ist), "YouTube", f"{label} long video"))
    rows.append((_wat(CHANNELS["sglearning"].short_publish_ist), "YouTube", "Shorts on both channels"))
    if t.weekday() in APP_POST_WEEKDAYS:
        rows.append(("15:40", "Instagram + Threads + YouTube", f"{app} set (Reel, post, Story)"))
    rows.append((_wat(CHANNELS["arthvan"].ig_slot_ist), "Instagram + Threads", "SG-MYTH-WORLD Reel and Story"))
    from . import extra, trends                                           # here, not at the top: trends pulls in the whole pipeline
    n = trends.extras_today(t)
    if n:
        times = ", ".join(_wat(s) for s in extra.EXTRA_SLOTS_IST)
        rows.append((_wat(extra.EXTRA_SLOTS_IST[0]), "Instagram + Threads + YouTube",
                     f"up to {n} extra Learning with SG Reel{'s' if n > 1 else ''} from the research cycle (slots {times})"))
    rows.sort()
    return "\n".join([f"📅 Tomorrow {t.strftime('%a %d %b')} (Lagos time)"] + [f"   {hh}  {what}: {where}" for hh, where, what in rows])


def build(day: date | None = None, now: datetime | None = None, root: Path = ROOT, log: list | None = None, trials: list | None = None) -> str:
    day = day or today_ist()
    now = now or datetime.now(timezone.utc)
    log = fetch_app_log() if log is None else log
    rows = _app_rows(day, log, now) + _channel_rows(day, now, root) + ([_personal_row(day, log, now)] if day.weekday() in LINKEDIN_WEEKDAYS else [])
    missing = sum(1 for _r, cells in rows for v in cells.values() if v.startswith("🔴"))
    head = f"📋 Evening status {day.strftime('%a %d %b %Y')}" + (" — all posted ✅" if missing == 0 else f" — {missing} NOT POSTED 🔴")
    lines = [head, ""]
    for name, cells in rows:
        lines.append(name)
        lines += [f"   {k}: {v}" for k, v in cells.items()]
    lines += ["", tomorrow_plan(day)]
    from . import ads, credit, intro
    if (pend := intro.pending_lines(root, now)):
        lines += [""] + pend
    if (c := credit.line(day, root)):
        lines += ["", c]
    if (a := ads.card_line(root, day)):
        lines += [a]
    if trials:
        lines += [""] + trials
    return "\n".join(lines)


def card_day(now: datetime | None = None) -> date:
    """The day the 9 pm card reports: the founder's day in Lagos. The card goes out at 21:03 WAT, which is already 01:33 the next day in
    India, so keying on India's date (as before 23 Oct 2026) reported tomorrow's empty slots as NOT POSTED. A run delayed past midnight WAT
    still reports the day that just ended: before 05:00 WAT counts as the previous day. 11 Dec 2026: GitHub fired the 21:03 card at
    11:07 WAT the next morning and it reported the new day, all red; any run before 18:00 WAT is a late card for the day before."""
    from zoneinfo import ZoneInfo
    now = now or datetime.now(timezone.utc)
    lagos = now.astimezone(ZoneInfo("Africa/Lagos"))
    return lagos.date() if lagos.hour >= 18 else lagos.date() - timedelta(days=1)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    day = card_day()
    log = fetch_app_log()
    try:
        trials = trialcheck.lines(app_log=log)            # Trial Reels whose 72 hours ended: share by hand if Instagram did not
    except Exception as e:
        trials = [f"🧪 Trial Reels: not checked ({secrets.scrub(str(e))[:80]})"]
    text = build(day, log=log, trials=trials)
    print(text)
    if "--send" not in argv:
        return 0
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    LATEST.write_text(text, encoding="utf-8")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("sent") == day.isoformat():
        print("already sent today")
        return 0
    if telegram.send(text):
        STATE.write_text(json.dumps({"sent": day.isoformat()}))
        return 0
    print("telegram send failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
