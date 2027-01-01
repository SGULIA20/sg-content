"""Opening x-ray of every Short and long before it is posted (founder, 1 Jan 2027: 'include proper X-rays of opening of each long and
short before posting. If not correct then rework and post but it should go so perfect with maintaining brightness').

The first OPENING_S seconds are measured on the finished file:
  - brightness: the average of the first seconds must sit in LUMA_RANGE (the founder's 110-140, 11 Dec 2026);
  - movement: the picture must change in the first seconds (a frozen still loses the scroller);
and judged by the finished-video review (engine/watch.py, opening score out of 10: would the first frame and line stop a thumb?).

A failing opening is reworked ONCE by the engine itself: the opening pictures get the fixes in their prompts (a dark one is asked bright,
a weak one the most striking view of the subject), the piece goes back to the drawing step, everything else comes from the caches, and the
new file is x-rayed again. Then it posts ('rework and post'); what is still wrong is told to the founder."""
import subprocess
from pathlib import Path

OPENING_S = 3.0
LUMA_RANGE = (110.0, 140.0)
MOTION_MIN = 1.5            # mean absolute change between frames half a second apart (0-255): below this the opening is a frozen still
PASS_MARK = 7               # the review's opening score
BRIGHT = "Bright, well-lit picture with clear daylight on the subject; no dark or murky areas."
DIMMER = "Softer, evenly lit picture; no blown-out white areas."
MOVE = "Strong sense of movement and depth: a dynamic angle with something happening, not a static pose."
STRIKING = ("Make this opening picture the most dramatic, close and high-contrast view of exactly what the first line says, filling the "
            "frame: a viewer scrolling past must stop on it.")


def _gray_frames(video: Path, seconds: float = OPENING_S, step: float = 0.5, w: int = 64, h: int = 114) -> list:
    out = subprocess.run(["ffmpeg", "-v", "error", "-t", f"{seconds}", "-i", str(video), "-vf", f"fps={1 / step},scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    n = w * h
    return [out[i:i + n] for i in range(0, len(out) - n + 1, n)]


def measure(video: Path, frames=None) -> dict:
    """{"luma": average brightness of the opening, "motion": average change between frames}."""
    fr = frames if frames is not None else _gray_frames(Path(video))
    if not fr:
        return {"luma": None, "motion": None}
    luma = sum(sum(f) / len(f) for f in fr) / len(fr)
    diffs = [sum(abs(a - b) for a, b in zip(x, y)) / len(x) for x, y in zip(fr, fr[1:])]
    return {"luma": round(luma, 1), "motion": round(sum(diffs) / len(diffs), 2) if diffs else 0.0}


def faults(m: dict, review: dict | None) -> list:
    """[(kind, fix)] for what is wrong with the opening; [] when it passes."""
    out = []
    lo, hi = LUMA_RANGE
    if m.get("luma") is not None and m["luma"] < lo:
        out.append(("dark", BRIGHT))
    elif m.get("luma") is not None and m["luma"] > hi:
        out.append(("too bright", DIMMER))
    if m.get("motion") is not None and m["motion"] < MOTION_MIN:
        out.append(("static", MOVE))
    if review and isinstance(review.get("opening"), (int, float)) and review["opening"] < PASS_MARK:
        out.append((f"weak opening {review['opening']}/10: {review.get('opening_why', '')}", STRIKING))
    return out


def opening_scenes(piece, seconds: float = OPENING_S) -> list:
    """The scenes on screen in the first seconds (by the piece's timings); scene 0 when timings are missing."""
    t = [float(x) for x in (piece.timings or [])]
    return [i for i, start in enumerate(t) if start < seconds] or [0]


def rework(piece, found: list) -> list:
    """Puts the fixes into the opening pictures' prompts so the next drawing pass repaints them; returns the scenes changed."""
    scenes = (piece.script or {}).get("scenes") or []
    fix = " ".join(dict.fromkeys(f for _k, f in found))
    changed = []
    for i in opening_scenes(piece):
        if i >= len(scenes) or i in (piece.ids.get("scene_clips") or []):        # the founder's own clip is never painted over
            continue
        v = scenes[i].setdefault("visual", {})
        if (v.get("type") or "art") not in ("art", "avatar"):
            continue
        base = v.get("prompt") if v.get("type", "art") == "art" else scenes[i].get("vo", "")
        v.update({"type": "art", "prompt": f"{str(base or '').rstrip('. ')}. {fix}"})
        changed.append(i)
    return changed


def check(piece, video: Path, review: dict | None, frames=None) -> dict:
    """{"faults": [...], "measure": {...}, "action": "pass" | "rework", "note"?, "scenes": [...]}. Records the result on the piece."""
    m = measure(video, frames)
    found = faults(m, review)
    result = {"faults": [k for k, _f in found], "measure": m, "action": "pass", "scenes": []}
    if found and not piece.ids.get("opening_redo"):
        result["scenes"] = rework(piece, found)
        if result["scenes"]:
            result["action"] = "rework"
    if found and result["action"] == "pass":
        result["note"] = ("opening x-ray after the rework" if piece.ids.get("opening_redo") else "opening x-ray (his clip opens it, nothing "
                          "to repaint)") + ": " + "; ".join(k for k, _f in found)
    piece.ids["opening_xray"] = {k: result[k] for k in ("faults", "measure", "action")}
    if result["action"] == "rework":
        piece.ids["opening_redo"] = result["scenes"]
        piece.ids.pop("watch", None)                  # the new opening is reviewed again
        piece.ids.pop("watch_redo", None)
    return result
