"""engine/igreplies.py: automatic Hinglish replies on boosted Reels only (founder, 1 Jan 2027)."""
from datetime import datetime, timezone
import pytest
from engine import igreplies, instagram, writer


@pytest.fixture(autouse=True)
def _no_real_spend_log(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "LOGS_DIR", tmp_path)       # the reply cost log of a test run never lands in the repo's logs

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)
ENV = {"META_ACCESS_TOKEN": "m", "META_AD_ACCOUNT_ID": "1", "IG_ACCESS_TOKEN": "t", "IG_USER_ID": "me"}


class Msg:
    def __init__(self, text): self.content, self.usage, self.stop_reason = [type("B", (), {"type": "text", "text": text})()], None, "end"


class Client:
    def __init__(self, answers): self.answers, self.messages = answers, self
    def create(self, **k):
        text = k["messages"][0]["content"].split("Comment by ")[1]
        return Msg(next(v for key, v in self.answers.items() if key in text))


def meta(method, path, token, params=None):
    assert method == "GET"
    return {"data": [{"creative": {"effective_instagram_media_id": "boosted"}}]}


class IG:
    def __init__(self, fail=None, media=None): self.posts, self.fail, self.media = [], fail, media or []
    def __call__(self, method, path, token, params=None):
        if path == "/me/media":
            return {"data": self.media}
        if method == "POST":
            if self.fail:
                raise instagram.InstagramError(self.fail)
            self.posts.append((path, params["message"])); return {"id": "r"}
        if path in ("/boosted", "/trial"):
            return {"caption": "Noah ki kashti", "permalink": "https://instagram.com/reel/n", "username": "sanjeev_gulia"}
        assert path in ("/boosted/comments", "/trial/comments"), "only boosted and trial Reels are read"
        return {"data": [
            {"id": "c1", "text": "Wah kya baat hai", "timestamp": "2027-01-02T08:00:00+0000", "username": "a"},
            {"id": "c2", "text": "buy followers cheap", "timestamp": "2027-01-02T08:00:00+0000", "username": "b"},
            {"id": "c3", "text": "yeh sab politics hai", "timestamp": "2027-01-02T08:00:00+0000", "username": "c"},
            {"id": "c4", "text": "mera comment", "timestamp": "2027-01-02T08:00:00+0000", "username": "sanjeev_gulia"},
            {"id": "c5", "text": "purana", "timestamp": "2026-12-20T08:00:00+0000", "username": "d"}]}


def test_replies_once_skips_spam_and_tells_the_founder_about_risky_comments(tmp_path):
    ig, told = IG(), []
    c = Client({"Wah": "Shukriya! Aapko kaunsi kahani sabse achhi lagi?", "buy": "SKIP", "politics": "RISKY"})
    r = igreplies.run(ENV, NOW, call=ig, meta_call=meta, client=c, notify=told.append, state_path=tmp_path / "s.json")
    assert r["replied"] == 1 and r["risky"] == 1
    assert ig.posts == [("/c1/replies", "Shukriya! Aapko kaunsi kahani sabse achhi lagi?")]
    assert len(told) == 1 and "politics" in told[0]
    igreplies.run(ENV, NOW, call=ig, meta_call=meta, client=c, notify=told.append, state_path=tmp_path / "s.json")
    assert len(ig.posts) == 1 and len(told) == 1                           # each comment once


def test_without_the_reply_permission_nothing_is_posted_and_he_is_told_once_a_day(tmp_path):
    told = []
    c = Client({"Wah": "Shukriya!", "buy": "SKIP", "politics": "RISKY"})
    ig = IG(fail="HTTP 403: (#10) Application does not have permission")
    igreplies.run(ENV, NOW, call=ig, meta_call=meta, client=c, notify=told.append, state_path=tmp_path / "s.json")
    igreplies.run(ENV, NOW, call=ig, meta_call=meta, client=c, notify=told.append, state_path=tmp_path / "s.json")
    assert sum("may not reply" in t for t in told) == 1 and not ig.posts


def test_no_boosted_reels_means_no_replies(tmp_path):
    ig = IG()
    r = igreplies.run(ENV, NOW, call=ig, meta_call=lambda *a, **k: {"data": []}, client=Client({}), notify=print,
                      state_path=tmp_path / "s.json")
    assert r["replied"] == 0 and not ig.posts


def test_without_a_claude_client_the_reply_is_written_by_gemini(monkeypatch):
    from engine import gemini
    seen = {}
    monkeypatch.setattr(gemini, "generate", lambda model, body, key=None, post=None: seen.update(model=model, body=body) or
                        {"candidates": [{"content": {"parts": [{"text": "Shukriya! Aapko kaunsi kahani pasand aayi?"}]}}]})
    assert igreplies.draft({"username": "a", "text": "Wah"}, "Noah") == "Shukriya! Aapko kaunsi kahani pasand aayi?"
    assert seen["model"].startswith("gemini") and "Wah" in seen["body"]["contents"][0]["parts"][0]["text"]


def test_trial_reels_are_answered_too_and_feed_reels_are_not(tmp_path):
    media = [{"id": "trial", "timestamp": "2027-01-01T08:00:00+0000", "media_product_type": "REELS", "is_shared_to_feed": False},
             {"id": "feed", "timestamp": "2027-01-01T08:00:00+0000", "media_product_type": "REELS", "is_shared_to_feed": True},
             {"id": "old", "timestamp": "2026-12-01T08:00:00+0000", "media_product_type": "REELS", "is_shared_to_feed": False}]
    ig = IG(media=media)
    c = Client({"Wah": "Shukriya!", "buy": "SKIP", "politics": "RISKY"})
    nometa = lambda *a, **k: {"data": []}
    r = igreplies.run(ENV, NOW, call=ig, meta_call=nometa, client=c, notify=lambda t: None, state_path=tmp_path / "s.json")
    assert r["replied"] == 1 and ig.posts == [("/c1/replies", "Shukriya!")]
    import json
    assert json.loads((tmp_path / "ig-reels.json").read_text())["trial"] == ["trial"]
