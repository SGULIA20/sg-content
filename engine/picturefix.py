"""The pictures are put right before the video is put together (founder, 11 Dec 2026, on the Kapde long's audit: a bear carving for a
Venus figurine, Mehrgarh drawn as a Middle-Eastern citadel, brightness 76 of 255, the picture changing 1.7 times in 10 s: "we are
making videos for purpose not just making it for timepass"; then "yes A B C" and "yes D and E").

  A  every picture is checked against its line before assembly (Claude looks at all of them, in groups); a wrong one is repainted
     once, with the fix written into its prompt. What a repaint cannot fix the finished-video review still reports (engine/watch.py).
  B  a line that names a real place, building, object, document or long-dead person gets a real photo from Wikimedia Commons
     (free licence, credited in the description) as its second picture, before any AI picture is paid for.
  E  a long video's line spoken for SECOND_MIN_S or more gets a second picture (a real photo from B, else one AI painting of another
     moment of the same line), so the picture changes about twice as often. AI seconds stop at SECOND_AI_MAX a piece, and whenever
     painting one would leave less than RESERVE_INR of the day's picture cap for the other videos: a missing second picture never
     stops a video.
  D  a picture darker than LUMA_LOW of 255 is lifted toward LUMA_TARGET (never harder than gamma GAMMA_MAX, so faces do not wash out); the
     style prompts also ask for bright, well-lit pictures.
     The founder's clips are never touched.

Every step is a bonus: whatever goes wrong, the video is made with the pictures it has. What was done is kept in piece.ids['pictures'].
"""
import base64
import hashlib
import io
import json
import math
import re
from pathlib import Path

from . import art, secrets

SECOND_MIN_S = 7.0        # a long's line spoken at least this long gets a second picture
SECOND_AI_MAX = 40        # AI-painted second pictures in one piece at most (about ₹120)
RESERVE_INR = 60.0        # second pictures never eat into the last ₹60 of the day's picture cap (the other videos' pictures)
REPAINT_MAX = 10          # pictures repainted after the check, at most, in one piece
CHECK_GROUP = 24          # pictures per look
CHECK_WIDTH = 512
LUMA_LOW = 110.0          # founder, 11 Dec 2026: "video is 110 to 140"
LUMA_TARGET = 122.0
GAMMA_MAX = 1.5           # per picture (the whole-video lift of a Short stays at 1.35): 76 of 255 comes up to about 114

PLAN_PROMPT = """These are the numbered lines of a {kind} on the YouTube channel "{channel}", each with the prompt its picture was
painted from. For every line return:
- "photo": a Wikimedia Commons search of 2 to 5 English words, ONLY when the line names a real place, monument, building, artefact,
  museum object, document, animal or plant, or a person who died before 1960, of which real photos exist (for example
  "Ur ziggurat Iraq", "Venus of Willendorf", "Wright Flyer 1903"). "" for anything else: gods, myths, made-up or generic people, feelings,
  numbers, living people, brands, logos, and anything that only existed in the past and cannot be photographed.
- "second": one sentence describing a second picture for the same line: another moment, a close detail or another angle of what the
  line says, with the same people, place, period and clothing as the first prompt. No text, letters or numbers in the picture.
Answer with JSON only: {{"scenes": [{{"i": 0, "photo": "", "second": "..."}}, ...]}}, one entry per line, same numbers.

{lines}"""

CHECK_PROMPT = """You check the pictures of a {kind} on the YouTube channel "{channel}" before the video is put together. Each picture
below is followed by its id and the line spoken over it. A viewer who knows the subject must not see a mistake. Flag a picture ONLY
when it clearly shows the wrong thing for its line: a wrong object, animal, place, period, country or culture, wrong clothing for
the time and place, a modern thing in an ancient scene, garbled faces or hands, extra limbs, written text or letters, or a picture that
is nearly black. Do not flag style, mood or small details. For each flagged picture give one short sentence for the painter that
fixes it (what to show instead).
Answer with JSON only: {{"wrong": [{{"id": "07a", "problem": "...", "fix": "..."}}]}} (an empty list when all are right)."""


