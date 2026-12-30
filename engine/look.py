"""The look check (founder, 5 Dec 2026: "What's the need of mine to identify everything", "Yes look check"). The reviews scored our Reels
7 to 9 out of 10 while they were dark and stretched into slow motion; nothing measured how a video looks. Before upload every video is now
measured: how bright it is, how many of its seconds are very dark, how often the picture changes, and which of the founder's clips are
played slower than SLOW_BELOW. A dark Short is lifted toward the normal range in one pass; a long is measured and reported only: since 11 Dec 2026
its pictures are lifted one by one before assembly instead (engine/picturefix.py, founder: 'yes D and E'). The founder is told in one line when something was lifted or flagged. Never stops a video.

Founder, 30 Dec 2026, on the Bermuda long at 94 ("For all YouTube long/Shorts, do not leave the video this dark"): every video, long
or Short, is lifted toward 115-125 in one pass while keeping the night look, and the picture-change count is reported against his
2-4 changes per 10 s (a target for the edit, never met with random cuts; suspense may hold longer).

The targets were starting values (a bright phone video sits near 110-140 of 255; our Reels of 3-5 Dec measured 73-91) and are to be tuned
against the benchmark X-rays in logs/xray/.

  python -m engine.look out/<piece id>/reel.mp4        # measure one file
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from .config import ROOT

LUMA_LOW = 112.0         # below this average brightness a video is lifted (founder, 30 Dec 2026: "around 115-125")
LUMA_TARGET = 120.0      # where the lift aims
GAMMA_MAX = 1.45         # never more than this: a harder lift washes out faces and turns night scenes grey
DARK_SECOND = 60.0       # a second whose average brightness is under this counts as very dark
SLOW_BELOW = 0.7         # a clip played slower than this floats (the "looks AI" slow motion)
PACE_LOW = 2.0           # founder, 30 Dec 2026: "2-4 meaningful visual changes every 10 seconds"
SCENE_CUT = 0.30         # ffmpeg scene score above which the picture counts as changed


def _ffmpeg(args: list) -> str:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True)
    return (p.stdout or "") + (p.stderr or "")


def measure(video: Path, run=_ffmpeg) -> dict:
    """{"luma", "dark_share", "seconds", "cuts_per_10s"} of a finished video: one frame a second for brightness, the scene filter for cuts."""
    out = run(["-v", "error", "-i", str(video), "-vf", "fps=1,scale=96:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
               "-an", "-f", "null", "-"])
    ys = [float(x) for x in re.findall(r"YAVG=([0-9.]+)", out)]
    if not ys:
        return {}
    cuts = run(["-v", "info", "-i", str(video), "-vf", f"scale=160:-2,select='gt(scene,{SCENE_CUT})',showinfo", "-an", "-f", "null", "-"]).count("pts_time:")
    n = len(ys)
    return {"luma": round(sum(ys) / n, 1), "dark_share": round(sum(y < DARK_SECOND for y in ys) / n, 2), "seconds": n,
            "cuts_per_10s": round(cuts * 10 / n, 1)}


def gamma_for(luma: float) -> float:
    """The gamma that brings an average brightness of `luma` to LUMA_TARGET, capped; 1.0 when no lift is needed."""
    if not luma or luma >= LUMA_LOW:
        return 1.0
    return round(min(GAMMA_MAX, math.log(luma / 255) / math.log(LUMA_TARGET / 255)), 3)


def lift(video: Path, gamma: float, run=_ffmpeg) -> bool:
    """Re-encodes `video` in place a little brighter (sound untouched). False, and the file as it was, when anything goes wrong."""
    video = Path(video)
    tmp = video.with_name(video.stem + ".lift.mp4")
    run(["-v", "error", "-y", "-i", str(video), "-vf", f"eq=gamma={gamma}:contrast=1.04:saturation=1.06", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp)])
    if tmp.exists() and tmp.stat().st_size > video.stat().st_size * 0.3:
        tmp.replace(video)
        return True
    tmp.unlink(missing_ok=True)
    return False


def slow_scenes(piece, root: Path = ROOT) -> list:
    """[(line number from 1, speed)] for the founder's clips played slower than SLOW_BELOW: film seconds in inbox/scenes/<id>/map.json
    against the seconds the line is spoken."""
    try:
        m = json.loads((Path(root) / "inbox" / "scenes" / str(piece.id) / "map.json").read_text())
    except (OSError, ValueError):
        return []
    t = list(piece.timings or [])
    out = []
    for k, shots in m.items():
        i = int(k)
        if i + 1 >= len(t):                                           # the last line's length is not in the timings
            continue
        need, have = t[i + 1] - t[i], sum(b - a for _c, a, b in shots)
        if need > 0 and have / need < SLOW_BELOW:
            out.append((i + 1, round(max(0.4, have / need), 2)))
    return sorted(out)


def message(piece, r: dict) -> str:
    """One line for the founder, or '' when the video is in range and nothing floats."""
    parts = []
    if r.get("lifted"):
        parts.append(f"it was dark (brightness {r['before']['luma']:.0f} of 255, {r['before']['dark_share']:.0%} of its seconds very dark) "
                     f"and was lifted to {r['luma']:.0f}")
    elif r.get("luma", 255) < LUMA_LOW:
        parts.append(f"it is dark (brightness {r['luma']:.0f} of 255; a clear video is 110 to 140) and was not changed")
    if parts and r.get("cuts_per_10s", PACE_LOW) < PACE_LOW:
        parts.append(f"the picture changes {r['cuts_per_10s']} times per 10 s (target 2-4): more close-ups and detail shots needed")
    if r.get("slow"):
        parts.append(f"{len(r['slow'])} of your clip lines play in heavy slow motion (lines {', '.join(str(i) for i, _s in r['slow'][:8])}): "
                     "more shots per line would fix it")
    return f"👁 LOOK {piece.id}: " + "; ".join(parts) + "." if parts else ""


def check(piece, video: Path, root: Path = ROOT, notify=None, measure_fn=measure, lift_fn=lift) -> dict | None:
    """Called by the pipeline before upload. Measures, lifts a dark Short once, records piece.ids['look'] and tells the founder."""
    if piece.ids.get("look"):                                         # a piece built again is not lifted twice
        return None
    r = measure_fn(video)
    if not r:
        return None
    g = gamma_for(r["luma"])                                         # longs too since 30 Dec 2026
    if g > 1.0 and lift_fn(video, g):
        after = measure_fn(video) or r
        r = {**after, "lifted": g, "before": {"luma": r["luma"], "dark_share": r["dark_share"]}}
    r["slow"] = slow_scenes(piece, root)
    piece.ids["look"] = r
    print(f"look: {piece.id} brightness {r['luma']}, dark {r['dark_share']}, cuts/10s {r['cuts_per_10s']}, "
          f"lifted {r.get('lifted', 'no')}, slow lines {len(r['slow'])}", flush=True)
    text = message(piece, r)
    if text and notify:
        notify(text)
    return r


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]))))
