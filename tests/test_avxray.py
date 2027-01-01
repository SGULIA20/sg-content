from datetime import datetime, timezone
from types import SimpleNamespace

from engine import avxray as ax

GOOD = {"duration": 60, "lufs": -16.0, "tp": -2.0, "gaps": [], "blacks": [], "freezes": []}


def _piece(day="2027-01-02", intro=0.0):
    return SimpleNamespace(id=f"{day}-sglearning-short", channel="sglearning", kind="short", ids={"intro": {"seconds": intro}} if intro else {})


def test_a_clean_file_passes_untouched():
    called = []
    r = ax.check(_piece(), "v.mp4", measure_fn=lambda v, i: GOOD, relevel_fn=lambda *a: called.append(1))
    assert r["action"] == "pass" and not r["faults"] and not called


def test_loud_peaks_and_an_intro_jump_are_relevelled_then_measured_again():
    seq = [{**GOOD, "lufs": -12.0, "tp": 0.2, "intro_jump": 7.0, "intro_lufs": -9.0, "story_lufs": -16.0}, GOOD]
    r = ax.check(_piece(intro=9.5), "v.mp4", measure_fn=lambda v, i: seq.pop(0), relevel_fn=lambda *a: True)
    assert r["action"] == "pass" and len(r["fixed"]) == 3 and not r["faults"]


def test_dead_air_holds_a_reserve_piece_but_a_piece_due_today_posts_with_a_note():
    bad = {**GOOD, "gaps": [(20.0, 22.5)]}
    now = datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc)
    far = ax.check(_piece("2027-01-05"), "v.mp4", now=now, measure_fn=lambda v, i: bad, relevel_fn=lambda *a: True)
    near = ax.check(_piece("2027-01-01"), "v.mp4", now=now, measure_fn=lambda v, i: bad, relevel_fn=lambda *a: True)
    assert far["action"] == "hold" and near["action"] == "pass" and "dead air 20.0-22.5 s" in near["faults"]


def test_the_real_measure_reads_a_rendered_file(tmp_path):
    import subprocess
    f = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:d=6", "-f", "lavfi", "-i", "sine=f=440:d=6",
                    "-shortest", "-pix_fmt", "yuv420p", str(f)], check=True)
    m = ax.measure(f)
    assert m["lufs"] is not None and m["gaps"] == [] and m["blacks"] == []
