"""The Short's question cover (founder, 30 Nov 2026: "Thumbnails of shorts could be more better", then "Yes covers")."""
import json
import subprocess
from datetime import date
from pathlib import Path

from engine import thumbs
from engine.pieces import Piece


def P(day="2026-12-02", channel="sglearning", title="Minecraft mein 50,000 players *kaise*? 🎮"):
    return Piece(id=f"{day}-{channel}-short", channel=channel, kind="short", publish_day=date.fromisoformat(day),
                 script={"title": title, "scenes": [{"vo": "x", "visual": {"prompt": "a computer"}}], "thumbnail": {"name": "MINECRAFT", "words": ["50,000"]}})


def _png(path: Path, colour: str, size="270x480") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s={size}", "-frames:v", "1", str(path)], check=True)
    return path


def test_the_cover_title_is_the_question_without_its_emoji():
    assert thumbs.cover_title(P()) == "Minecraft mein 50,000 players *kaise*?"
    assert thumbs.cover_title(P(title="छठी मैया की *मूर्ति* क्यों नहीं? 🤯")) == "छठी मैया की *मूर्ति* क्यों नहीं?"


def test_the_model_chooses_the_picture_and_where_the_letters_go(tmp_path):
    frames = [_png(tmp_path / f"cover-frame-0-{k}.jpg", c) for k, c in enumerate(("red", "blue", "green"))]
    asked = {}

    def ask(got, title):
        asked.update(n=len(got), title=title)
        return {"picture": 2, "text": "low", "why": "the subject"}
    assert thumbs.pick(frames, "Sona *sasta* kyun?", ask) == (frames[1], "low")
    assert asked == {"n": 3, "title": "Sona *sasta* kyun?"}


def test_without_the_model_the_first_clip_gives_the_picture(tmp_path):
    frames = [_png(tmp_path / "cover-frame-0-0.jpg", "gray"), _png(tmp_path / "cover-frame-0-1.jpg", "red"), _png(tmp_path / "cover-frame-1-0.jpg", "yellow")]
    panel = _png(tmp_path / "reaction.png", "white")

    def broken(got, title):
        raise RuntimeError("no credit")
    picture, pos = thumbs.pick(frames + [panel], "x", broken)
    assert picture == frames[1] and pos in thumbs.BANDS                       # the livelier frame of clip 1, never the wedding hall of clip 2
    assert thumbs.pick([panel], "x", lambda got, title: {"picture": 9, "text": "side"})[0] == panel      # a wrong answer is not followed


def test_a_playbook_short_gets_the_question_cover_and_earlier_ones_keep_theirs(tmp_path):
    panel = _png(tmp_path / "reaction.png", "orange", "1080x1920")
    calls = []

    def render(kind, data, out, size):
        calls.append((kind, data, Path(out).name, size))
        return Path(out)
    paint = lambda prompt, out, aspect=None, refs=None: panel
    thumbs.make(P(), tmp_path, paint=paint, render=lambda *a: render(*a))
    cover = [c for c in calls if c[2] == "cover.jpg"][0]
    assert cover[0] == "cover3" and cover[3] == (1080, 1920) and cover[1]["accent"] == "#FFE14D" and cover[1]["chip"] == "LEARNING WITH SG"
    assert '<span class="k">kaise</span>' in cover[1]["title_html"] and cover[1]["pos"] in thumbs.BANDS
    calls.clear()
    thumbs.make(P(day="2026-12-01"), tmp_path, paint=paint, render=lambda *a: render(*a))
    assert [c[0] for c in calls if c[2] == "cover.jpg"] == ["thumb2"]


def test_his_clips_give_one_frame_a_shot(tmp_path):
    clips = tmp_path / "scenes" / "2026-12-02-sglearning-short"
    clips.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=360x640:d=10:r=10", "-pix_fmt", "yuv420p", str(clips / "clip1.mp4")], check=True)
    out = tmp_path / "out"
    out.mkdir()
    frames = thumbs.clip_frames(P(), out, tmp_path / "scenes")
    assert [f.name for f in frames] == [f"cover-frame-0-{k}.jpg" for k in range(5)]
    assert thumbs.clip_frames(P(day="2026-12-03"), out, tmp_path / "scenes") == []
