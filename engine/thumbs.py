"""Thumbnails that earn the click (founder, 27 Oct 2026, after comparing ours with StudyIQ's and Mysterious Hindu's on the same topic):
one dramatic, vivid picture of the story's most striking sight (a before/after split when the story is a change), the TOPIC NAME huge
on a red banner, and two or three shock words with the number in a yellow tag (templates/thumb2.html). Longs get 16:9; Shorts get a
9:16 cover for Instagram and the YouTube Shorts thumbnail, plus a 16:9 for search and the channel page. One picture per piece, as before:
thumb, thumb_b and cover all reuse it. Letters: SG-MYTH-WORLD in Devanagari, Learning with SG in Roman; a long's click test (thumb_b)
tries the other script with the same picture."""
import json
import re
from pathlib import Path

from . import art, cards
from .pieces import Piece

DRAMA = ("{scene}. One dramatic, eye-catching sight that makes a stranger stop scrolling: cinematic wide or medium shot, vivid saturated "
         "colours, strong contrast and dramatic light, hyper-detailed digital painting with a realistic look, the main subject large and "
         "clear in the RIGHT half of the frame and the left side calmer. No face close-up, nobody looking at a phone. Deities only from behind, "
         "at a distance, or as a statue or wall painting, never in close-up; no real people, no politicians, no logos. No text, no letters, no numbers.")
MAX_WORDS, MAX_LEN, MAX_NAME = 3, 14, 16
SCRIPT = {"arthvan": "hi", "sglearning": "en"}       # founder, 27 Oct 2026: myth in Devanagari, money in Roman


def _thumb(piece: Piece) -> dict:
    return (piece.script or {}).get("thumbnail") or {}


def name_for(piece: Piece, script: str | None = None) -> str:
    """The topic name for the red banner (Saraswati / सरस्वती, Nvidia), in the given script; "" when the writer gave none."""
    t = _thumb(piece)
    script = script or SCRIPT.get(piece.channel, "en")
    name = (t.get("name_hi") if script == "hi" else t.get("name")) or ""
    return name.strip()[:MAX_NAME]


def words_for(piece: Piece, script: str | None = None) -> list:
    """Two or three punchy words from the writer's thumbnail block (Devanagari ones for "hi" when given), else the title's starred
    keyword plus a number."""
    s = piece.script or {}
    script = script or SCRIPT.get(piece.channel, "en")
    t = _thumb(piece)
    words = [w.strip() for w in ((script == "hi" and t.get("words_hi")) or t.get("words") or []) if w and w.strip()]
    if not words:
        title = s.get("title", "")
        key = re.findall(r"\*(.+?)\*", title)
        number = next((c["big_number"] for c in s.get("cards", []) if c.get("big_number")), "")
        if not number:
            m = re.search(r"\d[\d,.]*\s*(%|percent|crore|lakh|saal|rupaye)?", " ".join(sc.get("vo", "") for sc in s.get("scenes", [])))
            number = m.group(0).strip() if m else ""
        words = [w for w in [key[0] if key else "", number] if w]
        if not words:
            words = re.sub(r"[^\w\s]", "", title).split()[:2]
    return [w[:MAX_LEN] for w in words][:MAX_WORDS]


def other_script(piece: Piece) -> str | None:
    """The script the click test tries second, when the writer gave the name in both; else None."""
    other = "en" if SCRIPT.get(piece.channel, "en") == "hi" else "hi"
    t = _thumb(piece)
    return other if (t.get("name") and t.get("name_hi")) else None


def scene_for(piece: Piece) -> str:
    s = piece.script or {}
    scene = (s.get("thumbnail") or {}).get("scene")
    if scene:
        return scene
    scenes = s.get("scenes", [])
    if not scenes:
        return s.get("hook", "a surprised face")
    twist = scenes[min(len(scenes) - 1, int(len(scenes) * 0.7))]
    return (twist.get("visual") or {}).get("prompt") or twist.get("vo", "")


LIMITS = {"l1": 22, "l2": 30, "l3": 34}
CHIP_MAX, ROWS_MAX = 30, 4


def pack_for(piece: Piece) -> dict | None:
    """The writer's information-rich thumbnail fields for a Learning with SG long (founder, 28 Nov 2026: 'Can you make thumbnail like I made'),
    trimmed to what the layout holds; None when the writer gave none, and the topic-name thumbnail is used as before."""
    if piece.kind != "long" or piece.channel != "sglearning":
        return None
    p = _thumb(piece).get("pack") or {}
    if not (str(p.get("l1") or "").strip() and str(p.get("l2") or "").strip()):
        return None
    out = {k: str(p.get(k) or "").strip()[:n * 2] for k, n in LIMITS.items()}
    out["inset"] = [{"label": str(i.get("label", ""))[:30], "value": float(i.get("value") or 0)} for i in (p.get("inset") or [])[:2] if isinstance(i, dict)]
    doc = p.get("doc") or {}
    rows = [[str(r[0])[:26], str(r[1])[:22]] for r in (doc.get("rows") or [])[:ROWS_MAX] if isinstance(r, list) and len(r) >= 2]
    out["doc"] = {"title": str(doc.get("title") or "")[:30], "rows": rows, "total": [str(x)[:26] for x in (doc.get("total") or [])[:2]]} if rows else None
    out["chips"] = [str(c).strip()[:CHIP_MAX * 2] for c in (p.get("chips") or [])[:3] if str(c).strip()]
    return out


