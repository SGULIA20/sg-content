"""scripts/post_film.py: a finished film goes to YouTube (synthetic flag) and Instagram once each (founder, 28 Dec 2026: 'Build setup')."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import post_film  # noqa: E402

NOW = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
META = {"channel": "arthvan", "title": "Kuldhara ka shraap sach hai?", "description": "Lok-katha.", "tags": ["kuldhara"],
        "ig_caption": "Raat Ke Raaz", "hashtags": ["#kuldhara"]}


class YT:
    def __init__(self): self.uploads = []
    def access_token(self, ch, env=None): return "t"
    def upload(self, tok, path, meta): self.uploads.append(meta); return "vid1"
    def set_thumbnail(self, *a): return True


class IG:
    DEFAULT_REPO, THUMB_OFFSET_MS, TRIAL_GRADUATION = "SGULIA20/sg-content", 1000, "SS_PERFORMANCE"
    def __init__(self, secs=137.0): self.secs, self.posts = secs, []
    def mp4_seconds(self, p): return self.secs
    def _create_and_publish(self, ig_id, tok, params, label, call, sleep): self.posts.append(params); return "ig1"
    def call(self, *a): return {"permalink": "https://instagram.com/reel/x"}


class TG:
    def __init__(self): self.sent = []
    def send(self, text, env=None): self.sent.append(text); return True


def _folder(tmp_path, monkeypatch):
    monkeypatch.setattr(post_film, "ROOT", tmp_path)
    monkeypatch.setattr(post_film.secrets, "get", lambda k, env=None: "x")
    f = tmp_path / "films" / "ep"
    f.mkdir(parents=True)
    (f / "meta.json").write_text(json.dumps(META))
    (f / "film.mp4").write_bytes(b"0")
    return f


def test_posts_once_with_the_ai_flag_and_a_trial_reel(tmp_path, monkeypatch):
    f = _folder(tmp_path, monkeypatch)
    yt, ig, tg = YT(), IG(), TG()
    assert post_film.main([str(f)], now=NOW, yt=yt, ig=ig, tg=tg) == 0
    st = yt.uploads[0]["status"]
    assert st["containsSyntheticMedia"] is True and st["privacyStatus"] == "private" and st["publishAt"] == "2026-12-28T20:20:00Z"
    assert "AI film" in yt.uploads[0]["snippet"]["description"] and "Kevin MacLeod" in yt.uploads[0]["snippet"]["description"]
    p = ig.posts[0]
    assert "SS_PERFORMANCE" in p["trial_params"] and "share_to_feed" not in p and p["video_url"].endswith("/main/films/ep/film.mp4")
    assert "youtu.be/vid1" in tg.sent[0]
    assert post_film.main([str(f)], now=NOW, yt=yt, ig=ig, tg=tg) == 0       # a re-run posts nothing again
    assert len(yt.uploads) == 1 and len(ig.posts) == 1


def test_a_film_over_three_minutes_is_refused(tmp_path, monkeypatch):
    f = _folder(tmp_path, monkeypatch)
    yt, ig = YT(), IG(secs=190.0)
    assert post_film.main([str(f)], now=NOW, yt=yt, ig=ig, tg=TG()) == 1
    assert not yt.uploads and not ig.posts


def test_a_posted_film_is_taken_down_from_both(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import take_down
    f = tmp_path / "films" / "ep"
    f.mkdir(parents=True)
    (f / "meta.json").write_text(json.dumps(META))
    (f / "posted.json").write_text(json.dumps({"youtube": "vid1", "instagram": "123"}))
    calls = []
    monkeypatch.setattr(take_down, "ROOT", tmp_path)
    monkeypatch.setattr(take_down, "hide_or_delete", lambda ch, vid: calls.append((ch, vid)) or "deleted")
    monkeypatch.setattr(take_down.instagram, "call", lambda m, path, tok: calls.append((m, path)) or {})
    monkeypatch.setattr(take_down.secrets, "get", lambda k, env=None: "x")
    assert take_down.main(["films/ep"]) == 0
    assert calls == [("arthvan", "vid1"), ("DELETE", "/123")]
    assert json.loads((f / "posted.json").read_text())["taken_down"]["youtube"] == "deleted"


def test_a_film_for_a_later_day_schedules_youtube_now_and_instagram_waits_for_that_day(tmp_path, monkeypatch):
    f = _folder(tmp_path, monkeypatch)
    (f / "meta.json").write_text(json.dumps({**META, "publish_at": "2026-12-30T14:30:00Z"}))
    yt, ig, tg = YT(), IG(), TG()
    assert post_film.main([str(f)], now=NOW, yt=yt, ig=ig, tg=tg) == 0
    assert yt.uploads[0]["status"]["publishAt"] == "2026-12-30T14:30:00Z" and not ig.posts and "Instagram waits" in tg.sent[0]
    day = datetime(2026, 12, 30, 14, 20, tzinfo=timezone.utc)
    assert post_film.main([str(f)], now=day, yt=yt, ig=ig, tg=tg) == 0       # on the day: the Reel goes, YouTube is not uploaded again
    assert len(yt.uploads) == 1 and len(ig.posts) == 1 and "instagram.com/reel/x" in tg.sent[1]


def test_replace_uploads_the_new_file_on_schedule_and_parks_the_old_one_private(tmp_path, monkeypatch):
    f = _folder(tmp_path, monkeypatch)
    (f / "meta.json").write_text(json.dumps({**META, "publish_at": "2027-01-06T14:30:00Z"}))
    (f / "posted.json").write_text(json.dumps({"youtube": "old1", "youtube_public_at": "2027-01-06T14:30:00Z", "replace": True}))
    yt, parked = YT(), []
    yt.unschedule = lambda tok, vid: parked.append(vid) or True
    assert post_film.main([str(f)], now=NOW, yt=yt, ig=IG(), tg=TG()) == 0
    done = json.loads((f / "posted.json").read_text())
    assert done["youtube"] == "vid1" and done["replaced"] == "old1" and "replace" not in done and parked == ["old1"]
    assert "instagram" not in done                                            # Instagram still waits for its day
