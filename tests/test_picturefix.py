"""The pictures are put right before assembly (founder, 11 Dec 2026: 'yes A B C', 'yes D and E')."""
import json
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from engine import art, picturefix as pf, pieces


def _pic(path, value):
    Image.new("RGB", (160, 90), (value, value, value)).save(path, format="PNG")
    return Path(path)


def test_a_dark_picture_is_lifted_toward_the_clear_range_and_a_bright_one_is_left_alone(tmp_path):
    dark, bright = _pic(tmp_path / "d.png", 80), _pic(tmp_path / "b.png", 130)
    assert pf.brighten(dark) and 112 <= pf.luma(dark) <= 128          # the founder's 110-140
    assert pf.brighten(bright) is None and round(pf.luma(bright)) == 130
    night = _pic(tmp_path / "n.png", 20)
    assert pf.brighten(night) == pf.GAMMA_MAX and pf.luma(night) < 60  # never harder than the cap: night stays night


def test_a_commons_photo_is_used_only_when_its_name_carries_the_search():
    assert pf.photo_fits("Ur ziggurat Iraq", "File:Ziggurat of ur.jpg")
    assert not pf.photo_fits("Venus of Willendorf", "File:Brown bear carving.jpg")
    assert not pf.photo_fits("", "File:Anything.jpg")


def _long(tmp_path):
    p = pieces.Piece(id="2026-12-15-arthvan-long", channel="arthvan", kind="long", publish_day=date(2026, 12, 15))
    p.script = {"title": "t", "hook": "h", "scenes": [{"vo": f"line {i}", "visual": {"type": "art", "prompt": f"prompt {i}"}} for i in range(5)]}
    p.ids["scene_clips"] = [4]                                       # his clip: never painted, checked or lifted
    out = tmp_path / "out"; out.mkdir()
    visuals = [_pic(out / f"visual{i:02d}.png", 70) for i in range(5)]
    return p, out, visuals


def test_a_long_gets_a_real_photo_or_one_painting_as_second_picture_the_wrong_picture_is_repainted_and_dark_ones_lifted(tmp_path, monkeypatch):
    from engine import pipeline
    monkeypatch.setattr(pipeline, "shared_scenes", lambda piece: {})      # one picture a line here; the two-line pictures are tested in test_paint_once
    p, out, visuals = _long(tmp_path)
    lines = [("w", 10.0), ("w", 10.0), ("w", 4.0), ("w", 10.0), ("w", 10.0)]    # line 2 is too short for a second picture
    asked, painted = [], []

    def ask(content):
        text = content[0]["text"]
        asked.append(text)
        if "For every line return" in text:
            return json.dumps({"scenes": [{"i": 0, "photo": "Ur ziggurat", "second": "a close look at the wall"},
                                          {"i": 1, "photo": "", "second": "the diggers at dawn"},
                                          {"i": 2, "photo": "", "second": "x"}, {"i": 3, "photo": "Venus of Willendorf", "second": "the figure"}]})
        return json.dumps({"wrong": [{"id": "01a", "problem": "a bear carving", "fix": "show a small stone woman figure"},
                                     {"id": "04a", "problem": "his clip", "fix": "never"}]})

    def commons(query, folder):
        folder.mkdir(parents=True, exist_ok=True)
        title = "File:Ziggurat of Ur.jpg" if "Ur" in query else "File:Brown bear.jpg"
        return {"path": _pic(folder / "c.jpg", 150), "credit": "Someone, CC BY-SA 4.0, Wikimedia Commons", "title": title}

    def paint(prompt, target, **kw):
        painted.append((prompt, Path(target).name))
        return _pic(target, 90)

    deps = SimpleNamespace(commons=commons, paint=paint, cast_refs=None)
    done = pf.improve(p, visuals, deps, out, lines, ask=ask, room=lambda *a, **k: True)
    assert done["seconds"] == [0, 1, 3] and done["photos"] == 1 and p.ids["seconds"] == [0, 1, 3]
    assert p.script["scenes"][0]["credit"].endswith("Wikimedia Commons")           # the photo is credited in the description
    names = [n for _pr, n in painted]
    assert "visual01b.png" in names and "visual03b.png" in names and "visual00b.png" not in names    # a fitting photo costs nothing
    assert any(n == "visual01.png" and "small stone woman figure" in pr for pr, n in painted)        # A: repainted once with the fix
    assert "small stone woman figure" in p.script["scenes"][1]["visual"]["prompt"]                   # and a rebuild keeps the fix
    assert not any(n.startswith("visual04") for n in names)                                          # his clip is never repainted
    assert done["lifted"] >= 4 and pf.luma(visuals[2]) > 105                                         # D
    assert p.ids["shotplan"]["tag"] and len([a for a in asked if "For every line return" in a]) == 1
    pf.improve(p, visuals, deps, out, lines, ask=ask, room=lambda *a, **k: True)                    # a rebuild asks for no new plan
    assert len([a for a in asked if "For every line return" in a]) == 1


