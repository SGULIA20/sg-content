"""The seven on-screen effects kept ready for a video that asks for one (founder, 8 Dec 2026)."""
import shutil
import subprocess

import pytest

from engine import effects

SIZE = (270, 480)
PARAMS = {
    "glass-widgets": {"panels": [{"big": "108", "label": "ghanti", "x": 0.5, "y": 0.4, "at": 0.0}]},
    "spotlight": {"cx": 0.5, "cy": 0.5, "radius": 0.3, "at": 0.0},
    "todo": {"title": "Kaam", "items": [{"text": "pehla", "at": 0.2}, {"text": "doosra", "at": 9.0}]},
    "timeline": {},
    "apple-toggles": {"items": [{"label": "Phone nahi", "at": 0.2}]},
    "match-cut": {"word": "NIGERIA", "pages": [{"source": "A", "before": "Oil", "after": "x"}, {"source": "B", "before": "Why", "after": "y"}]},
}


def test_every_effect_draws_a_frame_of_the_clip_size():
    assert set(effects.EFFECTS) == set(PARAMS) | {"orbit"}
    for name, p in PARAMS.items():
        img = effects.EFFECTS[name](1.0, 3.0, SIZE, p)
        assert img.size == SIZE and img.mode == "RGBA" and img.getbbox(), name


def test_orbit_circles_the_given_pictures(tmp_path):
    from PIL import Image
    paths = []
    for i, c in enumerate([(200, 0, 0), (0, 200, 0), (0, 0, 200)]):
        Image.new("RGB", (160, 90), c).save(tmp_path / f"{i}.png")
        paths.append(str(tmp_path / f"{i}.png"))
    a = effects.orbit(1.0, 3.0, SIZE, {"images": paths})
    b = effects.orbit(2.0, 3.0, SIZE, {"images": paths})
    assert a.getbbox() and a.tobytes() != b.tobytes()                  # they are drawn, and they move
    assert effects.orbit(1.0, 3.0, SIZE, {}).getbbox() is None         # no pictures, nothing drawn


def test_a_todo_line_ticks_at_its_second_and_a_switch_flips_at_its_second():
    green = lambda img: sum(1 for r, g, b, a in img.getdata() if a > 200 and g > 180 and r < 90 and b < 120)
    for name in ("todo", "apple-toggles"):
        before = effects.EFFECTS[name](0.1, 3.0, SIZE, PARAMS[name])
        after = effects.EFFECTS[name](1.5, 3.0, SIZE, PARAMS[name])
        assert green(before) == 0 and green(after) > 0, name


def test_spotlight_darkens_the_edges_and_leaves_the_spot_clear():
    img = effects.spotlight(2.0, 3.0, SIZE, PARAMS["spotlight"])
    assert img.getpixel((SIZE[0] // 2, SIZE[1] // 2))[3] < 20 and img.getpixel((3, 3))[3] > 150
    assert effects.spotlight(0.0, 3.0, SIZE, PARAMS["spotlight"]).getpixel((3, 3))[3] == 0          # it fades in


def test_match_cut_keeps_the_word_in_one_place_while_the_page_changes():
    p = dict(PARAMS["match-cut"], every=0.5)
    one, two = effects.match_cut(0.1, 2.0, SIZE, p), effects.match_cut(0.6, 2.0, SIZE, p)
    yellow = lambda img: [i for i, (r, g, b, a) in enumerate(img.getdata()) if r > 240 and 190 < g < 230 and b < 60]
    assert one.tobytes() != two.tobytes() and yellow(one) and yellow(one) == yellow(two)
    assert one.getpixel((2, SIZE[1] - 2))[3] == 255                    # opaque: this effect is its own picture


def test_an_unknown_effect_is_refused():
    with pytest.raises(ValueError):
        effects.apply("sparkles", "a.mp4", "b.mp4")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_apply_writes_a_clip_of_the_same_size_and_length_with_its_sound(tmp_path):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=270x480:r=30:d=1", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=1", "-shortest", "-pix_fmt", "yuv420p", str(src)], check=True)
    effects.apply("timeline", src, out)
    w, h, seconds = effects.probe(out)
    assert (w, h) == (270, 480) and abs(seconds - 1.0) < 0.15
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout
    assert "audio" in streams and "video" in streams
    alone = effects.apply("match-cut", None, tmp_path / "mc.mp4", dict(PARAMS["match-cut"], size=(270, 480)), seconds=0.5)
    assert effects.probe(alone)[:2] == (270, 480)
