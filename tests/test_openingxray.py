from types import SimpleNamespace

from engine import openingxray as ox


def _piece(scenes=3, timings=(0.0, 2.0, 5.0), clips=()):
    return SimpleNamespace(id="2027-01-04-arthvan-short", timings=list(timings), ids={"scene_clips": list(clips)},
                           script={"scenes": [{"vo": f"line {i}", "visual": {"type": "art", "prompt": f"picture {i}"}} for i in range(scenes)]})


def frames(level, moving=True):
    return [bytes([min(255, level + (k * 6 if moving else 0))]) * 100 for k in range(6)]


def test_a_bright_moving_well_scored_opening_passes():
    p = _piece()
    r = ox.check(p, None, {"opening": 8}, frames=frames(120))
    assert r["action"] == "pass" and not r["faults"]


def test_a_dark_opening_is_reworked_once_with_bright_pictures_then_posts_with_a_note():
    p = _piece()
    r = ox.check(p, None, {"opening": 8}, frames=frames(70))
    assert r["action"] == "rework" and r["scenes"] == [0, 1] and "dark" in r["faults"]
    assert ox.BRIGHT in p.script["scenes"][0]["visual"]["prompt"] and "picture 0" in p.script["scenes"][0]["visual"]["prompt"]
    assert ox.BRIGHT not in p.script["scenes"][2]["visual"]["prompt"]
    again = ox.check(p, None, {"opening": 8}, frames=frames(70))
    assert again["action"] == "pass" and "after the rework" in again["note"]


def test_a_weak_static_opening_gets_a_striking_moving_first_picture_and_his_clip_is_left_alone():
    p = _piece(clips=[0])
    r = ox.check(p, None, {"opening": 5, "opening_why": "slow"}, frames=frames(120, moving=False))
    assert set(r["faults"]) >= {"static"} and r["scenes"] == [1]
    assert ox.STRIKING in p.script["scenes"][1]["visual"]["prompt"] and p.script["scenes"][0]["visual"]["prompt"] == "picture 0"


def test_an_opening_that_is_only_his_clip_posts_with_a_note():
    p = _piece(timings=(0.0, 4.0, 6.0), clips=[0])
    r = ox.check(p, None, None, frames=frames(60))
    assert r["action"] == "pass" and "his clip" in r["note"]


def test_the_review_falls_back_to_gemini_with_the_same_pictures(monkeypatch):
    from engine import watch, gemini
    def broken(content):
        raise RuntimeError("credit balance is too low")
    seen = {}
    monkeypatch.setattr(watch, "_ask_claude", broken)
    monkeypatch.setattr(gemini, "generate", lambda model, body: seen.setdefault("body", body) and {"candidates": [{"content": {"parts": [{"text": '{"opening": 8}'}]}}]})
    out = watch._ask([{"type": "text", "text": "judge"}, {"type": "image", "source": {"media_type": "image/jpeg", "data": "QUJD"}}])
    assert out == '{"opening": 8}'
    parts = seen["body"]["contents"][0]["parts"]
    assert parts[0] == {"text": "judge"} and parts[1]["inline_data"] == {"mime_type": "image/jpeg", "data": "QUJD"}