def test_no_second_picture_is_painted_when_the_days_cap_is_close_and_nothing_stops_the_video(tmp_path):
    p, out, visuals = _long(tmp_path)
    lines = [("w", 10.0)] * 5

    def ask(content):
        if "For every line return" in content[0]["text"]:
            return json.dumps({"scenes": [{"i": i, "photo": "", "second": "s"} for i in range(5)]})
        raise RuntimeError("the check is down")

    painted = []
    deps = SimpleNamespace(commons=None, paint=lambda pr, t, **k: painted.append(t), cast_refs=None)
    done = pf.improve(p, visuals, deps, out, lines, ask=ask, room=lambda *a, **k: False)
    assert done["seconds"] == [] and painted == [] and p.ids["seconds"] == []


def test_the_budget_stops_the_second_pictures_not_the_video(tmp_path):
    p, out, visuals = _long(tmp_path)

    def paint(prompt, target, **kw):
        raise art.ImageBudget("image budget of ₹300 reached")

    ask = lambda c: json.dumps({"scenes": [{"i": i, "photo": "", "second": "s"} for i in range(5)]}) if "For every line" in c[0]["text"] else '{"wrong": []}'
    done = pf.improve(p, visuals, SimpleNamespace(commons=None, paint=paint, cast_refs=None), out, [("w", 10.0)] * 5, ask=ask,
                      room=lambda *a, **k: True)
    assert done["seconds"] == []


def test_a_short_is_checked_and_lifted_but_gets_no_second_pictures(tmp_path, monkeypatch):
    from engine import storyframe
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "no-clips")   # never the real inbox: his clips for that day are there
    p, out, visuals = _long(tmp_path)
    p.kind, p.id = "short", "2026-12-15-arthvan-short"
    kinds = []
    ask = lambda c: kinds.append(c[0]["text"][:20]) or '{"wrong": []}'
    done = pf.improve(p, visuals, SimpleNamespace(commons=None, paint=None, cast_refs=None), out, [("w", 10.0)] * 5, ask=ask)
    assert done["seconds"] == [] and len(kinds) == 1 and done["lifted"] == 4


def test_a_myth_shorts_real_place_photo_is_never_painted_over(tmp_path, monkeypatch):
    from engine import storyframe
    monkeypatch.setattr(storyframe, "SCENE_CLIPS", tmp_path / "no-clips")   # never the real inbox: his clips for that day are there
    p, out, visuals = _long(tmp_path)
    p.kind, p.id = "short", "2026-12-15-arthvan-short"
    p.script["scenes"][0]["credit"] = "X, CC BY 4.0, Wikimedia Commons"
    painted = []
    ask = lambda c: '{"wrong": [{"id": "00a", "problem": "p", "fix": "f"}, {"id": "01a", "problem": "p", "fix": "f"}]}'
    pf.improve(p, visuals, SimpleNamespace(commons=None, paint=lambda pr, t, **k: painted.append(Path(t).name), cast_refs=None),
               out, [("w", 3.0)] * 5, ask=ask, room=lambda *a, **k: True)
    assert painted == ["visual01.png"]