def paint_prompt(piece: Piece) -> str:
    """The thumbnail picture's prompt; the batch job in pipeline.picture_jobs builds it the same way so the cache is hit."""
    return DRAMA.format(scene=scene_for(piece).rstrip(". "))


def make(piece: Piece, out_dir: Path, paint=art.paint, render=cards.render, cast_refs=None) -> dict:
    """Paints the picture once and renders thumb.jpg (16:9), for longs thumb_b.jpg (the other script) and for Shorts cover.jpg
    (9:16). Returns their paths. cast_refs is accepted for old callers and not used: the picture is a sight, not our cast's faces."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = "9:16" if piece.kind == "short" else "16:9"
    panel = paint(paint_prompt(piece), out_dir / "reaction.png", aspect=aspect)
    focus = "50% 30%" if piece.kind == "short" else "50% 50%"
    data = lambda script, f: {"name": name_for(piece, script), "words": words_for(piece, script), "panel_path": panel, "focus": f}
    pack = pack_for(piece)
    if pack:                                                                  # A = the information-rich layout, B = the topic-name layout: the click test picks
        out = {"thumb": render("thumb3", {"panel_path": panel, "data_json": json.dumps(pack, ensure_ascii=False)}, out_dir / "thumb.jpg", (1280, 720)),
               "thumb_b": render("thumb2", data(None, focus), out_dir / "thumb_b.jpg", (1280, 720))}
        return out
    out = {"thumb": render("thumb2", data(None, focus), out_dir / "thumb.jpg", (1280, 720))}
    alt = other_script(piece) if piece.kind == "long" else None
    if alt:                                                                   # same picture, other letters: no extra picture cost
        out["thumb_b"] = render("thumb2", data(alt, focus), out_dir / "thumb_b.jpg", (1280, 720))
    if piece.kind == "short":
        from .config import playbook
        if playbook(piece.id):                                                # founder, 30 Nov 2026: "Yes covers"
            out["cover"] = question_cover(piece, panel, out_dir, render)
        else:
            out["cover"] = render("thumb2", data(None, "50% 50%"), out_dir / "cover.jpg", (1080, 1920))
    return out


ACCENT = {"sglearning": "#FFE14D", "arthvan": "#FF9F1C"}
CHIP = {"sglearning": "LEARNING WITH SG", "arthvan": "SG-MYTH-WORLD"}
BANDS = {"top": (0.15, 0.41), "low": (0.57, 0.80)}        # where the question may sit, as shares of the height (templates/cover3.html)
COVER_DIR = Path(__file__).resolve().parent.parent / "inbox" / "cover"     # <piece id>.jpg here is used as the cover's picture as it is


def cover_title(piece: Piece) -> str:
    """The Short's title without its emoji: the question a stranger reads on the cover, the starred word in the channel's colour."""
    import unicodedata
    title = str((piece.script or {}).get("title") or (piece.script or {}).get("hook") or "")
    # symbols (emoji), their joiners and variation marks go; letters, Devanagari vowel signs, digits and punctuation stay
    kept = "".join(ch for ch in title if unicodedata.category(ch) not in ("So", "Sk", "Cs", "Cn", "Co") and ch not in "\u200d\ufe0f\ufe0e")
    return " ".join(kept.split())


def _busy(img, band: tuple) -> float:
    """How much detail a horizontal band of the picture holds: the subject is where the edges are."""
    from PIL import ImageFilter, ImageStat
    w, h = img.size
    part = img.crop((int(w * 0.07), int(h * band[0]), int(w * 0.93), int(h * band[1]))).convert("L").filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(part).mean[0]


def text_position(picture: Path) -> str:
    """"top" or "low" without a model: the calmer of the two bands. A rough guess (a patterned dress reads as busy as a face), used
    only when the model that looks at the frames (pick) cannot be asked."""
    try:
        from PIL import Image
        with Image.open(picture) as img:
            img = img.convert("RGB").resize((270, 480))
            return "low" if _busy(img, BANDS["low"]) < _busy(img, BANDS["top"]) else "top"
    except Exception:                                                         # noqa: BLE001  an unreadable picture still gets a cover
        return "top"


SHOTS_PER_CLIP, MAX_CLIPS = 5, 3


def clip_frames(piece: Piece, out_dir: Path, clips_root: Path | None = None) -> list:
    """One frame from the middle of each 2-second shot of the founder's own moving clips for this Short, in order; [] when it has none.
    His clips make better covers than a painted scene: brighter, closer, mid-action (the samples he approved were all clip frames)."""
    import subprocess
    if clips_root is None:
        from . import storyframe
        clips_root = storyframe.SCENE_CLIPS
    out = []
    for c, clip in enumerate(sorted((Path(clips_root) / str(piece.id)).glob("clip*.mp4"))[:MAX_CLIPS]):
        for k in range(SHOTS_PER_CLIP):
            frame = Path(out_dir) / f"cover-frame-{c}-{k}.jpg"
            got = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{k * 2 + 1.0:.1f}", "-i", str(clip), "-frames:v", "1", "-q:v", "2", str(frame)])
            if not got.returncode and frame.exists() and frame.stat().st_size > 5_000:
                out.append(frame)
    return out


def _lively(frame: Path) -> float:
    from PIL import Image, ImageFilter, ImageStat
    with Image.open(frame) as img:
        small = img.convert("RGB").resize((180, 320))
        _h, sat, val = (x / 255 for x in ImageStat.Stat(small.convert("HSV")).mean)
        sharp = min(1.0, ImageStat.Stat(small.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0] / 40)
    return sat * 0.4 + min(val, 0.75) * 0.4 + sharp * 0.2                     # very bright frames gain nothing more: a white wall is not a subject


PICK = """These {n} pictures are numbered 1 to {n} in the order given. One of them becomes the COVER of a short video for Indian viewers whose
title is: "{title}". The title will be printed in big letters either in the UPPER part of the picture (from 15% to 41% of its height) or
in the LOWER part (57% to 80%).

