"""A long video uploaded by a path that skips the trailer step still gets its spoken Story trailer (founder, 2 Dec 2026: 'It was already
there. Don't know how it got changed': the longs of 1-5 Dec had gone out with the card and music only)."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from engine import pieces, pipeline, slots
from engine.pieces import Piece


def _long(tmp_path, day, **ids):
    p = Piece(id=f"{day}-arthvan-long", channel="arthvan", kind="long", publish_day=date.fromisoformat(day), status="uploaded",
              script={"title": "t", "hook": "h", "scenes": [{"vo": f"line {i}", "visual": {"type": "art", "prompt": f"p{i}"}} for i in range(60)]})
    p.ids.update({"yt_id": "abc", **ids})
    pieces.save(p, tmp_path)
    (tmp_path / "out" / p.id).mkdir(parents=True, exist_ok=True)
    return p


def test_an_uploaded_long_without_a_trailer_gets_one_from_six_pictures_once(tmp_path, monkeypatch):
    p = _long(tmp_path, "2026-12-03")
    _long(tmp_path, "2026-12-01")                                              # its Story time has passed
    _long(tmp_path, "2026-12-05", ig_teaser_id="x")                            # its Story already went out
    now = slots.publish_at("arthvan", "long", p.publish_day) - timedelta(hours=20)
    asked = []
    monkeypatch.setattr(pipeline, "_visual_for", lambda piece, i, scene, deps, out, size: asked.append(i) or (Path(out) / f"visual{i:02d}.png"))
    made = []

    def make(piece, panels, out):
        made.append((piece.id, len(panels)))
        (Path(out) / "trailer.mp4").write_bytes(b"x")
        return Path(out) / "trailer.mp4"
    assert pipeline.backfill_trailers(tmp_path, None, now, make) == [p.id]
    assert made == [(p.id, 6)] and asked == [0, 10, 20, 30, 40, 50]            # spread over the whole video
    assert pieces.load(p.id, tmp_path).ids["trailer_tried"]
    assert pipeline.backfill_trailers(tmp_path, None, now, make) == [] and len(made) == 1


def test_a_trailer_that_cannot_be_made_is_tried_once_and_the_card_stays(tmp_path, monkeypatch):
    p = _long(tmp_path, "2026-12-03")
    now = slots.publish_at("arthvan", "long", p.publish_day) - timedelta(hours=20)
    monkeypatch.setattr(pipeline, "_visual_for", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no picture")))
    tries = []
    assert pipeline.backfill_trailers(tmp_path, None, now, lambda piece, panels, out: tries.append(len(panels))) == []
    assert tries == [0] and pipeline.backfill_trailers(tmp_path, None, now, lambda *a: tries.append(1)) == [] and tries == [0]
