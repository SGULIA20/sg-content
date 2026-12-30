"""The look check (founder, 5 Dec 2026: 'Yes look check'): a dark Short is measured and lifted before upload, slow motion is flagged."""
import json
from types import SimpleNamespace

from engine import look


def _piece(kind="short", timings=(0.0, 8.0, 16.0, 20.0)):
    return SimpleNamespace(id="2026-12-06-arthvan-short", kind=kind, ids={}, timings=list(timings))


def test_measure_reads_brightness_dark_seconds_and_cuts():
    def run(args):
        if "signalstats" in " ".join(args):
            return "lavfi.signalstats.YAVG=50.0\nlavfi.signalstats.YAVG=100.0\nlavfi.signalstats.YAVG=90.0\nlavfi.signalstats.YAVG=120.0\n"
        return "pts_time:1.0 x\npts_time:3.0 y\n"
    assert look.measure("v.mp4", run=run) == {"luma": 90.0, "dark_share": 0.25, "seconds": 4, "cuts_per_10s": 5.0}
    assert look.measure("v.mp4", run=lambda args: "") == {}


def test_only_a_dark_video_is_lifted_and_never_too_hard():
    assert look.gamma_for(120) == 1.0 and look.gamma_for(look.LUMA_LOW) == 1.0
    assert 1.0 < look.gamma_for(90) < look.GAMMA_MAX
    assert look.gamma_for(40) == look.GAMMA_MAX


def test_a_dark_short_is_lifted_once_and_the_founder_is_told(tmp_path):
    p, told, lifted = _piece(), [], []
    readings = iter([{"luma": 73.0, "dark_share": 0.19, "seconds": 100, "cuts_per_10s": 1.6},
                     {"luma": 96.0, "dark_share": 0.02, "seconds": 100, "cuts_per_10s": 1.6}])
    r = look.check(p, "reel.mp4", tmp_path, notify=told.append, measure_fn=lambda v: next(readings), lift_fn=lambda v, g: lifted.append(g) or True)
    assert lifted == [look.GAMMA_MAX] and r["luma"] == 96.0 and r["before"]["luma"] == 73.0
    assert p.ids["look"]["lifted"] == look.GAMMA_MAX
    assert "was dark" in told[0] and "lifted to 96" in told[0]
    assert look.check(p, "reel.mp4", tmp_path, measure_fn=lambda v: 1 / 0) is None            # built again: not measured or lifted twice


def test_a_dark_long_is_lifted_too_and_slow_pace_is_named(tmp_path):
    # founder, 30 Dec 2026: "For all YouTube long/Shorts, do not leave the video this dark" (the Bermuda long measured 94)
    p, told, lifted = _piece("long"), [], []
    readings = iter([{"luma": 94.0, "dark_share": 0.07, "seconds": 494, "cuts_per_10s": 1.6},
                     {"luma": 119.0, "dark_share": 0.0, "seconds": 494, "cuts_per_10s": 1.6}])
    r = look.check(p, "long.mp4", tmp_path, notify=told.append, measure_fn=lambda v: next(readings), lift_fn=lambda v, g: lifted.append(g) or True)
    assert lifted and r["luma"] == 119.0 and "lifted to 119" in told[0] and "target 2-4" in told[0]


def test_a_failed_lift_says_the_video_was_not_changed(tmp_path):
    p, told = _piece("long"), []
    r = look.check(p, "long.mp4", tmp_path, notify=told.append, measure_fn=lambda v: {"luma": 70.0, "dark_share": 0.3, "seconds": 600, "cuts_per_10s": 3.0},
                   lift_fn=lambda v, g: False)
    assert "lifted" not in r and "was not changed" in told[0] and "target 2-4" not in told[0]


def test_a_bright_video_with_no_slow_motion_says_nothing(tmp_path):
    p, told = _piece(), []
    look.check(p, "reel.mp4", tmp_path, notify=told.append, measure_fn=lambda v: {"luma": 118.0, "dark_share": 0.0, "seconds": 60, "cuts_per_10s": 4.0})
    assert told == [] and p.ids["look"]["luma"] == 118.0


def test_clips_stretched_into_heavy_slow_motion_are_named(tmp_path):
    p = _piece()
    d = tmp_path / "inbox" / "scenes" / p.id
    d.mkdir(parents=True)
    (d / "map.json").write_text(json.dumps({"0": [["clip1", 0, 2]], "1": [["clip1", 2, 10]], "2": [["clip2", 0, 2]]}))
    assert look.slow_scenes(p, tmp_path) == [(1, 0.4), (3, 0.5)]             # 2 s of film for 8 s and for 4 s; line 2 has 8 s for 8 s
    assert look.slow_scenes(_piece(), tmp_path / "none") == []
