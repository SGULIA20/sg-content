"""engine/ytreach.py: each recent video's reach read from YouTube (founder, 3 Dec 2026: 'do analytics yourself from youtube analytics')."""
from datetime import date

from engine import pieces, ytreach
from engine.pieces import Piece


def test_recent_takes_uploaded_videos_of_the_last_days(tmp_path):
    for day, yt in (("2026-12-02", "a"), ("2026-11-20", "old"), ("2026-12-01", None)):
        p = Piece(id=f"{day}-arthvan-short", channel="arthvan", kind="short", publish_day=date.fromisoformat(day), status="posted")
        if yt:
            p.ids["yt_id"] = yt
        pieces.save(p, tmp_path)
    assert [p.ids["yt_id"] for p in ytreach.recent(tmp_path, "arthvan", date(2026, 12, 3))] == ["a"]


def test_the_report_gives_live_views_watch_share_sources_and_says_when_impressions_are_refused():
    def call(method, url, token, **kw):
        if "youtube/v3/videos" in url:
            return 200, {}, {"items": [{"id": "a", "statistics": {"viewCount": "14", "likeCount": "1"}, "status": {"privacyStatus": "public"}}]}
        if "videoThumbnailImpressions" in url:
            return 400, {}, {"error": "Unknown identifier (videoThumbnailImpressions)"}
        if "insightTrafficSourceType" in url:
            return 200, {}, {"rows": [["SHORTS", 9], ["YT_CHANNEL", 3]]}
        return 200, {}, {"rows": [[12, 5, 21, 38.5, 0, 1]]}
    now = ytreach.counters("t", ["a"], call)
    assert now["a"] == {"views": 14, "likes": 1, "comments": 0, "privacy": "public"}
    row = {"id": "2026-12-02-arthvan-short", "title": "Ramayan", "now": now["a"], **ytreach.one("t", "a", date(2026, 12, 2), date(2026, 12, 3), call)}
    text = "\n".join(ytreach.lines("SG-MYTH-WORLD", [row]))
    assert "now: 14 views" in text and "38% watched" in text and "SHORTS 9" in text and "not given by the API" in text
