"""Pictures are painted once, and never for a scene the founder's own clip covers (founder, 1 Dec 2026: 'Expenses are so much even
we are not drawing images now ... do job perfectly in one time ... retrying again and again wasting money')."""
import subprocess
from datetime import date, datetime, timedelta, timezone

from engine import intro, pipeline, storyframe, watch
from engine.pieces import Piece


def P(day="2026-12-05", channel="arthvan", kind="short", n=4, **topic):
    scenes = [{"vo": f"line {i}", "label": "legend", "visual": {"type": "art", "prompt": f"picture {i}"}} for i in range(n)]
    return Piece(id=f"{day}-{channel}-{kind}", channel=channel, kind=kind, publish_day=date.fromisoformat(day), topic=dict(topic),
                 script={"hook": "h?", "title": "t", "scenes": scenes})


def _clip(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=720x1280:d=3:r=30", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def test_a_new_style_short_waits_for_his_clips_until_the_evening_before(tmp_path, monkeypatch):
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path)
    p = P()
    slot = intro.earliest_slot_utc(p)
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=30))
    assert pipeline.clips_wait(p) == slot - timedelta(hours=pipeline.CLIPS_WAIT_HOURS)
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=19))
    assert pipeline.clips_wait(p) is None                                       # none came: it is painted now, once
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=30))
    _clip(tmp_path / p.id / "01.mp4")
    assert pipeline.clips_wait(p) is None                                       # his clips are in: nothing to wait for


def test_only_ordinary_new_style_shorts_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path)
    monkeypatch.setattr(pipeline, "_now", lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert pipeline.clips_wait(P()) is not None
    assert pipeline.clips_wait(P(kind="long")) is None
    assert pipeline.clips_wait(P(day="2026-12-01")) is None                     # made before the playbook: as before
    assert pipeline.clips_wait(P(channel="sglearning", news=True)) is None      # a news Short goes out the same day


def test_no_picture_is_painted_for_a_scene_his_clip_covers(tmp_path, monkeypatch):
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "scenes")
    p = P()
    _clip(tmp_path / "scenes" / p.id / "00.mp4")
    _clip(tmp_path / "scenes" / p.id / "02.mp4")
    assert pipeline.clip_scenes(p) == {0, 2}

    class D:
        cast_refs = None
    jobs = pipeline.picture_jobs(p, D())
    assert len(jobs) == 3 and "picture 1" in jobs[0][0] and "picture 3" in jobs[1][0]       # scenes 1 and 3, and the thumbnail picture
    painted = []

    class Deps:
        cartoon = None
        def paint(self, *a, **k):
            painted.append(a)
            raise AssertionError("a covered scene must not be painted")
    out = tmp_path / "out"
    out.mkdir()
    still = pipeline._visual_for(p, 0, p.script["scenes"][0], Deps(), out, (1080, 1920))
    assert still == out / "visual00.png" and still.stat().st_size > 5_000 and not painted


def test_the_review_does_not_redraw_a_scene_his_clip_covers():
    p = P()
    p.ids["scene_clips"] = [0, 2]
    r = {"issues": [{"frame": 0, "fix": "make the doll bigger"}, {"frame": 1, "fix": "show the crowd"}], "scene_of_frame": {0: 2, 1: 3}, "opening": 4}
    assert watch.redraw(p, r) == [3]                                            # scene 2 and the weak opening (scene 0) are his clips
    assert p.ids["redraw_asks"] == [{"scene": 3, "prompt": "picture 3. show the crowd"}]      # he is sent the prompt; nothing is repainted
    assert p.script["scenes"][3]["visual"]["prompt"] == "picture 3" and p.script["scenes"][0]["visual"]["prompt"] == "picture 0"


def test_a_short_waiting_for_clips_takes_no_place_in_a_run(tmp_path, monkeypatch):
    from engine import pieces, produce
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "scenes")
    p = P()
    p.status = "voiced"
    pieces.save(p, tmp_path)
    slot = intro.earliest_slot_utc(p)
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=40))
    assert produce._waits_for_clips(tmp_path, p.publish_day, "arthvan", "short")
    assert not produce._waits_for_clips(tmp_path, p.publish_day, "arthvan", "long")
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=10))
    assert not produce._waits_for_clips(tmp_path, p.publish_day, "arthvan", "short")       # the wait is over: it is painted in this run


