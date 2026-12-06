"""What is working on YouTube right now, from YouTube itself and not from our own Reels (founder, 7 Nov 2026: "don't research my reels,
research YouTube"). For each topic query: the most-viewed videos in India from the last 14 days, with views, length and channel, so
topic choices rest on what viewers are actually watching. Read-only. Costs 100 quota units a search.

python -m engine.ytresearch
"""
import json
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

from pathlib import Path

from . import youtube
from .config import ROOT

API = "https://www.googleapis.com/youtube/v3"
SMALL_CHANNEL = 100_000   # subscribers: a channel this size or smaller getting views on a topic is the evidence that counts for us
QUERIES = {
    "sglearning": ["paisa kaise bachaye", "share market kyun gira", "RBI EMI kam", "petrol diesel daam", "gold silver price kyun", "tax bachane ke tarike",
                   "bank FD interest", "mehngai kyun badh rahi", "UPI fraud", "SIP mutual fund"],
    "arthvan": ["mandir ka rahasya", "mahabharat ka sach", "ramayan ka sach", "shiv mandir rahasya", "bharat ka itihas rahasya", "kedarnath rahasya",
                "ancient india mystery", "ashoka ka itihas", "temple unsolved mystery", "pauranik katha sach"],
}


def _seconds(iso: str) -> int:
    import re
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


def search(token: str, q: str, since: datetime, call=youtube.call, n: int = 12, duration: str = "") -> list:
    """duration "short" keeps videos under four minutes (YouTube's own bucket): the Shorts and near-Shorts."""
    params = {"part": "snippet", "type": "video", "order": "viewCount", "regionCode": "IN", "relevanceLanguage": "hi", "maxResults": n,
              "publishedAfter": since.strftime("%Y-%m-%dT%H:%M:%SZ"), "q": q}
    if duration:
        params["videoDuration"] = duration
    status, _h, body = call("GET", f"{API}/search?" + urllib.parse.urlencode(params), token)
    if status != 200:
        return [{"error": status, "q": q, "why": str(body)[:160]}]
    ids = [i["id"]["videoId"] for i in body.get("items", [])]
    if not ids:
        return []
    status, _h, vids = call("GET", f"{API}/videos?part=statistics,contentDetails,snippet&id={','.join(ids)}", token)
    out = []
    for v in (vids.get("items") or []) if status == 200 else []:
        out.append({"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"], "views": int(v["statistics"].get("viewCount", 0)),
                    "seconds": _seconds(v["contentDetails"].get("duration", "")), "published": v["snippet"]["publishedAt"][:10], "q": q})
    return sorted(out, key=lambda r: -r["views"])


def trending(token: str, call=youtube.call, n: int = 50, region: str = "IN") -> list:
    """What is on YouTube's own trending chart in India right now, any subject (founder, 24 Nov 2026: "search viral reels ... irrespective of
    chosen topic"). One quota unit. Same row shape as search(); [] when the chart cannot be read."""
    status, _h, body = call("GET", f"{API}/videos?part=statistics,contentDetails,snippet&chart=mostPopular&regionCode={region}&maxResults={n}", token)
    if status != 200:
        return []
    out = []
    for v in body.get("items") or []:
        out.append({"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"], "views": int(v["statistics"].get("viewCount", 0)),
                    "seconds": _seconds(v["contentDetails"].get("duration", "")), "published": v["snippet"]["publishedAt"][:10], "q": f"trending in {region}", "region": region})
    return sorted(out, key=lambda r: -r["views"])


def subscribers(token: str, channel_ids: list, call=youtube.call) -> dict:
    """{channel id: subscribers} for up to 50 channels (one quota unit); a hidden count is left out."""
    ids = sorted(set(channel_ids))[:50]
    if not ids:
        return {}
    status, _h, body = call("GET", f"{API}/channels?part=statistics&id={','.join(ids)}", token)
    return {c["id"]: int(c["statistics"]["subscriberCount"]) for c in (body.get("items") or []) if "subscriberCount" in c.get("statistics", {})} \
        if status == 200 else {}