def luma(path: Path) -> float:
    from PIL import Image, ImageStat
    with Image.open(path) as im:
        return ImageStat.Stat(im.convert("L").resize((96, 54))).mean[0]


def gamma_for(value: float) -> float:
    """The gamma that brings a mean brightness of `value` to LUMA_TARGET, capped; 1.0 when the picture is bright enough."""
    if not value or value >= LUMA_LOW:
        return 1.0
    return round(min(GAMMA_MAX, math.log(value / 255) / math.log(LUMA_TARGET / 255)), 3)


def brighten(path: Path) -> float | None:
    """Lifts a dark picture in place (D). The gamma used, or None when it was bright enough or could not be read."""
    from PIL import Image
    try:
        g = gamma_for(luma(path))
        if g <= 1.0:
            return None
        with Image.open(path) as im:
            fmt = im.format or "PNG"
            rgb = im.convert("RGB")
        lut = [min(255, round(255 * (x / 255) ** (1 / g))) for x in range(256)]
        rgb.point(lut * 3).save(path, format=fmt)
        return g
    except Exception as e:                                           # an unreadable picture stays as it is
        print(f"brighten skipped for {Path(path).name}: {str(e)[:80]}", flush=True)
        return None


def _json(raw: str) -> dict:
    m = re.search(r"\{.*\}", raw or "", re.S)
    return json.loads(m.group(0)) if m else {}


def _script_tag(piece) -> str:
    scenes = (piece.script or {}).get("scenes") or []
    return hashlib.sha1(json.dumps([s.get("vo") for s in scenes]).encode()).hexdigest()[:12]      # the lines, not the prompts: a repaint's fix keeps the plan


def plan(piece, ask) -> dict:
    """{scene index: {"photo", "second"}} for the piece's lines; asked once per script and kept in piece.ids['shotplan']."""
    from .config import CHANNELS
    tag = _script_tag(piece)
    kept = piece.ids.get("shotplan") or {}
    if kept.get("tag") == tag:
        return {int(k): v for k, v in (kept.get("scenes") or {}).items()}
    scenes = piece.script["scenes"]
    lines = "\n".join(f"{i}. LINE: {s.get('vo', '')}\n   PICTURE: {(s.get('visual') or {}).get('prompt', '')}" for i, s in enumerate(scenes))
    raw = ask([{"type": "text", "text": PLAN_PROMPT.format(kind="long video" if piece.kind == "long" else "Short",
                                                           channel=CHANNELS[piece.channel].display_name, lines=lines)}])
    out = {}
    for s in _json(raw).get("scenes") or []:
        try:
            i = int(s.get("i"))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(scenes):
            out[i] = {"photo": str(s.get("photo") or "").strip()[:80], "second": str(s.get("second") or "").strip()[:400]}
    piece.ids["shotplan"] = {"tag": tag, "scenes": {str(k): v for k, v in out.items()}}
    return out


def photo_fits(query: str, title: str) -> bool:
    """A Commons result is used only when its file name carries a word of the search (a wrong photo is worse than none)."""
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) >= 4]
    t = title.lower()
    return bool(words) and any(w in t for w in words)


def _room(n_more: int = 1, reserve: float = RESERVE_INR) -> bool:
    """Whether n_more synchronous pictures fit under today's cap with `reserve` rupees left for the other videos."""
    from .config import image_cap, today_pacific
    price = art.INR_PER_IMAGE.get(art.MODEL, 3.0)
    return art.spent_today() + price * n_more <= image_cap(today_pacific()) - reserve


def second_path(first: Path) -> Path:
    return Path(first).with_name(Path(first).stem + "b.png")


