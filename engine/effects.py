"""Seven on-screen effects, kept ready for a video that asks for one (founder, 8 Dec 2026: "Build all to use in future if needs to be").

Nothing here runs by itself: no build calls this module. An effect is drawn in code over a finished clip, so the picture and the voice
stay exactly as they are. The founder's videos have no person on camera, so the effects that the internet builds "around you" are built
around a point of the picture instead (cx, cy as shares of the frame).

    glass-widgets  floating glass panels with a figure and a label
    orbit          thumbnails circling a point of the picture
    spotlight      the frame darkens and one spot stays lit
    todo           a checklist whose lines tick off at given seconds
    timeline       an editing timeline with a glowing playhead along the bottom
    match-cut      fast cuts between news pages with the same word locked in one place (makes its own picture)
    apple-toggles  phone-style switches that flip on at given seconds

Use:  python -m engine.effects <effect> <in.mp4> <out.mp4> ['{"json": "params"}']
      effects.apply("todo", src, out, {"title": "...", "items": [{"text": "...", "at": 1.0}]})

Remember the layers test of November 2026: drawings on top made the Shorts skipped more. Try an effect on one video before any habit."""
import json
import math
import subprocess
import sys
from pathlib import Path

from .config import ASSETS_DIR

FPS = 30
INK, WHITE, YELLOW, GREEN, RED = (20, 22, 28), (255, 255, 255), (255, 214, 10), (52, 199, 89), (255, 59, 48)
TRACK_COLOURS = [(88, 86, 214), (255, 149, 0), (52, 199, 89), (0, 122, 255), (255, 45, 85)]


def _font(size: int, text: str = ""):
    from PIL import ImageFont
    name = "NotoSansDevanagari.ttf" if any("ऀ" <= ch <= "ॿ" for ch in text) else "Inter.ttf"
    try:
        f = ImageFont.truetype(str(Path(ASSETS_DIR) / "fonts" / name), size)
        try:
            f.set_variation_by_name("Bold")          # the variable font is drawn bold; a font without weights stays as it is
        except Exception:
            pass
        return f
    except OSError:
        return ImageFont.load_default()


def ease(x: float) -> float:
    """Ease-out: fast start, soft landing. 0 before the start, 1 after the end."""
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _since(t: float, at: float, over: float = 0.35) -> float:
    return ease((t - at) / over)


def _blank(size):
    from PIL import Image
    return Image.new("RGBA", size, (0, 0, 0, 0))


def _glass(img, box, radius=28, alpha=1.0, tint=(255, 255, 255)):
    """A glass panel: soft shadow, pale see-through body, bright rim."""
    from PIL import Image, ImageDraw, ImageFilter
    x0, y0, x1, y1 = [int(v) for v in box]
    pad = 30
    shadow = Image.new("RGBA", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + 8, pad + x1 - x0, pad + 8 + y1 - y0), radius, fill=(0, 0, 0, int(90 * alpha)))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (max(0, x0 - pad), max(0, y0 - pad)))
    panel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle((x0, y0, x1, y1), radius, fill=tint + (int(110 * alpha),), outline=(255, 255, 255, int(170 * alpha)), width=3)
    img.alpha_composite(panel)


def _fit(d, text, size, width):
    """The largest size up to `size` at which `text` is no wider than `width`."""
    while size > 12 and d.textlength(text, font=_font(size, text)) > width:
        size -= 2
    return size


def _text(d, xy, text, size, fill=WHITE, alpha=1.0, anchor="la", stroke=3, width=None):
    if width:
        size = _fit(d, text, size, width)
    d.text(xy, text, font=_font(size, text), fill=fill + (int(255 * alpha),), anchor=anchor,
           stroke_width=stroke, stroke_fill=(0, 0, 0, int(150 * alpha)))


# ---------------------------------------------------------------- the effects: each returns one see-through frame for second t

def glass_widgets(t, dur, size, p):
    """p: panels [{big, label, x, y, at}] with x, y as shares of the frame (the panel's centre)."""
    from PIL import ImageDraw
    W, H = size
    img = _blank(size)
    for i, w in enumerate(p.get("panels", [])):
        a = _since(t, float(w.get("at", 0.3 * i)))
        if a <= 0:
            continue
        pw, ph = int(W * 0.44), int(W * 0.25)
        cx = w.get("x", 0.5) * W
        cy = w.get("y", 0.5) * H + math.sin(t * 1.6 + i * 1.7) * H * 0.006 + (1 - a) * H * 0.03      # rises in, then floats
        box = (cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2)
        _glass(img, box, alpha=a)
        d = ImageDraw.Draw(img)
        _text(d, (cx, cy - ph * 0.14), str(w.get("big", "")), int(ph * 0.42), YELLOW, a, "mm", width=pw * 0.86)
        _text(d, (cx, cy + ph * 0.27), str(w.get("label", "")), int(ph * 0.17), WHITE, a, "mm", 2, width=pw * 0.86)
    return img