def measure_topic(token: str, topic: str, q: str, since: datetime, call=youtube.call, small: int = SMALL_CHANNEL) -> dict:
    """How one candidate topic is doing on YouTube in Hindi (founder, 6 Dec 2026: "Are these most searched viewed viral videos or interesting
    topics?", "Yes measure topics"): the most-viewed video on it, how many passed 1 lakh views, and the best result from a small channel,
    because a big channel's number says little about what a channel of our size can get. 101 quota units."""
    status, _h, body = call("GET", f"{API}/search?" + urllib.parse.urlencode(
        {"part": "snippet", "type": "video", "order": "viewCount", "regionCode": "IN", "relevanceLanguage": "hi", "maxResults": 15,
         "publishedAfter": since.strftime("%Y-%m-%dT%H:%M:%SZ"), "q": q}), token)
    if status != 200:
        return {"topic": topic, "q": q, "error": status, "why": str(body)[:160]}
    ids = [i["id"]["videoId"] for i in body.get("items", [])]
    rows = []
    if ids:
        status, _h, vids = call("GET", f"{API}/videos?part=statistics,contentDetails,snippet&id={','.join(ids)}", token)
        for v in (vids.get("items") or []) if status == 200 else []:
            rows.append({"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"], "channel_id": v["snippet"]["channelId"],
                         "views": int(v["statistics"].get("viewCount", 0)), "seconds": _seconds(v["contentDetails"].get("duration", ""))})
    rows.sort(key=lambda r: -r["views"])
    subs = subscribers(token, [r["channel_id"] for r in rows], call)
    for r in rows:
        r["subs"] = subs.get(r["channel_id"])
    longs = [r for r in rows if r["seconds"] >= 240]
    little = [r for r in rows if r["subs"] is not None and r["subs"] <= small]
    return {"topic": topic, "q": q, "videos": len(rows), "top": rows[0] if rows else None, "over_1_lakh": sum(r["views"] >= 100_000 for r in rows),
            "top_long": longs[0] if longs else None, "top_small": little[0] if little else None, "rows": rows}


def measure(channel: str, path: Path, days: int = 30, limit: int = 20, call=youtube.call, token_fn=youtube.access_token, now=None) -> list:
    """Measures the first `limit` candidates of `channel` in the candidates file (each search costs 100 quota units of the 10,000 a day the
    uploads also live on, so the list is capped)."""
    cands = json.loads(Path(path).read_text()).get(channel, [])[:limit]
    token = token_fn(channel)
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    out = []
    for c in cands:
        r = measure_topic(token, c["topic"], c["q"], since, call)
        out.append(r)
        if r.get("error"):                                                # quota gone or the key refused: stop, never burn the uploads' share
            break
    return out


def measure_table(channel: str, results: list, days: int) -> str:
    def cell(r):
        return f"{r['views']:>9} {r['seconds']:>5}s {str(r.get('subs') or '?'):>9} subs | {r['channel'][:20]:<20} | {r['title'][:70]}" if r else "-"
    lines = [f"=== {channel}: candidate topics, Hindi videos in India, last {days} days, sorted by the best small-channel result"]
    good = [r for r in results if not r.get("error")]
    for r in sorted(good, key=lambda r: -((r["top_small"] or {}).get("views", 0))):
        lines += [f"## {r['topic']}  (q: {r['q']}; {r['videos']} videos, {r['over_1_lakh']} over 1 lakh)",
                  f"   top       {cell(r['top'])}", f"   top long  {cell(r['top_long'])}", f"   top small {cell(r['top_small'])}"]
    lines += [f"!! {r['topic']}: search failed {r['error']} {r.get('why', '')}" for r in results if r.get("error")]
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--measure":                                  # python -m engine.ytresearch --measure <channel> [limit] [days]
        channel = argv[1]
        limit = int(argv[2]) if len(argv) > 2 else 20
        days = int(argv[3]) if len(argv) > 3 else 30
        results = measure(channel, ROOT / "content" / "topic-candidates.json", days, limit)
        print(measure_table(channel, results, days), flush=True)
        print("JSON " + json.dumps([{k: v for k, v in r.items() if k != "rows"} for r in results], ensure_ascii=False), flush=True)
        return 0
    since = datetime.now(timezone.utc) - timedelta(days=14)
    for ch, queries in QUERIES.items():
        token = youtube.access_token(ch)
        seen, rows = set(), []
        for q in queries:
            for r in search(token, q, since):
                if r.get("error"):
                    print(f"{ch}: search failed {r}", flush=True)
                    break
                if r["id"] not in seen:
                    seen.add(r["id"]); rows.append(r)
        rows.sort(key=lambda r: -r["views"])
        print(f"=== {ch}: top viewed Hindi videos in India, last 14 days (views | seconds | channel | title | query)", flush=True)
        for r in rows[:25]:
            print(f"{r['views']:>9} | {r['seconds']:>5} | {r['channel'][:22]:<22} | {r['title'][:80]} | {r['q']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