def seconds(piece, deps, out_dir: Path, lines: list, shots: dict, skip: set, room=_room) -> dict:
    """E (with B first): {scene index: (path, "photo" | "art")} for the second pictures made."""
    from . import opening, pipeline
    rate = opening.speed(piece)                                      # the lines are spoken faster on screen than recorded
    made, ai = {}, 0
    for i, sc in enumerate(piece.script["scenes"]):
        if i in skip or i >= len(lines) or lines[i][1] / rate < SECOND_MIN_S:
            continue
        want = shots.get(i) or {}
        out = second_path(Path(out_dir) / f"visual{i:02d}.png")
        if want.get("photo") and deps.commons:
            try:
                got = deps.commons(want["photo"], Path(out_dir) / "photos")
            except Exception as e:
                got = None
                print(f"{piece.id}: no photo for line {i} ({secrets.scrub(str(e))[:80]})", flush=True)
            if got and photo_fits(want["photo"], str(got.get("title", ""))):
                from PIL import Image
                with Image.open(got["path"]) as im:                  # a real PNG, whatever Commons served (ffmpeg reads by the name)
                    im.convert("RGB").save(out, format="PNG")
                if got["credit"] not in str(sc.get("credit") or ""):
                    sc["credit"] = "; ".join(x for x in (sc.get("credit"), got["credit"]) if x)
                made[i] = (out, "photo")
                continue
        if want.get("second") and ai < SECOND_AI_MAX and room():
            prompt = want["second"]
            refs = deps.cast_refs(prompt, channel=piece.channel) if deps.cast_refs else []
            full, aspect = pipeline.panel_request(piece, prompt, False)
            try:
                deps.paint(full, out, aspect=aspect, refs=refs)
            except art.ImageError as e:                              # the budget or a refusal: the line keeps one picture
                print(f"{piece.id}: second picture for line {i} not painted ({str(e)[:80]})", flush=True)
                if isinstance(e, art.ImageBudget):
                    break
                continue
            made[i] = (out, "art")
            ai += 1
    return made


def _image_block(path: Path) -> dict:
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((CHECK_WIDTH, CHECK_WIDTH))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=70)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(buf.getvalue()).decode()}}


def check(piece, pictures: list, ask) -> list:
    """A: [{"id", "problem", "fix"}] for the pictures that show the wrong thing; pictures are [(id, path, line)]."""
    from .config import CHANNELS
    wrong = []
    for k in range(0, len(pictures), CHECK_GROUP):
        content = [{"type": "text", "text": CHECK_PROMPT.format(kind="long video" if piece.kind == "long" else "Short",
                                                                channel=CHANNELS[piece.channel].display_name)}]
        for pid, path, line in pictures[k:k + CHECK_GROUP]:
            content.append(_image_block(path))
            content.append({"type": "text", "text": f"Picture {pid}. Line: {str(line)[:300]}"})
        wrong += [w for w in (_json(ask(content)).get("wrong") or []) if isinstance(w, dict) and w.get("id")]
    return wrong