def test_a_new_style_long_waits_for_his_yes_on_the_script_until_30_hours_before_its_slot(tmp_path, monkeypatch):
    """Founder, 2 Dec 2026: the script is sent to him as text before anything is voiced or painted."""
    from engine import pieces, produce
    p = P(kind="long", day="2026-12-08")
    slot = intro.earliest_slot_utc(p)
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=100))
    assert pipeline.script_wait(p) == slot - timedelta(hours=pipeline.SCRIPT_OK_HOURS)
    assert pipeline.script_wait(P(kind="long", day="2026-12-01")) is None            # made before the playbook: as before
    assert pipeline.script_wait(P(kind="short", day="2026-12-08")) is None           # a Short waits for clips, not for this
    p.status = "written"
    pieces.save(p, tmp_path)
    assert produce._waits_for_script_ok(tmp_path, p.publish_day, "arthvan", "long")
    p.topic["script_ok"] = True                                                      # his yes
    pieces.save(p, tmp_path)
    assert pipeline.script_wait(p) is None and not produce._waits_for_script_ok(tmp_path, p.publish_day, "arthvan", "long")
    q = P(kind="long", day="2026-12-08")
    monkeypatch.setattr(pipeline, "_now", lambda: slot - timedelta(hours=29))
    assert pipeline.script_wait(q) is None                                           # no yes came: it is made as written, the day is not missed


def test_no_thumbnail_is_painted_for_a_long_whose_thumbnail_he_already_sent(tmp_path):
    """Founder, 10 Dec 2026: 'do 2 and 3': the engine painted a thumbnail and his own replaced it at the upload."""
    from types import SimpleNamespace as NS
    from engine import pipeline
    (tmp_path / "inbox" / "thumb").mkdir(parents=True)
    long_p = NS(id="2026-12-14-sglearning-long", kind="long")
    assert pipeline.founder_thumb(long_p, tmp_path) is None
    (tmp_path / "inbox" / "thumb" / f"{long_p.id}.jpg").write_bytes(b"x" * 5000)
    assert pipeline.founder_thumb(long_p, tmp_path) == tmp_path / "inbox" / "thumb" / f"{long_p.id}.jpg"
    out = tmp_path / "out" / long_p.id
    out.mkdir(parents=True)
    assert pipeline._thumb(long_p, None, out) == out / "thumb.jpg" and (out / "thumb.jpg").read_bytes() == b"x" * 5000
    short_p = NS(id="2026-12-14-sglearning-short", kind="short")
    (tmp_path / "inbox" / "thumb" / f"{short_p.id}.jpg").write_bytes(b"x" * 5000)
    assert pipeline.founder_thumb(short_p, tmp_path) is None             # a Short's cover is made as before


def test_a_piece_keeps_the_voice_it_was_first_voiced_in(monkeypatch):
    """Founder, 10 Dec 2026 ('Drop voice C'): the pool changed, but a piece already voiced in C must never be voiced again."""
    import inspect
    from engine import pipeline
    src = inspect.getsource(pipeline)
    assert 'voice_id = piece.topic.get("voice") or (voice.pick(piece.id)' in src
    import json
    pool = json.load(open("content/voice.json"))["pool"]
    assert "voice_1kn3blc2u13l" not in pool and len(pool) == 2


def test_a_long_shows_each_painted_picture_for_two_lines(tmp_path, monkeypatch):
    """Founder, 13 Dec 2026 ('Do all'): a long's painted picture stays on screen for two lines, about half its picture bill."""
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "scenes")
    p = P(day="2026-12-31", kind="long", n=7)                                     # no thumbnail of his for this day: one is painted
    assert pipeline.shared_scenes(p) == {1: 0, 3: 2, 5: 4}
    _clip(tmp_path / "scenes" / p.id / "02.mp4")                                  # his clip is never shared, nor paired over
    assert pipeline.shared_scenes(p) == {1: 0, 4: 3, 6: 5}
    assert pipeline.shared_scenes(P(n=7)) == {}                                   # a Short keeps one picture a line

    class D:
        cast_refs = None
    prompts = [j[0] for j in pipeline.picture_jobs(p, D())]
    assert len(prompts) == 4 and [s.split()[1] for s in prompts[:3]] == ["0", "3", "5"]          # and the thumbnail picture
    painted = []

    class Deps:
        cartoon = None
        cast_refs = None
        def paint(self, full, out, aspect=None, refs=None):
            painted.append(full); out.write_bytes(b"png"); return out
    out = tmp_path / "out"
    out.mkdir()
    first = pipeline._visual_for(p, 0, p.script["scenes"][0], Deps(), out, (1920, 1080))
    assert pipeline._visual_for(p, 1, p.script["scenes"][1], Deps(), out, (1920, 1080)) == first and len(painted) == 1


def test_the_picture_check_never_repaints_a_shared_picture_for_its_second_line(tmp_path, monkeypatch):
    from engine import picturefix
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "scenes")
    monkeypatch.setattr(picturefix, "plan", lambda piece, ask: {})
    p = P(kind="long", n=2)
    seen = []
    monkeypatch.setattr(picturefix, "check", lambda piece, pics, ask: seen.extend(i for i, _p, _v in pics) or [])
    pic = tmp_path / "visual00.png"
    from PIL import Image
    Image.new("RGB", (64, 36), (200, 200, 200)).save(pic)

    class Deps:
        commons = None
        cast_refs = None
    picturefix.improve(p, [pic, pic], Deps(), tmp_path, [("a", 3.0), ("b", 3.0)], ask=lambda *a, **k: "", room=lambda *a: False)
    assert seen == ["00a"]