Choose the picture that best shows what the TITLE is about (never a picture of some other thing, however pretty), with one clear subject
large in the frame, bright, and with no readable or garbled writing in it. Then choose where the title goes so that it does NOT cover a
face or the main subject. Reply with JSON only: {{"picture": <number>, "text": "top" or "low", "why": "<ten words>"}}"""
PICK_MODEL = "gemini-3.8-flash"


def _ask_pick(frames: list, title: str) -> dict:
    import base64
    from . import gemini
    parts = [{"inlineData": {"mimeType": "image/jpeg" if Path(f).suffix.lower() in (".jpg", ".jpeg") else "image/png",
                             "data": base64.b64encode(Path(f).read_bytes()).decode()}} for f in frames]
    body = {"contents": [{"parts": parts + [{"text": PICK.format(n=len(frames), title=title)}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json", "maxOutputTokens": 2000}}
    return json.loads(gemini.text(gemini.generate(PICK_MODEL, body)))


def pick(frames: list, title: str, ask=_ask_pick) -> tuple:
    """(picture, "top" | "low") for the cover: a model looks at the candidate pictures and the title and says which one shows the
    subject and where the letters do not cover it (30 Nov 2026: the liveliest frame of the Minecraft Short's clips was a wedding hall,
    and a guess from edges put the title over the doll's head). Without the model: the liveliest frame of the FIRST clip (the
    opening event, which is the subject), else the first picture, and the calmer band."""
    try:
        got = ask(frames, title)
        i = int(got.get("picture")) - 1
        if 0 <= i < len(frames) and got.get("text") in BANDS:
            return frames[i], got["text"]
    except Exception as e:                                                    # noqa: BLE001  the cover is made either way
        print(f"cover: the frames could not be judged ({type(e).__name__}); taking the liveliest of the first clip", flush=True)
    first = [f for f in frames if "cover-frame-0-" in Path(f).name]
    picture = max(first, key=_lively) if first else frames[0]
    return picture, text_position(picture)


def question_cover(piece: Piece, panel: Path, out_dir: Path, render=cards.render, clips_root: Path | None = None, ask=_ask_pick) -> Path:
    from . import storyframe
    title = cover_title(piece)
    own = COVER_DIR / f"{piece.id}.jpg"
    if own.exists():
        picture, pos = own, pick([own], title, ask)[1]
    else:
        frames = clip_frames(piece, out_dir, clips_root)
        picture, pos = pick(frames + [panel], title, ask)
        for f in frames:
            if f != picture:
                f.unlink(missing_ok=True)
    return render("cover3", {"panel_path": picture, "title_html": storyframe.title_html(title), "pos": pos,
                             "accent": ACCENT.get(piece.channel, "#FFE14D"), "chip": CHIP.get(piece.channel, "")},
                  Path(out_dir) / "cover.jpg", (1080, 1920))