def improve(piece, visuals: list, deps, out_dir: Path, lines: list, ask=None, room=_room) -> dict:
    """A, B, D and E on a story piece's pictures, in place. Returns what was done (also kept in piece.ids['pictures'])."""
    from . import pipeline, watch
    ask = ask or watch._ask
    scenes = piece.script["scenes"]
    skip = pipeline.clip_scenes(piece) | {int(i) for i in (piece.ids.get("scene_clips") or [])} | set(pipeline.shared_scenes(piece))   # a shared
    # picture is checked (and fixed) only against the line it was painted for, so a check never repaints it for the second line
    painted = {i for i, v in enumerate(visuals) if i not in skip and Path(v).suffix.lower() in (".png", ".jpg", ".jpeg")}
    done = {"seconds": [], "photos": 0, "repainted": [], "lifted": 0, "asks": []}
    shots = {}
    if piece.kind == "long":
        try:
            shots = plan(piece, ask)
        except Exception as e:
            print(f"{piece.id}: no shot plan ({secrets.scrub(str(e))[:120]})", flush=True)
        try:
            made = seconds(piece, deps, out_dir, lines, shots, skip | (set(range(len(scenes))) - painted), room=room)
        except Exception as e:
            made = {}
            print(f"{piece.id}: second pictures skipped ({secrets.scrub(str(e))[:120]})", flush=True)
        done["seconds"] = sorted(made)
        done["photos"] = sum(1 for _p, how in made.values() if how == "photo")
    else:
        made = {}
    # A: look at every picture against its line, repaint the wrong ones once
    pics = [(f"{i:02d}a", Path(visuals[i]), scenes[i].get("vo", "")) for i in sorted(painted)]
    pics += [(f"{i:02d}b", p, scenes[i].get("vo", "")) for i, (p, _how) in sorted(made.items())]
    try:
        wrong = check(piece, pics, ask) if pics else []
    except Exception as e:
        wrong = []
        print(f"{piece.id}: picture check skipped ({secrets.scrub(str(e))[:120]})", flush=True)
    for w in wrong[:REPAINT_MAX]:
        m = re.match(r"(\d+)([ab])$", str(w["id"]).strip())
        if not m:
            continue
        i, part = int(m.group(1)), m.group(2)
        fix = str(w.get("fix") or "").strip()
        if i >= len(scenes) or not fix or (part == "a" and i not in painted) or (part == "b" and i not in made):
            continue
        if part == "a" and scenes[i].get("credit") and (made.get(i) or (None, ""))[1] != "photo":    # a real photo as the first picture
            continue                                                 # (a myth Short's place) is never painted over
        v = scenes[i].setdefault("visual", {})
        if part == "a":
            prompt = f"{(v.get('prompt') or piece.script['hook']).rstrip('. ')}. {fix}"
            target = Path(visuals[i])
        else:
            prompt = f"{((shots.get(i) or {}).get('second') or v.get('prompt') or '').rstrip('. ')}. {fix}"
            target = made[i][0]
        if not room(1, RESERVE_INR / 2):                             # a fix may use half the reserve, never the cap itself
            done["asks"].append({"scene": i, "prompt": prompt})
            continue
        hero = part == "a" and pipeline.is_hero(piece, i)
        refs = [] if hero else (deps.cast_refs(prompt, channel=piece.channel) if deps.cast_refs else [])
        full, aspect = pipeline.panel_request(piece, prompt, hero)
        try:
            deps.paint(full, target, aspect=aspect, refs=refs)
        except art.ImageError as e:
            print(f"{piece.id}: repaint of {w['id']} failed ({str(e)[:80]})", flush=True)
            done["asks"].append({"scene": i, "prompt": prompt})
            continue
        if part == "a":
            v["prompt"] = prompt                                     # a rebuild paints the corrected picture (from the cache)
        elif made[i][1] == "photo":                                  # a wrong photo became a painting: its credit goes
            sc = scenes[i]
            sc["credit"] = "; ".join(c for c in str(sc.get("credit", "")).split("; ") if c and "Wikimedia" not in c) or None
            if not sc["credit"]:
                sc.pop("credit")
            done["photos"] -= 1
        done["repainted"].append({"id": w["id"], "problem": str(w.get("problem", ""))[:200]})
    # D: lift the dark ones (pictures only, never his clips)
    for i in sorted(painted):
        if brighten(Path(visuals[i])):
            done["lifted"] += 1
    for p, _how in made.values():
        if brighten(p):
            done["lifted"] += 1
    piece.ids["seconds"] = done["seconds"]
    piece.ids["pictures"] = done
    print(f"pictures: {piece.id} seconds {len(done['seconds'])} (photos {done['photos']}), repainted {len(done['repainted'])}, "
          f"lifted {done['lifted']}", flush=True)
    return done
