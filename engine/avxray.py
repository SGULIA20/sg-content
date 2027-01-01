"""Sound and picture x-ray of the FINAL file, intro included, just before upload (founder, 1 Jan 2027: 'you must need to do x-ray of
video and audio as well ... ensure x-ray and rectification needs to be done thats why we are keeping reserve').

Sound:   integrated loudness (qa.LUFS_TARGET +- LUFS_TOL), true peak (clipping), a jump in level where his intro meets the story,
         and dead air (no sound for GAP_S or more) before the end card.
Picture: seconds that are nearly black, and frozen stretches of FREEZE_S or more before the end card.

Rectified by the engine, then measured again: loudness, peaks and the intro jump (the sound is re-levelled in place, the picture is copied).
What a re-level cannot fix (dead air, black or frozen picture) is reported: a piece whose slot is more than HOLD_IF_H hours away is held
for the founder (the reserve gives that time); a piece due sooner posts and he is told exactly what and where."""
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import qa

TP_MAX = -1.0            # dBTP
JUMP_LU = 4.0            # intro vs story loudness difference that is heard as a jump
GAP_S = 1.2              # dead air
FREEZE_S = 2.5
BLACK_S = 0.4
END_S = 3.0              # the branded end card fades; not judged
HOLD_IF_H = 24


def _ff(args: list) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True).stderr


def loudness(path: Path, start: float | None = None, length: float | None = None) -> dict:
    cut = (["-ss", f"{start:.2f}"] if start else []) + (["-t", f"{length:.2f}"] if length else [])
    out = _ff([*cut, "-i", str(path), "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", out)
    return {"lufs": float(i[-1]) if i else None, "tp": (float(p[-1]) if p and p[-1] != "-inf" else None)}


def gaps(path: Path, until: float) -> list:
    out = _ff(["-i", str(path), "-vn", "-af", f"silencedetect=n=-45dB:d={GAP_S}", "-f", "null", "-"])
    s = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", out)]
    e = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    return [(round(a, 1), round(b, 1)) for a, b in zip(s, e + [until] * (len(s) - len(e))) if a < until - 0.2]


def blacks(path: Path, until: float) -> list:
    out = _ff(["-i", str(path), "-an", "-vf", f"blackdetect=d={BLACK_S}:pic_th=0.95", "-f", "null", "-"])
    return [(round(float(a), 1), round(float(b), 1)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", out) if float(a) < until]


def freezes(path: Path, until: float) -> list:
    out = _ff(["-i", str(path), "-an", "-vf", f"freezedetect=n=0.001:d={FREEZE_S}", "-f", "null", "-"])
    s = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", out)]
    e = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", out)]
    return [(round(a, 1), round(b, 1)) for a, b in zip(s, e + [until + END_S] * (len(s) - len(e))) if a < until - 0.5]


def measure(path: Path, intro_s: float = 0.0) -> dict:
    total = qa.probe(path)["duration"]
    until = max(0.0, total - END_S)
    m = {"duration": round(total, 2), **loudness(path)}
    if intro_s > 1.0:
        a, b = loudness(path, 0, intro_s)["lufs"], loudness(path, intro_s, min(20.0, until - intro_s))["lufs"]
        m["intro_jump"] = round(abs(a - b), 1) if a is not None and b is not None else None
        m["intro_lufs"], m["story_lufs"] = a, b
    m["gaps"], m["blacks"], m["freezes"] = gaps(path, until), blacks(path, until), freezes(path, until)
    return m


def sound_faults(m: dict) -> list:
    out = []
    if m.get("lufs") is not None and abs(m["lufs"] - qa.LUFS_TARGET) > qa.LUFS_TOL:
        out.append(f"loudness {m['lufs']} LUFS (aim {qa.LUFS_TARGET})")
    if m.get("tp") is not None and m["tp"] > TP_MAX:
        out.append(f"peaks at {m['tp']} dB (clipping risk)")
    if m.get("intro_jump") is not None and m["intro_jump"] > JUMP_LU:
        out.append(f"his intro and the story differ by {m['intro_jump']} LU")
    return out


def other_faults(m: dict) -> list:
    out = [f"dead air {a}-{b} s" for a, b in m.get("gaps") or []]
    out += [f"black picture {a}-{b} s" for a, b in m.get("blacks") or []]
    out += [f"frozen picture {a}-{b} s" for a, b in m.get("freezes") or []]
    return out


def relevel(path: Path, intro_s: float, m: dict) -> bool:
    """The sound re-levelled in place: the intro brought to the story's level when they jump, then the whole to the target with a peak
    limit. The picture is copied untouched."""
    path = Path(path)
    tmp = path.with_name(path.stem + ".av.mp4")
    pre = ""
    if m.get("intro_jump") and m["intro_jump"] > JUMP_LU and m.get("intro_lufs") is not None and m.get("story_lufs") is not None:
        gain = max(-12.0, min(12.0, m["story_lufs"] - m["intro_lufs"]))
        pre = f"volume=enable='lt(t,{intro_s:.2f})':volume={gain:.1f}dB,"
    af = f"{pre}loudnorm=I={qa.LUFS_TARGET}:TP=-1.5:LRA=11,aresample=48000"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", af,
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp)], capture_output=True)
    if tmp.exists() and tmp.stat().st_size > path.stat().st_size * 0.5:
        tmp.replace(path)
        return True
    tmp.unlink(missing_ok=True)
    return False


def check(piece, video: Path, now: datetime | None = None, measure_fn=measure, relevel_fn=relevel) -> dict:
    """{"action": "pass" | "hold", "fixed": [...], "faults": [...], "measure": {...}}; recorded in piece.ids['av_xray']."""
    intro_s = float(((piece.ids or {}).get("intro") or {}).get("seconds") or 0.0)
    m = measure_fn(video, intro_s)
    fixed, snd = [], sound_faults(m)
    if snd and relevel_fn(video, intro_s, m):
        fixed = snd
        m = measure_fn(video, intro_s)
        snd = sound_faults(m)
    faults = snd + other_faults(m)
    action = "pass"
    if faults and not piece.ids.get("av_release"):
        from . import slots
        try:
            day = getattr(piece, "publish_day", None) or datetime.strptime(str(piece.id)[:10], "%Y-%m-%d").date()
            due = slots.publish_at(piece.channel, piece.kind, day)
            hours = (due - (now or datetime.now(timezone.utc))).total_seconds() / 3600
        except Exception:                                                # noqa: BLE001  no slot known: post, and tell him
            hours = 0
        if hours > HOLD_IF_H and other_faults(m):
            action = "hold"
    piece.ids["av_xray"] = {"action": action, "fixed": fixed, "faults": faults,
                            "lufs": m.get("lufs"), "tp": m.get("tp"), "intro_jump": m.get("intro_jump")}
    return {"action": action, "fixed": fixed, "faults": faults, "measure": m}