def orbit(t, dur, size, p, _cache={}):
    """p: images [paths], cx, cy (shares), radius (share of the width), turn (seconds for one round)."""
    from PIL import Image, ImageDraw
    W, H = size
    img = _blank(size)
    paths = p.get("images", [])
    if not paths:
        return img
    cx, cy, rx = p.get("cx", 0.5) * W, p.get("cy", 0.42) * H, p.get("radius", 0.36) * W
    ry, tw = rx * 0.34, int(W * 0.34)
    grow = _since(t, 0, 0.6)
    spots = []
    for i, path in enumerate(paths):
        ang = 2 * math.pi * (i / len(paths) + t / float(p.get("turn", 6.0)))
        spots.append((math.sin(ang), math.cos(ang), path))
    for depth, side, path in sorted(spots):                                   # far ones first, so near ones cover them
        key = (path, tw)
        if key not in _cache:
            th = Image.open(path).convert("RGBA")
            th = th.resize((tw, max(1, int(tw * th.height / th.width))), Image.LANCZOS)
            mask = Image.new("L", th.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, th.width - 1, th.height - 1), 18, fill=255)
            th.putalpha(mask)
            _cache[key] = th
        th = _cache[key]
        scale = (0.62 + 0.38 * (depth + 1) / 2) * grow
        if scale <= 0.02:
            continue
        s = th.resize((max(1, int(th.width * scale)), max(1, int(th.height * scale))), Image.BILINEAR)
        if depth < 0:                                                         # the far half is dimmer
            s.putalpha(s.getchannel("A").point(lambda v, k=0.55 + 0.45 * (depth + 1): int(v * k)))
        x, y = int(cx + side * rx * grow - s.width / 2), int(cy + depth * ry * grow - s.height / 2)
        frame = _blank(size)
        ImageDraw.Draw(frame).rounded_rectangle((x - 4, y - 4, x + s.width + 3, y + s.height + 3), 20, fill=(255, 255, 255, 230 if depth >= 0 else 130))
        frame.paste(s, (x, y), s)
        img.alpha_composite(frame)
    return img


