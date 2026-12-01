"""No video waits for the founder's opening clip (founder, 1 Dec 2026: 'do not wait for founder clip'), and a video with nothing to do
takes no place in a build (the same day: four builds in a row made nothing)."""
from datetime import date, datetime, timedelta, timezone

from engine import config, intro, pieces, produce
from engine.pieces import Piece


def P(day="2026-12-05", channel="arthvan", kind="short", status="planned"):
    return Piece(id=f"{day}-{channel}-{kind}", channel=channel, kind=kind, publish_day=date.fromisoformat(day), status=status,
                 script={"hook": "h?", "scenes": [{"vo": "x"}]})


def test_the_wait_is_off_in_the_live_settings():
    import re
    from pathlib import Path
    source = (Path(config.__file__)).read_text()                      # the file itself: the fixture in conftest turns the wait on for the tests
    assert re.search(r"^INTRO_WAIT = False\b", source, re.M)


def test_with_the_wait_off_no_intro_is_asked_for(monkeypatch):
    assert intro.enabled(P()) and intro.enabled(P(kind="long"))
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    assert not intro.enabled(P()) and not intro.enabled(P(kind="long"))


def test_a_piece_already_waiting_goes_up_plain_at_once_when_the_wait_is_off(tmp_path, monkeypatch):
    p = P(status="intro-wait")
    (tmp_path / "out" / p.id).mkdir(parents=True)
    pieces.save(p, tmp_path)
    long_before = intro.deadline_utc(p) - timedelta(days=2)
    assert intro.collect(p, None, tmp_path, now=long_before)[0] == "waiting"            # the wait on: nothing happens two days ahead
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    seen = []
    monkeypatch.setattr(intro, "_usable_clip", lambda root, piece: seen.append("clip?") or False)

    class Stop(Exception):
        pass

    def find(pc):
        raise Stop                                                                      # it went past the wait, to the upload path
    try:
        got = intro.collect(p, None, tmp_path, now=long_before, find=find)[0]
    except Stop:
        got = "past the wait"
    assert got != "waiting"


def test_finished_and_waiting_videos_take_no_place_in_a_build(tmp_path):
    day = date(2026, 12, 5)
    for kind, status in (("short", "intro-wait"), ("long", "voiced")):
        pieces.save(P(kind=kind, status=status), tmp_path)
    done = P(channel="sglearning", status="uploaded")
    pieces.save(done, tmp_path)
    assert produce._nothing_to_do(tmp_path, day, "arthvan", "short")
    assert produce._nothing_to_do(tmp_path, day, "sglearning", "short")
    assert not produce._nothing_to_do(tmp_path, day, "arthvan", "long")                 # voiced: it still has to be assembled
    assert not produce._nothing_to_do(tmp_path, day, "sglearning", "long")              # not made yet


def test_the_sweep_starts_for_a_waiting_piece_when_the_wait_is_off(tmp_path, monkeypatch):
    p = P(status="intro-wait")
    pieces.save(p, tmp_path)
    long_before = intro.deadline_utc(p) - timedelta(days=2)
    assert not intro.needed(tmp_path, long_before)                      # the wait on: nothing to do two days ahead
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    assert intro.needed(tmp_path, long_before)                          # the wait off: it goes up on the next sweep


def test_a_sweep_starts_no_new_video_after_its_time_is_up(tmp_path, monkeypatch):
    import time
    for day in ("2026-12-05", "2026-12-06", "2026-12-07"):
        pieces.save(P(day=day, status="intro-wait"), tmp_path)
    clock = iter([0, 10, 10 + intro.SWEEP_BUDGET_S + 1, 99999, 99999, 99999])
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    done = []
    monkeypatch.setattr(intro, "collect", lambda p, *a, **k: (done.append(p.id) or "uploaded-plain", p))
    monkeypatch.setattr(intro, "set_thumbs", lambda *a, **k: [])
    monkeypatch.setattr(intro, "scheduled", lambda *a, **k: [])
    got = dict(intro.sweep(tmp_path, None))
    assert done == ["2026-12-05-arthvan-short"]
    assert got["2026-12-06-arthvan-short"] == "next sweep" and got["2026-12-07-arthvan-short"] == "next sweep"


def test_with_the_wait_off_a_finished_video_goes_out_plain_and_nothing_is_asked(tmp_path, monkeypatch):
    """The third place the wait lived (1 Dec 2026: the switch and the sweep check were off, and Wednesday's two Shorts still said
    'waiting' because this step went on asking for the clip until an hour before the slot)."""
    p = P(status="intro-wait")
    long_before = intro.deadline_utc(p) - timedelta(days=2)
    asked = []
    monkeypatch.setattr(intro, "request", lambda *a, **k: asked.append(1))
    assert intro.before_upload(p, tmp_path, tmp_path, asked.append, long_before) == "wait" and asked
    asked.clear()
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    q = P(status="intro-wait")
    assert intro.before_upload(q, tmp_path, tmp_path, asked.append, long_before) == "plain" and not asked and q.ids["intro_skipped"]


def test_with_the_wait_off_scheduled_videos_are_not_asked_for_a_clip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    monkeypatch.setattr(intro, "scheduled", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not even look")))
    assert intro.ask_scheduled(tmp_path, lambda t: None) == []
