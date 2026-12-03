"""Reach of each recent video, read from YouTube itself (founder, 3 Dec 2026: 'do analytics yourself from youtube analytics', after the
ads stopped and Shorts fell to 8, 6 and 14 views). For every video of the last DAYS days on both channels:

  now          views, likes and comments as YouTube's public counter shows them this minute (no delay)
  watched      share of the video watched and average seconds (YouTube Analytics, about two days behind)
  found by     where the views came from: Shorts feed, browse, suggested, search, channel page, advertising, external
  shown        how often the thumbnail was shown and how often it was clicked, when the API gives it (it is asked for and the answer,
               or the refusal, is printed: Studio's Reach tab has these numbers, the API did not for a long time)

Read-only. python -m engine.ytreach [days]
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import pieces, youtube
from .config import CHANNELS, ROOT
from .ytwatch import query

DAYS = 8
DATA = "https://www.googleapis.com/youtube/v3/videos?part=statistics,status&id="
SHOWN = "videoThumbnailImpressions,videoThumbnailImpressionsClickRate"


def recent(root: Path, channel: str, today: date, days: int = DAYS) -> list:
    out = [p for p in pieces.list_all(root) if p.channel == channel and p.ids.get("yt_id") and today - timedelta(days=days) <= p.publish_day <= today]
    return sorted(out, key=lambda p: (p.publish_day, p.kind))


def counters(token: str, ids: list, call=youtube.call) -> dict:
    """{video id: {"views", "likes", "comments", "privacy"}} from the public counter: live, not two days behind."""
    out = {}
    for i in range(0, len(ids), 50):
        status, _h, body = call("GET", DATA + ",".join(ids[i:i + 50]), token)
        for v in (body.get("items") or []) if status == 200 else []:
            s = v.get("statistics") or {}
            out[v["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0)),
                            "privacy": (v.get("status") or {}).get("privacyStatus", "")}
    return out


def one(token: str, video_id: str, start: date, end: date, call=youtube.call) -> dict:
    span = {"startDate": start.isoformat(), "endDate": end.isoformat(), "filters": f"video=={video_id}"}
    watched = query(token, {**span, "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,shares"}, call)
    found = query(token, {**span, "dimensions": "insightTrafficSourceType", "metrics": "views", "sort": "-views"}, call)
    shown = query(token, {**span, "metrics": SHOWN}, call)
    return {"watched": watched[0] if watched else [], "found": found, "shown": shown[0] if shown else []}


def lines(name: str, rows: list) -> list:
    out = [f"=== {name}"]
    for r in rows:
        w, now = r["watched"], r["now"]
        if w and w[0] != "error":
            seen = f"{int(w[0])} views in Analytics, {float(w[3]):.0f}% watched, {int(w[2])} s on average, +{int(w[4])} subscribers, {int(w[5])} shares"
        else:
            seen = "no Analytics rows yet (about two days behind)"
        found = ", ".join(f"{f[0]} {int(f[1])}" for f in r["found"][:6] if f and f[0] != "error") or "none yet"
        s = r["shown"]
        shown = (f"thumbnail shown {int(s[0])} times, clicked {float(s[1]) * 100:.1f}%" if s and s[0] != "error"
                 else f"thumbnail figures not given by the API ({str(s[2])[:70] if len(s) > 2 else 'no rows'})")
        out += [f"{r['id']} [{now.get('privacy', '?')}] {r['title'][:60]}",
                f"   now: {now.get('views', '?')} views, {now.get('likes', '?')} likes, {now.get('comments', '?')} comments",
                f"   watched: {seen}", f"   found by: {found}", f"   shown: {shown}"]
    return out


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    days = int(args[0]) if args else DAYS
    today = date.today()
    report = {}
    for ch, cfg in CHANNELS.items():
        token = youtube.access_token(ch)
        ps = recent(ROOT, ch, today, days)
        now = counters(token, [p.ids["yt_id"] for p in ps])
        rows = [{"id": p.id, "yt": p.ids["yt_id"], "title": ((p.script or {}).get("captions", {}).get("youtube", {}) or {}).get("title", ""),
                 "now": now.get(p.ids["yt_id"], {}), **one(token, p.ids["yt_id"], p.publish_day, today)} for p in ps]
        report[ch] = rows
        print("\n".join(lines(cfg.name if hasattr(cfg, "name") else ch, rows)), flush=True)
    (ROOT / "logs" / "reach.json").write_text(json.dumps({"day": today.isoformat(), **report}, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