def spotlight(t, dur, size, p, _cache={}):
    """p: cx, cy (shares), radius (share of the width), at, dark (0-1). The frame darkens; the spot stays lit."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = size
    key = (size, p.get("cx", 0.5), p.get("cy", 0.45), p.get("radius", 0.30))
    if key not in _cache:
        small = (W // 8, H // 8)
        m = Image.new("L", small, 255)
        cx, cy, r = key[1] * small[0], key[2] * small[1], key[3] * small[0]
        ImageDraw.Draw(m).ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
        _cache[key] = m.filter(ImageFilter.GaussianBlur(r * 0.30)).resize(size, Image.BILINEAR)
    k = _since(t, float(p.get("at", 0.0)), 0.6) * float(p.get("dark", 0.72))
    img = Image.new("RGBA", size, (0, 0, 0, 255))
    img.putalpha(_cache[key].point(lambda v: int(v * k)))
    return img


def todo(t, dur, size, p):
    """p: title, items [{text, at}], x, y (shares, the card's top left), width (share). A line ticks green at its second."""
    from PIL import ImageDraw
    W, H = size
    img = _blank(size)
    items = p.get("items", [])
    a = _since(t, 0)
    row, pad = int(W * 0.105), int(W * 0.045)
    cw = int(W * p.get("width", 0.80))
    x0, y0 = int(W * p.get("x", 0.10)), int(H * p.get("y", 0.14) + (1 - a) * H * 0.03)
    ch = pad * 2 + int(row * 1.1) + row * len(items)
    _glass(img, (x0, y0, x0 + cw, y0 + ch), alpha=a, tint=(30, 32, 40))
    d = ImageDraw.Draw(img)
    _text(d, (x0 + pad, y0 + pad + row * 0.45), str(p.get("title", "")), int(row * 0.50), YELLOW, a, "lm")
    for i, it in enumerate(items):
        cy = y0 + pad + int(row * 1.1) + row * i + row // 2
        done = _since(t, float(it.get("at", 1e9)), 0.25)
        b = int(row * 0.50)
        bx = x0 + pad
        d.rounded_rectangle((bx, cy - b // 2, bx + b, cy + b // 2), 10, outline=WHITE + (int(230 * a),), width=4,
                            fill=GREEN + (int(255 * done * a),))
        if done > 0:                                                          # the tick is drawn stroke by stroke
            pts = [(bx + b * 0.22, cy), (bx + b * 0.43, cy + b * 0.22), (bx + b * 0.80, cy - b * 0.24)]
            first = min(1.0, done * 2)
            mid = (pts[0][0] + (pts[1][0] - pts[0][0]) * first, pts[0][1] + (pts[1][1] - pts[0][1]) * first)
            d.line([pts[0], mid], fill=WHITE + (255,), width=6)
            if done > 0.5:
                second = (done - 0.5) * 2
                d.line([pts[1], (pts[1][0] + (pts[2][0] - pts[1][0]) * second, pts[1][1] + (pts[2][1] - pts[1][1]) * second)], fill=WHITE + (255,), width=6)
        _text(d, (bx + b + pad * 0.7, cy), str(it.get("text", "")), int(row * 0.42), WHITE, a * (1 - 0.35 * done), "lm", 2)
    return img


def timeline(t, dur, size, p):
    """p: tracks [[share, share, ...], ...] (clip lengths per track), y (share). An editing timeline; the playhead follows the video."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = size
    img = _blank(size)
    tracks = p.get("tracks") or [[0.22, 0.30, 0.18, 0.30], [0.45, 0.55], [0.15, 0.25, 0.35, 0.25]]
    a = _since(t, 0)
    th, gap, pad = int(W * 0.045), int(W * 0.012), int(W * 0.03)
    x0, x1 = int(W * 0.04), int(W * 0.96)
    h = pad * 2 + len(tracks) * th + (len(tracks) - 1) * gap
    y0 = int(H * p.get("y", 0.80) + (1 - a) * H * 0.03)
    _glass(img, (x0, y0, x1, y0 + h), radius=22, alpha=a, tint=(18, 20, 26))
    d = ImageDraw.Draw(img)
    inner = x1 - x0 - 2 * pad
    for r, clips in enumerate(tracks):
        x, y = x0 + pad, y0 + pad + r * (th + gap)
        for c, share in enumerate(clips):
            w = int(inner * share / max(sum(clips), 1e-6))
            d.rounded_rectangle((x + 2, y, x + w - 3, y + th), 8, fill=TRACK_COLOURS[(r * 2 + c) % len(TRACK_COLOURS)] + (int(235 * a),))
            x += w
    px = x0 + pad + int(inner * max(0.0, min(1.0, t / max(dur, 1e-6))))
    glow = _blank(size)
    ImageDraw.Draw(glow).rectangle((px - 7, y0 - 14, px + 7, y0 + h + 14), fill=YELLOW + (int(200 * a),))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(img)
    d.rectangle((px - 2, y0 - 14, px + 2, y0 + h + 14), fill=WHITE + (int(255 * a),))
    d.polygon([(px - 14, y0 - 30), (px + 14, y0 - 30), (px, y0 - 8)], fill=YELLOW + (int(255 * a),))
    return img


def apple_toggles(t, dur, size, p):
    """p: items [{label, at}], x, y (shares), width (share). Phone-style rows; a switch slides on and turns green at its second."""
    from PIL import ImageDraw
    W, H = size
    img = _blank(size)
    items = p.get("items", [])
    a = _since(t, 0)
    row, pad = int(W * 0.125), int(W * 0.045)
    cw = int(W * p.get("width", 0.80))
    x0, y0 = int(W * p.get("x", 0.10)), int(H * p.get("y", 0.16) + (1 - a) * H * 0.03)
    _glass(img, (x0, y0, x0 + cw, y0 + row * len(items) + pad), alpha=a, tint=(245, 245, 247))
    d = ImageDraw.Draw(img)
    for i, it in enumerate(items):
        cy = y0 + pad // 2 + row * i + row // 2
        on = _since(t, float(it.get("at", 1e9)), 0.28)
        if i:
            d.line((x0 + pad, cy - row // 2, x0 + cw - pad, cy - row // 2), fill=(255, 255, 255, int(90 * a)), width=2)
        _text(d, (x0 + pad, cy), str(it.get("label", "")), int(row * 0.36), WHITE, a, "lm", 2)
        sw, sh = int(row * 0.98), int(row * 0.58)
        sx = x0 + cw - pad - sw
        off = (120, 120, 128)
        track = tuple(int(off[k] + (GREEN[k] - off[k]) * on) for k in range(3))
        d.rounded_rectangle((sx, cy - sh // 2, sx + sw, cy + sh // 2), sh // 2, fill=track + (int(255 * a),))
        kr = sh // 2 - 5
        kx = sx + sh // 2 + (sw - sh) * on
        d.ellipse((kx - kr, cy - kr, kx + kr, cy + kr), fill=WHITE + (int(255 * a),))
    return img


PAGES = [((250, 247, 240), INK, (190, 30, 30)), ((255, 255, 255), INK, (0, 90, 200)), ((18, 20, 26), WHITE, (255, 149, 0)),
         ((255, 244, 225), INK, (20, 120, 70)), ((235, 240, 248), INK, (120, 40, 160))]


def match_cut(t, dur, size, p):
    """p: word, pages [{source, before, after}], every (seconds per page). A new page each cut; the word never moves or changes size.
    Opaque: this effect is its own picture."""
    from PIL import Image, ImageDraw
    W, H = size
    word = str(p.get("word", "WORD"))
    pages = p.get("pages") or [{}]
    i = int(t / float(p.get("every", 0.28))) % len(pages)
    page = pages[i]
    bg, ink, accent = PAGES[i % len(PAGES)]
    img = Image.new("RGBA", size, bg + (255,))
    d = ImageDraw.Draw(img)
    fw = _font(int(W * 0.105), word)
    wx, wy = W // 2, int(H * 0.47)                                           # the lock: same place, same size on every page
    x0, y0, x1, y1 = d.textbbox((wx, wy), word, font=fw, anchor="mm")
    d.rectangle((0, 0, W, int(H * 0.012)), fill=accent + (255,))
    head = [W * 0.05, W * 0.062, W * 0.045, W * 0.07, W * 0.055][i % 5]       # each page has its own masthead and line sizes
    d.text((W * 0.06, H * (0.07 + 0.02 * (i % 3))), str(page.get("source", "NEWS")).upper(), font=_font(int(head)), fill=accent + (255,))
    d.line((W * 0.06, H * 0.16, W * 0.94, H * 0.16), fill=ink + (90,), width=3)
    side = str(page.get("before", "")) + str(page.get("after", ""))
    room = min(x0, W - x1) - W * 0.05                                         # the words beside the lock never leave the page
    longest = max(str(page.get("before", "")), str(page.get("after", "")), key=len)
    body = _font(_fit(d, longest, int(W * (0.050 + 0.006 * (i % 3))), room), side)
    d.text((x0 - W * 0.02, wy), str(page.get("before", "")), font=body, fill=ink + (255,), anchor="rm")
    d.text((x1 + W * 0.02, wy), str(page.get("after", "")), font=body, fill=ink + (255,), anchor="lm")
    for k in range(14):                                                       # grey lines stand for the rest of the article
        y = H * 0.20 + k * H * 0.047 + (i % 4) * H * 0.006
        if abs(y - wy) < H * 0.05:
            continue
        d.rounded_rectangle((W * 0.06, y, W * (0.94 - 0.11 * ((k * 7 + i * 3) % 4)), y + H * 0.012), 6, fill=ink + (38,))
    d.rounded_rectangle((x0 - 18, y0 - 14, x1 + 18, y1 + 14), 10, fill=YELLOW + (255,))
    d.text((wx, wy), word, font=fw, fill=INK + (255,), anchor="mm")
    return img


EFFECTS = {"glass-widgets": glass_widgets, "orbit": orbit, "spotlight": spotlight, "todo": todo, "timeline": timeline,
           "match-cut": match_cut, "apple-toggles": apple_toggles}


# ---------------------------------------------------------------- putting an effect on a clip

def probe(src: Path) -> tuple:
    """(width, height, seconds) of a video file."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                          "-of", "json", str(src)], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    return int(j["streams"][0]["width"]), int(j["streams"][0]["height"]), float(j["format"]["duration"])


def apply(effect: str, src, out, params: dict | None = None, start: float = 0.0, seconds: float | None = None, run=subprocess.Popen) -> Path:
    """Draw `effect` over `src` from `start` for `seconds` (to the end when left out) and write `out`. The sound is copied untouched.
    For match-cut, `src` may be None: the effect is its own picture, 1080x1920 unless params give "size"."""
    if effect not in EFFECTS:
        raise ValueError(f"no effect called {effect!r}; there are: {', '.join(EFFECTS)}")
    params, out = params or {}, Path(out)
    if src is None:
        W, H = params.get("size", (1080, 1920))
        seconds = float(seconds or 3.0)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(out)]
    else:
        W, H, total = probe(Path(src))
        seconds = float(seconds if seconds is not None else total - start)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-filter_complex", f"[1:v]setpts=PTS+{start}/TB[fx];[0:v][fx]overlay=eof_action=pass[v]", "-map", "[v]", "-map", "0:a?",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "copy", str(out)]
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = run(cmd, stdin=subprocess.PIPE)
    draw = EFFECTS[effect]
    for n in range(int(round(seconds * FPS))):
        proc.stdin.write(draw(n / FPS, seconds, (W, H), params).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg could not write {out}")
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 3:
        print(__doc__)
        return 2
    effect, src, out = argv[:3]
    params = json.loads(argv[3]) if len(argv) > 3 else {}
    print(apply(effect, None if src == "-" else src, out, params, seconds=params.pop("seconds", None)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
