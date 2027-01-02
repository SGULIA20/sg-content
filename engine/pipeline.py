"""One piece from topic to scheduled upload, every step behind an injectable function (spec §3 steps 1-10, §7)."""
import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import art, artbatch, assemble, buffer, cards, cartoon, cast, claims, costs, gemini, intro, lint, newscard, opening, pieces, qa, research, secrets, slots, storyframe, telegram, topics, voice, voicebatch, watch, writer, youtube
from .config import CHANNELS, INSTAGRAM_CAROUSEL, ROOT, VIDEO, story_words
from .pieces import Piece

TOPIC_TRIES = 3
def is_story(piece: Piece) -> bool:
    from .config import is_story as _is
    return _is(piece.channel, piece.kind)
QA_TOO_LONG = re.compile(r"duration: ([\d.]+)s, allowed [\d.]+-([\d.]+)s")
RESUMABLE = {"written", "voicing", "voiced", "painting", "drawn", "assembled", "failed-voice", "failed-art", "qa_failed", "intro-wait"}
DAILY_DRAFTS, DAILY_RESEARCH = 6, 4     # per piece per quota day: a piece that keeps failing stops and waits for tomorrow instead of looping (24 Oct 2026)
PARKED_WRITE = "writing"      # the draft is cooking in Claude's batch lane; topic, facts and the research sheet stay on the piece
HANDLE = "@sanjeev_gulia"
LONG_TARGET_MINUTES = {"sglearning": 12, "arthvan": 14}


@dataclass
class Deps:
    topic: Callable            # (piece, used: set) -> dict | None
    research: Callable         # (topic, channel) -> fact sheet
    write: Callable            # (piece, sheet, library, hashtags) -> {"script", "writer", "note"}
    say: Callable              # (text, voice_id, out_wav) -> seconds
    paint: Callable            # (prompt, out, **kw) -> Path
    avatar: Callable           # (pose) -> Path
    render_card: Callable      # (kind, data, out, size) -> Path
    build: Callable            # (piece, lines, visuals, size, out_dir, **kw) -> Path
    qa: Callable               # (path, kind, voiced_seconds, caption_cues, **kw) -> reasons
    upload: Callable           # (piece, video, thumb) -> youtube id
    lint: Callable             # (piece, prior_scripts) -> reasons
    claims_check: Callable     # (piece) -> unmatched numbers
    commons: Callable          # (query, out_dir) -> {path, credit} | None
    library: list = field(default_factory=list)
    hashtags: dict = field(default_factory=dict)
    voice_id: str = ""
    pack: Callable = None        # (piece) -> parts, for the Gemini presenter-clip path
    pack_send: Callable = None   # (piece, text) -> Path
    cartoon: Callable = None     # (wav, seconds, size, out, mood) -> mp4: code-animated cartoon presenter for avatar scenes
    opening_xray: Callable = None  # (piece, video, review) -> {"action", "faults", "scenes"}: engine/openingxray.py (founder, 1 Jan 2027)
    av_xray: Callable = None       # (piece, video) -> {"action", "fixed", "faults"}: engine/avxray.py, the final file's sound and picture
    story_build: Callable = None # (piece, lines, panels, size, out_dir) -> mp4: illustrated-story frame (title band, panel, caption band)
    cast_refs: Callable = None   # (prompt) -> reference PNGs of the cast members the panel names
    subtitles: Callable = None   # (piece, out_dir, video) -> writes SRTs and adds YouTube caption tracks (longs)
    voice_lines: Callable = None # (texts, voice_id, out_dir) -> [(wav, seconds)]: batched synthesis (several scenes per request)
    voice_batch: Callable = None # (piece, texts, voice_id) -> "ready" | "voicing": Gemini Batch API fills the voice cache (half price, no daily cap)
    art_batch: Callable = None   # (piece, jobs) -> "ready" | "painting": Gemini Batch API fills the picture cache at half price
    voice_check: Callable = None # (wav) -> transcript: every voiced line is read back and re-made if spoken twice or cut short
    animate_card: Callable = None  # (data, index, total, roundup, seconds, size, out) -> mp4: the moving news card (2 Nov 2026)
    slot_holders: Callable = None  # (piece) -> [video ids]: videos already scheduled for this piece's slot (6 Nov 2026: one day, one video)
    audit: Callable = None       # (piece, video) -> the full audit of the finished file, with its sound (engine/audit.py); report only
    intro_notify: Callable = None  # (text) -> None: set, the founder's 10-second avatar intro is asked for before every upload (engine/intro.py, 4 Nov 2026)
    pictures: Callable = None      # (piece, visuals, deps, out_dir, lines) -> dict: check, real photos, second pictures, dark lifted (engine/picturefix.py, 11 Dec 2026)
    watch: Callable = None         # (piece, video, out_dir) -> None: Claude looks at the finished video before upload, report only (engine/watch.py, 24 Nov 2026)
    look: Callable = None          # (piece, video) -> None: brightness, dark seconds, cuts and slow motion measured before upload; a dark Short is lifted (engine/look.py, 5 Dec 2026)


def _jsonable(d: dict) -> dict:
    """Topic dicts may carry datetimes from the feed parser; records and prompts want strings."""
    from datetime import date, datetime
    return {k: (v.isoformat() if isinstance(v, (datetime, date)) else v) for k, v in d.items()}


def _used(root: Path) -> tuple:
    """(links/topic ids used in the last 30 days, prior script texts for the originality check)."""
    links, ids, prior = set(), set(), []
    for p in pieces.list_all(root):
        if p.topic.get("link"):
            links.add(p.topic["link"])
        if p.topic.get("id"):
            ids.add(p.topic["id"])
        if p.script and p.status not in ("rejected",):
            prior.append(lint.script_text(p))
    return links | ids, prior


SHORT_PANEL_NOTE = (" Full-bleed tall picture filling the whole canvas edge to edge: no border, no frame, no panel outline, no empty box or blank"
                    " strip anywhere (26 Oct 2026: a comic-style panel came back framed with an empty box below). Keep the lower third calm"
                    " (floor, table, sea, sky or ground continuing the scene), with no face or key object there.")
LONG_PANEL_NOTE = (" Very wide cinematic frame; every face and the key object sit in the middle band, nothing important near the top or"
                   " bottom edge (31 Oct 2026: 4:5 panels lost the heads when fitted into the wide strip between the title and caption bands).")
LONG_FULL_NOTE = (" Full-bleed 16:9 picture filling the whole canvas edge to edge: no border, no frame, no panel outline. Keep the lower fifth"
                  " calm (ground, water, floor or sky continuing the scene), with no face or key object there.")
LONG_PANEL_ASPECT = "21:9"                     # the long video's picture strip is 1920x713 (about 2.7:1); 21:9 loses little


def is_hero(piece: Piece, i: int, root: Path = None) -> bool:
    """True for the first drawn picture(s) of a Short in the new-opening test (engine.opening reads content/hero-test.json)."""
    return opening.is_hero_scene(piece, i, Path(root) / "content" if root else None)


def panel_request(piece: Piece, prompt: str, hero: bool = False) -> tuple:
    """(full prompt, aspect) for one story panel. The half-price batch and the per-scene call must send exactly this, or the scene
    call misses the batch's cached picture and paints it again at full price (26-31 Oct 2026: every panel was paid twice)."""
    if piece.kind == "short" and opening.look_3d(piece):            # Learning Shorts from 3 Jan 2027: 3D animated, not realistic
        return art.style_3d_prompt(prompt + SHORT_PANEL_NOTE), "2:3"
    if piece.kind == "short" and hero:
        return art.hero_style_prompt(prompt + SHORT_PANEL_NOTE), "2:3"
    if hero:                                                       # a new-style long: the picture fills the 16:9 screen
        return art.hero_style_prompt(prompt + LONG_FULL_NOTE), "16:9"
    if piece.kind == "short":
        return art.style_prompt(piece.channel, prompt + SHORT_PANEL_NOTE), "2:3"
    return art.style_prompt(piece.channel, prompt + LONG_PANEL_NOTE), LONG_PANEL_ASPECT


def recent_openers(root: Path, piece: Piece, n: int = 5) -> list:
    """[(id, first picture prompt)] of the same channel's last n Shorts before this one."""
    rows = []
    for p in pieces.list_all(root):
        if p.channel == piece.channel and p.kind == "short" and p.id != piece.id and p.script and p.status != "rejected" \
                and p.publish_day < piece.publish_day:
            sc = (p.script.get("scenes") or [{}])[0]
            rows.append((p.publish_day, p.id, str((sc.get("visual") or {}).get("prompt") or "")))
    return [(pid, prompt) for _d, pid, prompt in sorted(rows)[-n:]]


FRESH_WEEKDAY = 6                  # Sunday's Short is always a new topic: no remakes (founder, 27 Oct 2026)


WEAK_VIEWS, WEAK_SETTLED_DAYS = 1000, 4         # founder, 27 Oct 2026: Reels under 1,000 Instagram views get a second chance, one a day
WEAK_NOTE = ("A SECOND CHANCE for a topic whose first Reel few people watched (it had {views} views). Same sourced facts, but a NEW "
             "angle: a sharper opening question, a different first picture, a different story moment. Never reuse its lines or its title.")


def weak_remake_topic(piece: Piece, root: Path, today: date | None = None) -> dict | None:
    """Mon-Sat: the oldest Short (either channel) under WEAK_VIEWS on Instagram, settled for WEAK_SETTLED_DAYS, never remade and not
    itself a remake, comes back as a fresh version in its own channel's slot. At most one per day across both channels."""
    if piece.kind != "short" or piece.publish_day.weekday() == FRESH_WEEKDAY:
        return None
    today = today or date.today()
    try:
        rows = json.loads((Path(root) / "logs" / "whatworks.json").read_text()).get("month") or []
    except (FileNotFoundError, ValueError):
        return None
    all_pieces = pieces.list_all(root)
    remade = {p.topic.get("remake_of") for p in all_pieces if p.topic.get("remake_of")}
    is_remake = {p.id for p in all_pieces if p.topic.get("remake_of")}
    if any(p.publish_day == piece.publish_day and p.id != piece.id and p.topic.get("remake_kind") == "weak" for p in all_pieces):
        return None                                                   # today's second chance is already the other channel's
    weak = sorted((r for r in rows if r.get("ig_views") is not None and r["ig_views"] < WEAK_VIEWS and r["id"] not in remade
                   and r["id"] not in is_remake and (today - date.fromisoformat(r["day"])).days >= WEAK_SETTLED_DAYS),
                  key=lambda r: (r["day"], r["id"]))
    if not weak or weak[0]["channel"] != piece.channel:
        return None
    orig = pieces.load(weak[0]["id"], root)
    if not (orig and orig.facts and orig.script):
        return None
    base = {k: v for k, v in orig.topic.items() if k not in ("look", "sheet", "revise", "rewrite")}
    return {**base, "id": f"{orig.topic.get('id') or orig.id}#second", "remake_of": orig.id, "remake_kind": "weak",
            "remake_note": WEAK_NOTE.format(views=weak[0]["ig_views"]), "remake_views": weak[0]["ig_views"], "remake_facts": orig.facts}


WEAK_REMAKES = False


FROM_LONG_NOTE = ("This Short is made from our own long video on the same subject, which went out the day before. LONG_SCENES is the part of "
                  "that script marked to stand alone as a Short; the facts are the long's checked facts. Write a new, complete Short from "
                  "them in this channel's Short format: one question, its answer, one surprising fact. It must be whole by itself: never "
                  "'watch the full video to find out', never a reference to 'earlier' or 'as we saw'. Use no fact that is not on the sheet. "
                  "Do not copy the long's sentences; say the same things in the Short's own brisk beats.")


def short_from_long(piece: Piece, root: Path, used: set = frozenset()) -> dict | None:
    """The Short of the day after a long is made from that long (founder, 28 Nov 2026: "can we make shorts from long videos ... will
    reduce headache of credit, limits" and "one long script should be written in a way that at least 1 short can be made out of it").
    No new research and the week's strongest topic twice. None when there is no long the day before, it has no script yet, another
    Short already used it, or this piece already tried it and was turned down (the planned topic follows)."""
    if piece.kind != "short" or piece.id.endswith("-news") or re.search(r"-x\d+$", piece.id):
        return None
    long_id = buffer.long_before(piece.channel, piece.publish_day)
    long_p = pieces.load(long_id, root) if long_id else None
    if not long_p or not long_p.script or not long_p.facts or long_p.status == "rejected":
        return None
    tid = f"{long_p.topic.get('id', long_id)}#short"
    if tid in used or any(p.topic.get("from_long") == long_id and p.id != piece.id for p in pieces.list_all(root) if p.kind == "short"):
        return None
    scenes = long_p.script.get("scenes") or []
    sec = long_p.script.get("short_section") or []
    if len(sec) == 2 and 1 <= sec[0] <= sec[1] <= len(scenes) and 3 <= sec[1] - sec[0] + 1 <= 12:
        scenes = scenes[sec[0] - 1:sec[1]]                              # the run the long's writer marked
    hooks = long_p.topic.get("hooks") or []
    return {"from_long": long_id, "id": tid, "hook": hooks[0] if hooks else long_p.script.get("hook", ""),
            "title": long_p.script.get("title") or long_p.topic.get("title") or long_p.topic.get("title_hi") or long_id,
            "long_scenes": [{k: sc.get(k) for k in ("vo", "label") if sc.get(k)} for sc in scenes], "long_facts": long_p.facts}


def founder_topics_only(root: Path) -> bool:
    """True while content/founder-topics.json says the founder chooses every topic himself (6 Dec 2026)."""
    try:
        return bool(json.loads((Path(root) / "content" / "founder-topics.json").read_text()).get("only"))
    except (OSError, ValueError):
        return False


def _pick_topic(piece: Piece, deps: Deps, root: Path, used: set) -> dict | None:
    if piece.topic.get("preset"):                                     # a topic chosen up front (the news Short, an extra Reel)
        return piece.topic["preset"]
    from . import weekly
    fixed = (weekly.load(Path(root) / "content" / "weekly-plan.json").get("entries") or {}).get(piece.id) or {}
    # founder, 3 Dec 2026 ("whole Dec is complete and fixed for shorts and long"): a topic he locked for this very slot outranks the
    # Short cut from yesterday's long. 4 Dec: Sunday's locked Char Dham Short was written as the Qin Shi Huang long's Short instead.
    own_long = None if fixed.get("locked") else short_from_long(piece, root, used)   # 28 Nov 2026: the day after a long, its Short; it outranks the plan
    if own_long:
        return own_long
    if founder_topics_only(root) and not fixed.get("locked"):
        # founder, 6 Dec 2026: "Ask me topics before draft any short or any long for both channels. Will search myself and share you
        # the topics". A slot holds only a topic he gave (locked in the plan) or the Short cut from his long; nothing else is drafted.
        from . import once
        if once.fresh(f"needs-founder-topic:{piece.id}", piece.id, hours=24, root=root):
            (deps.intro_notify or (lambda text: None))(
                f"📝 {piece.id} ({piece.publish_day}): no topic from you yet, so nothing is drafted. Send me the topic for this slot.")
        return None
    planned = weekly.topic_for(root, piece, used)                    # 8 Nov 2026: the weekly YouTube research plan outranks a remake of our own weak Reel
    from . import themes
    # 19 Nov 2026: this early return skipped the day-to-day theme rule, so the 26 Nov SG-MYTH long was a Ramayan story two days after one
    if planned and (planned.get("locked") or planned.get("trend") or planned.get("viral") or themes.allowed(planned, themes.blocked(root, piece), piece.channel)):   # a viral subject does not wait its turn; the founder's own choice is never turned down by the theme rule
        return planned
    own = (weekly.load(Path(root) / "content" / "weekly-plan.json").get("entries") or {}).get(piece.id) or {}
    if own.get("locked"):
        # founder, 2 Dec 2026, on his December chart: "do not change anything until not told by me; if any limitations then before
        # change let me know clearly". His topic could not be made (its research found nothing): nothing is put in its place.
        from . import once
        if once.fresh(f"locked-topic-failed:{piece.id}", str(own.get("id")), root=root):
            (deps.intro_notify or (lambda text: None))(
                f"🔒 {piece.id}: your chosen topic could not be made ({str(own.get('title') or '')[:80]}). Nothing was put in its place. "
                f"Tell me whether to try it again, change its angle, or give another topic.")
        return None
    slot = piece.id == slots.piece_id(piece.publish_day, piece.channel, piece.kind)      # a daily slot, not an extra or a news Reel
    tell = deps.intro_notify or (lambda text: None)
    if slot:
        # founder, 28 Nov 2026 ("why are we still doing non trending topics??"): the old bank never fills a slot quietly. The next
        # topic of the same morning's trending search comes first, and he is told either way.
        spare = weekly.reserve_for(root, piece, used)
        if spare and themes.allowed(spare, themes.blocked(root, piece), piece.channel):
            was = (weekly.load(Path(root) / "content" / "weekly-plan.json").get("entries") or {}).get(piece.id) or {}
            tell(f"🔁 {piece.id}: its planned topic could not be made ({str(was.get('title') or 'none planned')[:70]}). "
                 f"It takes the next trending topic from this morning's search: {str(spare.get('title') or '')[:80]}.")
            return spare
    # founder, 10 Nov 2026 ("why again America, SIP, share market?"): a planned topic that failed is followed by the next fresh topic, never
    # by a second chance of a weak old Reel; the weak ones were all US-stocks, SIP and market stories, so the same subjects kept returning
    remake = None if (not WEAK_REMAKES or piece.id.endswith("-news") or re.search(r"-x\d+$", piece.id)) else weak_remake_topic(piece, root)
    if remake:
        return remake
    if piece.channel == "arthvan" and piece.kind == "short" and not is_story(piece):
        long_id = buffer.long_for_short(piece.channel, piece.publish_day)
        long_p = pieces.load(long_id, root)
        if not long_p or not long_p.script:                       # launch week: tease the coming long instead
            long_id = buffer.next_long_for_short(piece.channel, piece.publish_day)
            long_p = pieces.load(long_id, root)
        if not long_p or not long_p.script:
            return None
        siblings = [p for p in pieces.list_all(root) if p.channel == "arthvan" and p.kind == "short" and p.topic.get("from_long") == long_id and p.id != piece.id]
        hooks = long_p.topic.get("hooks") or []
        hook = hooks[len(siblings) % len(hooks)] if hooks else long_p.script.get("hook", "")
        return {"from_long": long_id, "id": f"{long_p.topic.get('id', long_id)}#short{len(siblings) + 1}", "hook": hook,
                "title": long_p.topic.get("title_hi", long_id), "long_scenes": long_p.script["scenes"], "long_facts": long_p.facts}
    topic = deps.topic(piece, used)
    return topic            # an empty daily slot is silent (founder, 28 Nov 2026: "I dont want to see any message that no trending topics"); the next search fills it


def place_key(piece: Piece) -> str:
    """The place a myth Short is about, as one search word ("Konark, Odisha" -> "Konark"), only when the script itself names it:
    a remade topic can carry the first story's place (2 Nov: place Abhaneri, story about Kedarnath), and a wrong photo is worse than none."""
    place = str((piece.topic or {}).get("place") or "")
    key = place.split(",")[0].split(" to ")[0].strip()
    said = " ".join([str((piece.script or {}).get("title", "")), str((piece.script or {}).get("hook", ""))]).lower()
    return key if key and key.lower() in said else ""


def _place_photo(piece: Piece, deps: Deps, out_dir: Path, out: Path, scene: dict) -> Path | None:
    """Founder, 30 Oct 2026 ("B"): a myth Short opens on a real photo of its place (free-licensed, Wikimedia Commons, credited),
    which stops the scroll better than a drawing of it; the drawn story follows. None when no fitting photo is found."""
    key = place_key(piece)
    if not (key and deps.commons):
        return None
    try:
        got = deps.commons(key, out_dir / "photos")
    except Exception as e:
        print(f"{piece.id}: no place photo ({secrets.scrub(str(e))[:80]})", flush=True)
        return None
    if not got or key.lower() not in str(got.get("title", "")).lower():
        return None
    piece.topic.setdefault("credits", []).append(got["credit"])
    scene["credit"] = got["credit"]
    shutil.copy(got["path"], out)
    return out


def graphics(piece: Piece) -> bool:
    """News Reels drawn as code-made cards, no paid pictures (founder, 30 Oct 2026)."""
    t = piece.topic or {}
    return bool(t.get("graphics") or (t.get("preset") or {}).get("graphics"))


def _newscard(piece: Piece, i: int, scene: dict, deps: Deps, out: Path, size: tuple, line=None) -> Path:
    from . import newscard, storyframe
    t = {**(piece.topic.get("preset") or {}), **piece.topic}
    scenes = piece.script["scenes"]
    roundup = "TOP 10 ROUNDUP" in str(t.get("summary", ""))
    data = newscard.data(scene, i, len(scenes), t.get("category") or "money", roundup)
    card_size = (size[0], size[1] - int(size[1] * storyframe.TOP))
    still = deps.render_card("newscard", data, out, card_size)            # kept: the thumbnail is made from the first card
    if newscard.MOTION and line is not None and getattr(deps, "animate_card", None):
        try:
            return deps.animate_card(data, i, len(scenes), roundup, line[1] + assemble.PAD_S, card_size, out.with_suffix(".mp4"))
        except Exception as e:                                             # a still card is better than no Reel
            print(f"moving card {i} failed ({type(e).__name__}: {str(e)[:120]}); using the still card", flush=True)
    return still


def shared_scenes(piece: Piece) -> dict:
    """{scene: the scene before it} for the lines of a long video that show the picture painted for the line before (founder, 13 Dec 2026:
    'Do all': each painted picture of a long stays on screen for two lines, about half the long's picture bill). Only painted pairs
    share: his clips and a line already showing a shared picture never do."""
    if piece.kind != "long" or not is_story(piece) or graphics(piece):
        return {}
    scenes = (piece.script or {}).get("scenes") or []
    clips = clip_scenes(piece)
    paintable = [i not in clips for i in range(len(scenes))]           # (every scene of a long is a 'hero' picture now: content/hero-test.json)
    shared = {}
    for i in range(1, len(scenes)):
        if paintable[i] and paintable[i - 1] and (i - 1) not in shared:
            shared[i] = i - 1
    return shared


def _visual_for(piece: Piece, i: int, scene: dict, deps: Deps, out_dir: Path, size: tuple, line=None) -> Path:
    first = shared_scenes(piece).get(i)
    if first is not None:                                             # the line before's picture, never a new one
        done = Path(out_dir) / f"visual{first:02d}.png"
        return done if done.exists() else _visual_for(piece, first, piece.script["scenes"][first], deps, out_dir, size)
    v = scene.get("visual") or {}
    kind = v.get("type", "art")
    out = out_dir / f"visual{i:02d}.png"
    if graphics(piece) and piece.kind == "short":
        return _newscard(piece, i, scene, deps, out, size, line)
    if i == 0 and piece.channel == "arthvan" and piece.kind == "short":
        photo = _place_photo(piece, deps, out_dir, out, scene)
        if photo:
            return photo
    if is_story(piece):
        if kind == "avatar":
            # founder, 1 Jan 2027: a presenter scene in a story video was painted from its pose name ("explaining_front") and came out
            # as a stranger in a European street (24 Dec and Roopkund longs); it is painted from its own line instead
            v = {**v, "type": "art", "prompt": f"A cinematic illustration of exactly what this line describes: {scene.get('vo', '')}"}
            scene["visual"] = v
        kind = "art"
        if i in clip_scenes(piece):                                    # his clip is this scene's picture: its first frame stands in, nothing is painted
            still = storyframe.clip_still(storyframe.SCENE_CLIPS / str(piece.id) / f"{i:02d}.mp4", out)
            if still:
                return still
    if kind == "avatar" and deps.cartoon and line is not None:
        wav, seconds = line
        return deps.cartoon(wav, seconds + assemble.PAD_S, size, out_dir / f"visual{i:02d}.mp4", v.get("prompt") or "explaining_front")
    if kind == "avatar":
        src = deps.avatar(v.get("prompt") or "explaining_front")
        if i == 0:
            return deps.render_card("hook", {"line": piece.script["hook"], "avatar_path": src}, out, size)
        if i == len(piece.script["scenes"]) - 1:
            return deps.render_card("end", {"question": piece.script["end_question"], "handle": HANDLE, "avatar_path": src}, out, size)
        return deps.render_card("avatar", {"avatar_path": src}, out, size)
    if kind == "card" and v.get("card"):
        return deps.render_card("number", v["card"], out, size)
    if kind == "photo":
        got = deps.commons(v.get("prompt", ""), out_dir / "photos")
        if got:
            piece.topic.setdefault("credits", []).append(got["credit"])
            scene["credit"] = got["credit"]
            shutil.copy(got["path"], out)
            return out
    if is_story(piece):
        prompt = v.get("prompt") or piece.script["hook"]
        refs = deps.cast_refs(prompt, channel=piece.channel) if deps.cast_refs else []
        hero = is_hero(piece, i)
        full, aspect = panel_request(piece, prompt, hero)
        try:
            got = deps.paint(full, out, aspect=aspect, refs=[] if hero else refs)
        except art.ImageError:
            # 27 Nov 2026: the video review's note for one picture ("... a bar showing Endgame clearing 2.5x") made the painter refuse
            # it as prohibited content, and the 28 Nov Learning Short failed on every run. The picture as first written is painted
            # instead, and the note is dropped from the script so the next run does not trip on it again.
            if watch.NOTE not in prompt:
                raise
            prompt = prompt.split(watch.NOTE)[0].rstrip(". ") + "."
            v["prompt"] = prompt
            full, aspect = panel_request(piece, prompt, hero)
            got = deps.paint(full, out, aspect=aspect, refs=[] if hero else refs)
        if piece.kind == "short" and Path(got).exists() and art.blank_share(got) > art.BLANK_MAX:   # framed, with an empty box below: redraw once
            got = deps.paint(art.style_prompt(piece.channel, prompt + SHORT_PANEL_NOTE + " Paint the scene all the way down to the bottom edge."),
                             out, aspect="2:3", refs=refs)
        return got
    aspect = "9:16" if size[1] > size[0] else "16:9"
    return deps.paint(art.style_prompt(piece.channel, v.get("prompt") or piece.script["hook"]), out, aspect=aspect)


def _source_strips(piece: Piece, deps: Deps, out_dir: Path, size: tuple) -> dict:
    """One strip per distinct source actually used; keyed by fact index so each scene shows its own source."""
    if piece.channel != "sglearning" or not piece.facts:
        return {}
    strips, by_name = {}, {}
    for sc in piece.script["scenes"]:
        for i in sc.get("facts_used", []):
            if i in strips or i >= len(piece.facts):
                continue
            f = piece.facts[i]
            name = f.get("source_name", "Source")
            if name not in by_name:
                by_name[name] = deps.render_card("source", {"name": name, "date": f.get("source_date", "")}, out_dir / f"source-{len(by_name)}.png", (size[0], 120))
            strips[i] = by_name[name]
    return strips


def _label_chips(piece: Piece, deps: Deps, out_dir: Path) -> dict:
    if piece.channel != "arthvan":
        return {}
    return {lab: deps.render_card("label", {"label": lab}, out_dir / f"label-{lab}.png", (400, 90)) for lab in lint.MYTH_LABELS}


CLIPS_WAIT_HOURS = 20       # a Short's pictures are painted this long before its first slot at the latest (the evening before, about 19:00 WAT)


def _session_script(piece: Piece, deps: "Deps", root: Path, prior: list) -> dict | None:
    """The script Claude wrote for this video in a session on the founder's plan (founder, 15 Dec 2026: 'Set up option 1, you write the
    scripts'; the API credit had run out and a chat costs nothing extra): inbox/scripts/<piece id>.json holds {"script": ..., "facts": [...], "topic": {...}}.
    It passes the same gates as any draft. One that fails is tried once only (its hash is kept), so the usual writers take over until
    Claude writes a new one."""
    f = Path(root) / "inbox" / "scripts" / f"{piece.id}.json"
    if not f.exists():
        return None
    import hashlib
    raw = f.read_bytes()
    tag = hashlib.sha1(raw).hexdigest()[:12]
    if piece.ids.get("session_script") == tag:
        return None
    piece.ids["session_script"] = tag
    try:
        got = json.loads(raw)
        draft, facts = got["script"], got.get("facts")
    except Exception as e:                                         # noqa: BLE001  a broken file never stops the video
        pieces.save(pieces.transition(piece, piece.status, f"session script unreadable: {type(e).__name__}: {str(e)[:120]}"), root)
        return None
    own = lint.script_text(piece) if piece.script else None          # 15 Dec 2026: a corrected script was turned down as 'too close' to
    prior = [x for x in prior if x != own]                           # its own first version, and a fallback wrote another topic
    if facts:
        piece.facts = facts
    if got.get("topic") and not piece.topic:                         # a video the engine has not started yet: its topic comes with the script
        piece.topic = got["topic"]
    piece.script, piece.writer = draft, "claude-session"
    reasons = deps.lint(piece, prior)
    unmatched = deps.claims_check(piece)
    if unmatched:
        reasons.append("numbers without a source: " + ", ".join(f"{n:g}" for n in unmatched))
    if reasons:
        piece.script = None
        pieces.save(pieces.transition(piece, "rejected", "session script: " + "; ".join(reasons)[:300]), root)
        return None
    pieces.save(pieces.transition(piece, "written", "script written by Claude in a session (founder's plan)"), root)
    return piece.script


def clip_scenes(piece: Piece) -> set:
    """The scenes the founder's own moving clips cover (inbox/scenes/<piece id>/<scene>.mp4). No picture is painted or redrawn for them
    (founder, 1 Dec 2026: 'Expenses are so much even we are not drawing images now': every scene was still painted, then hidden
    under his clip)."""
    folder = storyframe.SCENE_CLIPS / str(piece.id)
    n = len((piece.script or {}).get("scenes") or [])
    return {i for i in range(n) if (folder / f"{i:02d}.mp4").exists() and (folder / f"{i:02d}.mp4").stat().st_size > 50_000}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def clips_wait(piece: Piece) -> datetime | None:
    """Until when a new-style Short waits, voiced but unpainted, for the founder's moving clips; None when it does not wait (founder,
    1 Dec 2026: 'do job perfectly in one time ... retrying again and again wasting money'). Until 1 Dec every Short was painted and
    assembled at once, then taken apart and assembled again when his clips came: Wednesday's Ramayana Short was put together five
    times. Now the script and the voice are made first (the clip prompts need them), and the pictures for the scenes his clips do
    not cover are painted ONCE: when his clips are in, or CLIPS_WAIT_HOURS before the first slot if none came."""
    from .config import playbook
    t = piece.topic or {}
    if piece.kind != "short" or not playbook(piece.id) or not is_story(piece) or graphics(piece) or t.get("news") or t.get("extra"):
        return None
    if clip_scenes(piece):
        return None
    until = intro.earliest_slot_utc(piece) - timedelta(hours=CLIPS_WAIT_HOURS)
    return until if _now() < until else None


TRAILER_PICS = 6             # pictures taken from across the long for a trailer made afterwards (all are cache hits: nothing is painted anew)


def backfill_trailers(root: Path, deps: "Deps", now: datetime | None = None, make=None) -> list:
    """The Story trailer for every uploaded long video that has none and whose Story has not gone out (founder, 2 Dec 2026: 'It was
    already there. Don't know how it got changed'). The trailer is made right after a normal upload; the five longs of 1-5 Dec were
    uploaded by a sweep that was cut off and then adopted, a path that skips that step, so their Stories fell back to the card with
    music. Each such long gets its trailer here from pictures it already has; tried once per video. Returns the ids made."""
    from . import teaser
    now = now or _now()
    done = []
    for p in pieces.list_all(root):
        out = Path(root) / "out" / p.id
        if not (p.kind == "long" and p.ids.get("yt_id") and not p.ids.get("ig_teaser_id") and p.script and not (out / "trailer.mp4").exists()):
            continue
        if p.ids.get("trailer_tried") or slots.publish_at(p.channel, "long", p.publish_day) < now - timedelta(hours=6):
            continue                                                  # tried already, or its Story time has passed
        scenes = p.script.get("scenes") or []
        n = len(scenes)
        work = out / "trailer-pics"
        work.mkdir(parents=True, exist_ok=True)
        panels = []
        for i in sorted({int(n * k / TRAILER_PICS) for k in range(TRAILER_PICS)} if n else set()):
            try:
                panels.append(_visual_for(p, i, scenes[i], deps, work, VIDEO["long"]))
            except Exception as e:                                    # noqa: BLE001  one picture missing never stops the trailer
                print(f"{p.id}: trailer picture {i} skipped: {secrets.scrub(str(e))[:120]}", flush=True)
        p.ids["trailer_tried"] = now.isoformat(timespec="seconds")
        made = None
        try:
            made = (make or teaser.suspense_trailer)(p, panels, out)
        except Exception as e:                                        # noqa: BLE001  the card Story still goes out
            print(f"{p.id}: trailer failed: {secrets.scrub(str(e))[:200]}", flush=True)
        shutil.rmtree(work, ignore_errors=True)
        pieces.save(p, root)
        if made:
            done.append(p.id)
            print(f"{p.id}: Story trailer made", flush=True)
    return done


SCRIPT_OK_HOURS = 30        # a long video's script waits for the founder's yes until this long before its slot (08:30 WAT the day before)


def script_wait(piece: Piece) -> datetime | None:
    """Until when a new-style long video waits, written but not voiced or painted, for the founder's yes on its script; None when it
    does not wait (founder, 1 Dec 2026: 'do job perfectly in one time'; 2 Dec: 'send trojan horse script and thumbnail brief'). A long
    costs about Rs 250 of pictures and 70 voice lines, and until now it was voiced and painted the moment it was written, so a script he
    did not like was paid for twice. His yes is topic['script_ok'] (set by Claude when he says so). If no yes has come SCRIPT_OK_HOURS
    before the slot, the video is made as written, so a day is never missed."""
    from .config import playbook
    if piece.kind != "long" or not playbook(piece.id) or (piece.topic or {}).get("script_ok"):
        return None
    until = intro.earliest_slot_utc(piece) - timedelta(hours=SCRIPT_OK_HOURS)
    return until if _now() < until else None


def picture_jobs(piece: Piece, deps: Deps) -> list:
    """[(prompt, refs, aspect)] for every drawn panel of a story piece plus its thumbnail picture, exactly as the per-scene calls build them."""
    from . import thumbs
    jobs = []
    covered = clip_scenes(piece) | set(shared_scenes(piece))
    for i, sc in enumerate((piece.script or {}).get("scenes", [])):
        if i in covered:                                               # his clip, or the line before's picture: nothing to paint
            continue
        prompt = (sc.get("visual") or {}).get("prompt") or piece.script["hook"]
        hero = is_hero(piece, i)
        refs = [] if hero else (deps.cast_refs(prompt, channel=piece.channel) if deps.cast_refs else [])
        full, aspect = panel_request(piece, prompt, hero)
        jobs.append((full, list(refs), aspect))
    if not founder_thumb(piece):
        jobs.append((thumbs.paint_prompt(piece), [], "9:16" if piece.kind == "short" else "16:9"))
    return jobs


def founder_thumb(piece: Piece, root: Path = ROOT) -> Path | None:
    """His own thumbnail of a long video (inbox/thumb/<id>.jpg), when it is in before the build. Then no thumbnail is painted (founder,
    10 Dec 2026: 'do 2 and 3': the engine painted one anyway, and his replaced it at the upload)."""
    mine = Path(root) / "inbox" / "thumb" / f"{piece.id}.jpg"
    return mine if piece.kind == "long" and mine.exists() and mine.stat().st_size > 1000 else None


def _thumb(piece: Piece, deps: Deps, out_dir: Path) -> Path:
    """The topic-name thumbnail (engine.thumbs); Shorts also get a 9:16 cover for Instagram."""
    from . import thumbs
    mine = founder_thumb(piece, Path(out_dir).parent.parent)
    if mine:
        shutil.copy2(mine, Path(out_dir) / "thumb.jpg")
        return Path(out_dir) / "thumb.jpg"
    if is_story(piece) and graphics(piece) and (out_dir / "visual00.png").exists():     # the first news card stands in for the picture
        return thumbs.make(piece, out_dir, paint=lambda prompt, out, aspect=None, refs=None: out_dir / "visual00.png",
                           render=deps.render_card)["thumb"]
    if is_story(piece):
        return thumbs.make(piece, out_dir, paint=deps.paint, render=deps.render_card, cast_refs=deps.cast_refs or (lambda s, **kw: []))["thumb"]
    title = piece.script["captions"]["youtube"]["title"]
    words = [w for w in title.replace("?", "? ").split() if w][:4]
    number = next((c["big_number"] for c in piece.script.get("cards", []) if c.get("big_number")), "")
    return deps.render_card("thumb", {"words": words[:3], "number": number, "avatar_path": deps.avatar("surprised")}, out_dir / "thumb.jpg", (1280, 720))


def _allow(piece: Piece, what: str, limit: int) -> bool:
    """Counts one more draft or research call for this piece today; False when today's allowance is used up."""
    from .config import today_pacific
    b = piece.ids.setdefault("budget", {})
    day = today_pacific().isoformat()
    if b.get("day") != day:
        b.clear(); b["day"] = day
    if b.get(what, 0) >= limit:
        return False
    b[what] = b.get(what, 0) + 1
    return True


def make(piece: Piece, deps: Deps, root: Path = ROOT, dry_run: bool = False, pack_mode: bool = False) -> Piece:
    """_make, plus the running cost of the piece (engine/costs.py): kept on the piece in ids["cost"] across runs, re-makes and crashes."""
    with costs.track() as spent:
        try:
            result = _make(piece, deps, root, dry_run, pack_mode)
        finally:
            if not dry_run and costs.nonzero(spent):
                piece.ids["cost"] = costs.merge(piece.ids.get("cost"), spent)
    if not dry_run and costs.nonzero(spent):
        result.ids["cost"] = piece.ids["cost"]
        pieces.save(result, root)
    return result


SOON_HOURS = 48


def due_soon(piece, now: datetime | None = None) -> bool:
    """founder, 27 Nov 2026: a Short is made the day before it goes out and a long the same morning. The half-price batch lanes
    (script, voice, pictures) answer in anything from minutes to a day, which such a video does not have: within SOON_HOURS of its
    slot each step is done at once, at full price."""
    if not piece.publish_day:
        return False
    try:
        when = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
    except Exception:
        return False
    return (when - (now or datetime.now(timezone.utc))).total_seconds() < SOON_HOURS * 3600


def adopt_slot_holder(piece: Piece, deps: Deps, root: Path, dry_run: bool = False) -> bool:
    """One day, one video (founder, 6 Nov 2026: "how come 5-6 additional videos can be allocated for the same day"). Before anything is
    spent on a piece that has no video yet, YouTube is asked whether a video is already scheduled for its slot. If so, that video
    is the piece's video: it is recorded (no script, no files: topic.adopted) and nothing is made."""
    if dry_run or deps.slot_holders is None or piece.ids.get("yt_id") or piece.script:
        return False
    try:
        held = [h for h in (deps.slot_holders(piece) or []) if h]
    except Exception:
        return False
    if not held:
        return False
    piece.ids["yt_id"] = held[0]
    piece.ids["slot_adopted"] = held
    piece.topic["adopted"] = True
    pieces.save(pieces.transition(piece, "uploaded", f"its slot already holds YouTube {held[0]}: nothing was made"), root)
    if deps.intro_notify:
        deps.intro_notify(f"🔒 {piece.id}: its slot already holds a scheduled video (YouTube {held[0]}), so no second video was made. "
                          "One day, one video.")
    return True


def _make(piece: Piece, deps: Deps, root: Path = ROOT, dry_run: bool = False, pack_mode: bool = False) -> Piece:
    """Runs the pipeline for one piece and records every transition. Returns the piece in its final state for this run."""
    if piece.status in buffer.DONE:
        return piece
    if piece.status == "intro-wait":                                   # the founder's intro clip may have come (engine/intro.py)
        return intro.collect(piece, deps, root, notify=deps.intro_notify)[1]
    if adopt_slot_holder(piece, deps, root, dry_run):                  # the day already has its video: nothing is researched, voiced or painted
        return piece
    used, prior = _used(root)
    if piece.status == "failed-research" and "stopped" in (piece.reasons[-1] if piece.reasons else ""):
        # 28 Nov 2026: the Gemini credit ran out mid-research; the piece kept its planned topic, the next run counted that topic as
        # used by this very piece, and both of 29 Nov's Shorts fell from their trending topics (gold rates, Annabelle) to bank ones
        used -= {piece.topic.get("id"), piece.topic.get("link")}
    used |= set(piece.ids.get("dead_topics", []))                    # topics whose research found nothing on an earlier run: never tried again for this piece
    size = VIDEO[piece.kind]
    out_dir = Path(root) / "out" / piece.id
    out_dir.mkdir(parents=True, exist_ok=True)
    # 1-4: topic → research → write → gates, up to three topics (skipped when an accepted script already exists: resume)
    script = piece.script if (piece.script and piece.status in RESUMABLE) else None
    if script is None:
        script = _session_script(piece, deps, root, prior)
    sheet, revise = None, None
    resume_write = piece.status == PARKED_WRITE and bool(piece.topic.get("sheet"))
    if resume_write:                                                   # the draft is cooking in Claude's batch lane: same topic, same sheet
        script, sheet, revise = None, piece.topic["sheet"], piece.topic.get("revise")
        piece.facts = sheet.get("facts", piece.facts)
    carried = piece.topic.pop("rewrite", None) if script is None else None
    deepen = piece.topic.pop("deepen", None) if script is None else None
    if carried and (piece.topic.get("title") or piece.topic.get("long_scenes")):
        sheet = {"facts": piece.facts, "summary": ""}             # a video that came out too long: same topic, shorter script
        if deepen:                                                 # 29 Nov 2026 audit: the same topic is researched again, deeper, and the new facts join the old
            try:
                more = deps.research({**{k: v for k, v in piece.topic.items() if k not in ("sheet", "revise")}, "kind": piece.kind}, piece.channel)
                seen = {research._fact_key(f) for f in piece.facts}
                piece.facts = piece.facts + [f for f in more.get("facts", []) if research._fact_key(f) not in seen]
                sheet["facts"] = piece.facts
            except Exception as e:                                 # noqa: BLE001  the old sheet still stands
                print(f"deeper research skipped for {piece.id}: {secrets.scrub(str(e))[:160]}", flush=True)
        if piece.topic.get("long_scenes"):
            sheet.update(summary=FROM_LONG_NOTE, long_scenes=piece.topic["long_scenes"], hook=piece.topic.get("hook"))
        revise = carried
    for attempt in range(TOPIC_TRIES if script is None else 0):
        if resume_write and attempt == 0:
            pass                                                       # just collect (or re-ask for) the draft
        elif revise is None:                                           # a fresh topic (a length-only miss keeps the topic and asks for a trim)
            topic = _pick_topic(piece, deps, root, used)
            if not topic:
                pieces.save(pieces.transition(piece, "failed-topic", "no usable topic (for a mythology Short: its long is not made yet)"), root)
                return piece
            piece.topic = {**_jsonable(topic), "target_minutes": LONG_TARGET_MINUTES.get(piece.channel) if piece.kind == "long" else None}
            used.update(k for k in (topic.get("link"), topic.get("id")) if k)      # both: the long pickers look for the id, the news pickers for the link
            if topic.get("long_scenes"):
                piece.facts = topic["long_facts"]
                sheet = {"facts": piece.facts, "summary": FROM_LONG_NOTE, "long_scenes": topic["long_scenes"], "hook": topic["hook"]}
            elif topic.get("remake_of"):                               # a past winner: its own sourced facts, no new research
                piece.facts = topic["remake_facts"]
                piece.topic.pop("remake_facts", None)
                sheet = {"facts": piece.facts, "summary": topic["remake_note"]}
            else:
                if not _allow(piece, "research", DAILY_RESEARCH):
                    pieces.save(pieces.transition(piece, "rejected", f"research budget used for today ({DAILY_RESEARCH} calls); the next quota day retries"), root)
                    return piece
                try:
                    sheet = deps.research({**topic, "kind": piece.kind}, piece.channel)
                except research.ResearchError as e:
                    pieces.save(pieces.transition(piece, "failed-research", f"try {attempt + 1}: {secrets.scrub(str(e))[:200]}"), root)
                    continue
                except gemini.GeminiError as e:
                    # 3 Nov 2026 (cost): a failed Gemini call (prepaid credit gone, outage after its own retries) is not about this topic:
                    # trying three more topics only paid for three more failed calls. The piece waits for the next run.
                    pieces.save(pieces.transition(piece, "failed-research", f"try {attempt + 1}, stopped: {secrets.scrub(str(e))[:200]}"), root)
                    return piece
                piece.facts = sheet.get("facts", [])
                if topic.get("extra") and topic.get("summary") and topic.get("link"):
                    # 31 Oct 2026: a chosen story's own brief (the Top 10's ten checked figures, a news item's reported numbers) is a
                    # reported source too; research verified only item 1, so the number check turned the Top 10 down three times
                    piece.facts = piece.facts + [{"text": str(topic["summary"]), "url": topic["link"], "label": "reported",
                                                  "date": str(topic.get("published", ""))[:10], "source": topic.get("source", "brief")}]
                if not piece.facts:
                    # 10 Nov 2026: the 16 Nov long tried the same three unresearchable "proven Short" news topics on every run for two days
                    # (the list of used topics is rebuilt each run), so the bank topic behind them was never reached
                    dead = piece.ids.setdefault("dead_topics", [])
                    dead += [k for k in (topic.get("link"), topic.get("id")) if k and k not in dead]
                    pieces.save(pieces.transition(piece, "failed-research", f"try {attempt + 1}: no sourced facts survived the checks"), root)
                    continue
            pieces.save(pieces.transition(piece, "researched"), root)
        else:
            piece.topic["revise"] = revise
        collecting = resume_write and attempt == 0 and bool(piece.ids.get("write_batch"))    # only ordering a draft counts, not checking on one
        if not collecting and not _allow(piece, "drafts", DAILY_DRAFTS):
            pieces.save(pieces.transition(piece, "rejected", f"draft budget used for today ({DAILY_DRAFTS} drafts); the next quota day retries"), root)
            return piece
        try:
            written = deps.write(piece, sheet, deps.library, deps.hashtags)
        except writer.WriterError as e:
            pieces.save(pieces.transition(piece, "failed-write", secrets.scrub(str(e))[:300]), root)
            return piece
        if written.get("state") == "writing":
            piece.topic["sheet"] = _jsonable(sheet)
            pieces.save(pieces.transition(piece, PARKED_WRITE, "draft cooking in Claude's batch lane; the next run collects it"), root)
            return piece
        piece.topic.pop("sheet", None)
        piece.ids["drafts"] = piece.ids.get("drafts", 0) + 1         # writer.model_for: only the first draft of a news Reel may be Sonnet
        if written.get("note", "").startswith("claude failed"):
            piece.reasons.append(written["note"][:300])
        piece.script, piece.writer = written["script"], written["writer"]
        piece.topic.pop("revise", None)
        reasons = deps.lint(piece, prior)
        unmatched = deps.claims_check(piece)
        if unmatched:
            reasons.append("numbers without a source: " + ", ".join(f"{n:g}" for n in unmatched))
        if not reasons:
            script = piece.script
            break
        pieces.transition(piece, "rejected", f"try {attempt + 1}: " + "; ".join(reasons))
        pieces.save(piece, root)
        fixable = ("length", "label", "card", "hashtags", "disclaimer", "title", "threads", "instagram",
                   "numbers without a source", "hook", "opener", "opening", "send", "jargon", "figures", "facts", "thumbnail",   # same topic: drop those numbers, rewrite the opening or the ending
                   "politics", "communal", "myth_forbidden",   # 28 Nov 2026: the same long was next dropped for naming a politician; a banned word is reworded, never a reason to lose the topic
                   "advice")    # 28 Nov 2026: the founder's gold-fall long said "becho" while explaining who sold; the topic was dropped for a bank one. The word is reworded, the topic kept
        revise = "; ".join(reasons) if all(r.startswith(fixable) for r in reasons) else None      # formatting misses: same topic, trimmed draft
    if script is None:
        return piece
    pieces.save(pieces.transition(piece, "written"), root)
    if pack_mode:                                                  # Gemini presenter clips: stop here, send the pack, wait for the founder's clips
        from . import promptpack
        parts = (deps.pack or promptpack.write)(piece)
        piece.topic["pack"] = parts
        text = promptpack.render(piece, parts)
        (deps.pack_send or promptpack.send)(piece, text)
        if piece.status != "awaiting-clips":
            pieces.save(pieces.transition(piece, "awaiting-clips"), root)
        return piece
    until = None if dry_run else script_wait(piece)
    if until:                                                          # written, not voiced or painted: the founder reads the script first
        why = f"script written; waiting for the founder's yes until {until:%d %b %H:%M} UTC, then it is voiced and painted as written"
        if not (piece.reasons and piece.reasons[-1] == why):
            pieces.save(pieces.transition(piece, "written", why), root)
            words = sum(len(str(sc.get("vo", "")).split()) for sc in script.get("scenes", []))
            (deps.intro_notify or (lambda text: None))(
                f"📝 {piece.id}: the script is written ({len(script.get('scenes', []))} scenes, {words} words): {str(script.get('title', ''))[:80]}. "
                f"Nothing is voiced or painted until you say yes; without a yes it is made as written on {until:%d %b %H:%M} UTC.")
        return piece
    # 5: voice
    lines = []
    # founder, 10 Dec 2026 ('Drop voice C'): a piece keeps the voice it was first voiced in, so a pool change never re-voices it
    voice_id = piece.topic.get("voice") or (voice.pick(piece.id) if voice.pick else deps.voice_id)
    piece.topic["voice"] = voice_id
    try:
        if deps.voice_batch:
            try:
                if deps.voice_batch(piece, [sc["vo"] for sc in script["scenes"]], voice_id) == "voicing":
                    pieces.save(pieces.transition(piece, "voicing", "voice job still running; the next run collects it"), root)
                    return piece
            except Exception as e:                       # the batch path is an optimisation: fall back to the synchronous lines
                print(f"voice batch unavailable ({secrets.scrub(str(e))[:120]}); voicing line by line", flush=True)
        if deps.voice_lines:
            lines = deps.voice_lines([sc["vo"] for sc in script["scenes"]], voice_id, out_dir / "vo")
        elif deps.voice_check:
            lines = voice.verified_lines([sc["vo"] for sc in script["scenes"]], voice_id, out_dir / "vo", say_fn=deps.say, transcribe_fn=deps.voice_check)
        else:
            for i, scene in enumerate(script["scenes"]):
                wav = out_dir / "vo" / f"vo{i:02d}.wav"
                lines.append((wav, deps.say(scene["vo"], voice_id, wav)))
    except voice.VoiceError as e:                            # the daily cap, a quota refusal or a dead key: keep the script, retry next run
        pieces.save(pieces.transition(piece, "failed-voice", str(e)), root)
        return piece
    pieces.save(pieces.transition(piece, "voiced"), root)
    until = None if dry_run else clips_wait(piece)
    if until:                                                          # voiced, not painted: his clips decide which scenes need a picture at all
        why = f"waiting for the founder's moving clips until {until:%d %b %H:%M} UTC; then the scenes without a clip are painted once"
        if not (piece.reasons and piece.reasons[-1] == why):
            pieces.save(pieces.transition(piece, "voiced", why), root)
        return piece
    # 6-7: pictures and cards (every panel and the thumbnail go out as one half-price batch job first; the per-scene calls then hit the cache)
    try:
        if deps.art_batch and is_story(piece) and not graphics(piece):
            try:
                if deps.art_batch(piece, picture_jobs(piece, deps)) == "painting":
                    pieces.save(pieces.transition(piece, "painting", "picture job still running; the next run collects it"), root)
                    return piece
            except art.ImageBudget:
                raise
            except Exception as e:                       # the batch path is an optimisation: paint one by one instead
                print(f"picture batch unavailable ({secrets.scrub(str(e))[:120]}); painting one by one", flush=True)
        visuals = [_visual_for(piece, i, sc, deps, out_dir, size, line=lines[i]) for i, sc in enumerate(script["scenes"])]
        if deps.pictures is not None and is_story(piece) and not graphics(piece):
            try:                                                   # founder, 11 Dec 2026: 'yes A B C', 'yes D and E'
                deps.pictures(piece, visuals, deps, out_dir, lines)
            except Exception as e:                                 # a bonus step: it never stops a video
                print(f"pictures step skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
        strips = _source_strips(piece, deps, out_dir, size)
        chips = _label_chips(piece, deps, out_dir)
        credits = {i: deps.render_card("source", {"name": sc["credit"], "date": "photo"}, out_dir / f"credit-{i}.png", (size[0], 120))
                   for i, sc in enumerate(script["scenes"]) if sc.get("credit")}
        thumb = _thumb(piece, deps, out_dir)
    except art.ImageError as e:
        pieces.save(pieces.transition(piece, "failed-art", str(e)), root)
        return piece
    pieces.save(pieces.transition(piece, "drawn"), root)
    # 8: assemble
    from . import music
    bed = music.bed("calm" if piece.channel == "sglearning" else "epic", sum(d for _w, d in lines) + 5)
    if is_story(piece) and deps.story_build:
        video = deps.story_build(piece, lines, visuals, size, out_dir)
    else:
        video = deps.build(piece, lines, visuals, size, out_dir, music=bed, source_strips=strips, label_chips=chips, credits=credits)
    if piece.kind == "short":
        if assemble.story_copy(video, out_dir / "story.mp4") is None:          # founder, 22 Oct 2026: never trim; a Reel over 60 s simply has no Story
            piece.ids["ig_story_id"] = "skipped: Reel over 60 s"
        if INSTAGRAM_CAROUSEL and script.get("carousel"):                 # off: only videos on Instagram (31 Oct 2026)
            for j, card in enumerate(script.get("cards", []), start=1):
                deps.render_card("slide", card, out_dir / f"slide{j:02d}.jpg", (1080, 1350))
    pieces.save(pieces.transition(piece, "assembled"), root)
    # 9: QA
    from . import captions as _captions
    cues = []
    # 15 Nov 2026: a new-style Short is spoken 1.2x faster inside the story frame, so each line is shorter than its recording; the
    # check looked for the last word 0.7 s after it had ended and turned the 21 Nov SG-MYTH Short down three times
    rate = opening.speed(piece) if (is_story(piece) and deps.story_build) else 1.0
    spoken = [(wav, d / rate) for wav, d in lines]
    for (wav, d), start, sc in zip(spoken, piece.timings, script["scenes"]):
        cues += _captions.offset(_captions.split(sc["vo"], d), start)
    target = (piece.topic.get("target_minutes") or 0) * 60 / rate or None      # a long spoken faster is that much shorter (18 Nov 2026)
    speech_end = (piece.timings[-1] + spoken[-1][1]) if piece.timings and spoken else None       # where the last narrated word should end
    problems = deps.qa(video, piece.kind, sum(d for _w, d in spoken), cues, target_seconds=target, story=is_story(piece),
                       check_freeze=not is_story(piece), speech_end=speech_end)                 # a story panel's slow push-in is calm by design, not a frozen frame
    if problems:
        too_long = next((m for m in map(QA_TOO_LONG.match, problems) if m and float(m.group(1)) > float(m.group(2))), None)
        if too_long:                                                   # the same script and cached voice would fail again forever:
            dur, hi = float(too_long.group(1)), float(too_long.group(2))     # rewrite shorter, scaled to how fast this voice spoke
            words = sum(len(sc["vo"].split()) for sc in script["scenes"])
            lo_words = (story_words(piece.channel, piece.topic) if is_story(piece) else lint.SHORT_WORDS)[0]
            cap = max(lo_words, int(words * (hi * 0.9) / dur))
            piece.topic["rewrite"] = (f"length: the voiced video ran {dur:.0f}s, the limit is {hi:.0f}s; "
                                      f"rewrite the same story in at most {cap} words of voice in total")
            piece.script = None
        pieces.save(pieces.transition(piece, "qa_failed", "; ".join(problems)), root)
        return piece
    if dry_run:
        pieces.save(piece, root)
        return piece
    review = None
    if deps.watch is not None:                                           # 24 Nov 2026: the pictures are looked at, not only the file
        try:
            review = r = deps.watch(piece, video, out_dir)
            if r and r.get("redrawn"):                                   # the review acts: back to the drawing step, once, with the fixes in the prompts
                pieces.save(pieces.transition(piece, "voiced", f"review: redrawing {len(r['redrawn'])} picture(s) before upload"), root)
                return piece
        except Exception as e:                                           # a bonus check: it never stops a video
            print(f"watch skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
    if deps.look is not None:                                            # 5 Dec 2026: the look is measured, not only the content
        try:
            deps.look(piece, video)
        except Exception as e:                                           # a bonus check: it never stops a video
            print(f"look skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
    if deps.opening_xray and not dry_run and not intro.has_clip(root, piece):     # his intro plays first: the final file's sound/picture x-ray judges it
        # founder, 1 Jan 2027 (after the look step has lifted a dark file): the opening of every Short and long is x-rayed before
        # posting (brightness, movement, the review's opening score); a failing one is reworked once by the engine and x-rayed again, then posts ('rework and post'); he is told what remains
        try:
            x = deps.opening_xray(piece, video, review)
        except Exception as e:                                           # a broken check never stops a video
            print(f"opening x-ray skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
            x = {"action": "pass"}
        if x["action"] == "rework":
            pieces.save(pieces.transition(piece, "voiced", f"opening x-ray: {'; '.join(x['faults'])[:300]}; repainting scene(s) "
                                                           f"{', '.join(str(i + 1) for i in x['scenes'])} and building again"), root)
            (deps.intro_notify or (lambda text: None))(f"🔁 {piece.id}: opening x-ray failed ({'; '.join(x['faults'])[:200]}). "
                                                        "Reworking the opening and checking again before it posts.")
            return piece
        if x.get("note"):
            (deps.intro_notify or (lambda text: None))(f"ℹ️ {piece.id}: {x['note'][:300]}. It posts as made.")
    # 10: the founder's intro first (engine/intro.py: his clip composed in, or ask and wait, or plain at the deadline), then the upload
    # 2 Jan 2027: with INTRO_WAIT off, enabled() was False for every piece, so a clip he had sent was never joined (0 of 27 Reels carried
    # his opening); his clip now goes in whenever it is there
    if deps.intro_notify is not None and (intro.enabled(piece) or intro.has_clip(root, piece)):
        action = intro.before_upload(piece, root, out_dir, deps.intro_notify)
        if action == "wait":
            if piece.kind == "long":                                     # too big for git: re-made from the caches when the clip comes
                video.unlink(missing_ok=True)
            pieces.save(pieces.transition(piece, "intro-wait", f"waiting for the founder's intro clip until {intro.deadline_utc(piece):%d %b %H:%M} UTC"), root)
            return piece
    return finish_upload(piece, deps, root, video, thumb, out_dir)


SAMPLE_MAX_BYTES = 48_000_000        # Telegram takes a file of up to 50 MB from a bot: every Short fits, a long does not


def audit_and_share(piece: Piece, video: Path, root: Path) -> dict | None:
    """The audit, then the finished file itself to the founder (28 Nov 2026: "do audit before sharing sample and posting"): he sees
    the score and the very video that is about to be scheduled, before its slot, and can have it stopped."""
    from . import audit
    r = audit.run(video, piece, Path(root) / "logs" / "audit" / piece.id, notify=telegram.send)
    try:
        if Path(video).stat().st_size <= SAMPLE_MAX_BYTES:
            when = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
            score = f"audit {r.get('score')}/10, {r.get('verdict')}" if r else "the audit could not run"
            telegram.send_file(Path(video), f"SAMPLE {piece.id}: {score}. This exact video is scheduled for {intro._wat(when)}. "
                                            "Tell Claude before then if it should be stopped or changed.")
    except Exception as e:                                         # a sample that cannot be sent never stops the video
        print(f"sample not sent for {piece.id}: {secrets.scrub(str(e))[:160]}", flush=True)
    return r


AUDIT_HOLD_BELOW = 7      # founder, 8 Dec 2026: "yes hold weak, even you suppose to imporve the video"


def audit_weak(r: dict) -> bool:
    """True when the audit says this video should not go out as it is: a 'remake', or a score under AUDIT_HOLD_BELOW."""
    score = (r or {}).get("score")
    return (r or {}).get("verdict") == "remake" or (isinstance(score, (int, float)) and score < AUDIT_HOLD_BELOW)


def after_weak_audit(piece: Piece, r: dict, deps: Deps, root: Path) -> Piece:
    """A weak video is improved, not uploaded (founder, 8 Dec 2026, after the 12 Jyotirlinga Short went out at 6/10 'fix first' with
    its answer 46 seconds in). A Short written by the engine is rewritten ONCE with the audit's faults in front of the writer, then
    voiced, drawn and audited again. A video that is his own in some way (his approved script, his clips cut to its lines), a long, or
    a video still weak after its one rewrite, is HELD: nothing is uploaded, he is told the faults, and it waits for him. He releases
    it by saying so (ids["audit_ok"])."""
    tell = getattr(deps, "intro_notify", None) or (lambda text: None)
    faults = "; ".join(f"{f.get('kind', '')}: {f.get('what', '')} -> {f.get('fix', '')}" for f in (r.get("faults") or [])[:8])
    mark = f"audit {r.get('score', '?')}/10, {r.get('verdict', '?')}"
    own = bool(piece.ids.get("scene_clips") or (piece.topic or {}).get("script_ok"))
    if piece.kind == "short" and not own and not piece.ids.get("audit_redo"):
        piece.ids["audit_redo"] = 1
        piece.ids.pop("audit", None)
        piece.topic["rewrite"] = (f"{mark}. Tell the same story again and fix these faults a viewer found in the finished video: {faults[:1600]}. "
                                  "Answer the title's question early, not at the end.")
        piece.script = None
        pieces.save(pieces.transition(piece, "qa_failed", f"{mark}: rewritten once with the faults before any upload"), root)
        tell(f"🔧 {piece.id}: {mark}. Not uploaded. It is being rewritten once with the faults and audited again.")
        return piece
    why = "it is your approved script or uses your clips" if own else ("it is a long" if piece.kind == "long" else "it is still weak after its one rewrite")
    pieces.save(pieces.transition(piece, "held", f"{mark}: held, not uploaded ({why}). Faults: {faults[:900]}"), root)
    tell(f"✋ {piece.id}: {mark}. HELD, not uploaded, because {why}. Tell Claude: fix it, or release it as it is.\n{faults[:1500]}")
    return piece


def finish_upload(piece: Piece, deps: Deps, root: Path, video: Path, thumb: Path, out_dir: Path) -> Piece:
    """The scheduled upload and the long's caption tracks; shared by the plain path and the intro path."""
    if getattr(deps, "av_xray", None) is not None and Path(video).exists():
        # founder, 1 Jan 2027: the sound and the picture of the FINAL file (his intro joined) are x-rayed and put right before upload
        try:
            x = deps.av_xray(piece, video)
        except Exception as e:                                         # a broken check never stops a video
            print(f"av x-ray skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
            x = None
        say = deps.intro_notify or (lambda text: None)
        if x and x["action"] == "hold":
            why = f"sound/picture x-ray: {'; '.join(x['faults'])[:400]}"
            pieces.save(pieces.transition(piece, "held", why), root)
            say(f"✋ {piece.id}: HELD before upload, {why}" + (f" (already fixed: {'; '.join(x['fixed'])})" if x["fixed"] else "")
                + ". There is time before its slot: tell Claude to fix it, or to release it as it is.")
            return piece
        if x and x["faults"]:
            say(f"ℹ️ {piece.id}: sound/picture x-ray before upload: {'; '.join(x['faults'])[:400]}"
                + (f" (fixed: {'; '.join(x['fixed'])})" if x["fixed"] else "") + ". It goes up: its slot is too close to hold.")
    if getattr(deps, "audit", None) is not None and not piece.ids.get("audit"):          # founder, 27 Nov 2026: "Before uploading we need to do audit"
        r = None
        try:
            r = deps.audit(piece, video)                               # the finished file is watched with its sound, against the script
            if r:
                piece.ids["audit"] = {"score": r.get("score"), "verdict": r.get("verdict"), "faults": len(r.get("faults") or [])}
        except Exception as e:                                         # an audit that cannot run never stops a video
            print(f"audit skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
        if r and audit_weak(r) and not piece.ids.get("audit_ok"):
            return after_weak_audit(piece, r, deps, root)
    piece.ids["yt_id"] = deps.upload(piece, video, thumb)
    piece.topic["look"] = art.look(piece.channel)                     # which picture style this piece was drawn in (weekly report)
    pieces.save(pieces.transition(piece, "uploaded"), root)
    if piece.kind == "long" and deps.subtitles:
        try:
            deps.subtitles(piece, out_dir, video)                    # caption tracks are a bonus: never fail an uploaded piece over them
        except Exception as e:
            print(f"subtitles skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
        pieces.save(piece, root)
    if piece.kind == "long":
        try:                                                         # the Instagram Story of this long: its own first seconds (16 Nov 2026)
            from . import teaser
            if Path(video).exists() and Path(video).stat().st_size > 1_000_000:      # a real render, not a test stub
                # founder, 16 Nov 2026: suspense questions written for the Story, 20 s at most; the long's opening seconds when that fails
                made = None
                try:
                    made = teaser.suspense_trailer(piece, sorted(Path(out_dir).glob("visual*.png")), out_dir)
                except Exception as e:
                    print(f"suspense trailer failed for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
                if made is None:
                    teaser.trailer(piece, video, out_dir, seconds=20)
        except Exception as e:                                       # a bonus: the picture Story still goes out
            print(f"trailer skipped for {piece.id}: {secrets.scrub(str(e))[:200]}", flush=True)
    return piece


def real_deps(root: Path = ROOT, env=None) -> Deps:
    """The production wiring."""
    banned, hashtags = lint.load_lists()
    library = claims.load_library()
    default_voice, _fallback = voice.voice_ids()

    def topic_fn(piece, used):
        from . import themes, weekly
        avoid = themes.blocked(root, piece)                            # no theme twice within days: Learning 11 Nov 2026, SG-MYTH 18 Nov 2026
        planned = weekly.topic_for(root, piece, used)                  # 7 Nov 2026: the weekly YouTube research plan comes first
        if planned and themes.allowed(planned, avoid, piece.channel):
            return planned
        if piece.id == slots.piece_id(piece.publish_day, piece.channel, piece.kind):
            return None            # founder, 28 Nov 2026: "do only and only trending topics": a daily slot never takes an old bank topic
        if piece.channel == "sglearning":
            if piece.kind == "long":                                   # 4 Nov 2026: a proven Short's question first, then the bank
                # 10 Nov 2026: once one proven-Short news topic has failed research for this piece, go to the evergreen bank; the
                # 16 Nov long spent two days on old news stories that no longer yield sourced facts for a 12-minute video
                burnt = any(str(k).startswith("proven-") for k in piece.ids.get("dead_topics", []))
                return topics.next_long_finance(root / "content", used, () if burnt else topics.proven_shorts(root, "sglearning"), avoid)
            from datetime import datetime, timezone
            if topics.history_day(piece.publish_day):                   # 6 Nov 2026: wars, crashes, scams and price history, every other day
                bank = topics.next_money_history(root / "content", used, avoid=avoid)
                if bank:
                    return bank
            return topics.pick_finance(topics.fetch_all(), used, datetime.now(timezone.utc), avoid=avoid, never=themes.never(piece))
        if piece.kind == "long":
            return topics.next_myth_long(root / "content", used, topics.proven_shorts(root, "arthvan"), avoid)
        return topics.next_myth(root / "content", used, avoid=avoid)

    def upload_fn(piece, video, thumb):
        import os
        token = youtube.access_token(piece.channel, env)
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz
        when = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
        if piece.topic.get("slot_ist"):                                   # an extra Reel (engine/extra.py): its own time
            when = slots.utc_for(piece.publish_day, piece.topic["slot_ist"])
        when = max(when, _dt.now(_tz.utc) + _td(minutes=10))              # a slot already passed (the intro clip came late): 10 minutes from now
        meta = youtube.metadata(piece, when, env or os.environ)
        vid = youtube.upload(token, video, meta)
        youtube.set_thumbnail(token, vid, thumb)
        from . import config as _cfg
        if (env or os.environ).get("UNLISTED_DAY1") == "1" or piece.kind in _cfg.UNLISTED_KINDS:
            piece.ids["unlisted"] = True
        return vid

    def slot_holders_fn(piece):
        import os
        when = slots.publish_at(piece.channel, piece.kind, piece.publish_day)
        if piece.topic.get("slot_ist"):
            when = slots.utc_for(piece.publish_day, piece.topic["slot_ist"])
        return youtube.scheduled_at(youtube.access_token(piece.channel, env or os.environ), when)

    def subtitles_fn(piece, out_dir, video):
        import os
        from . import subtitles
        paths = subtitles.write_all(piece, out_dir, duration=qa.probe(video).get("duration"))
        subtitles.upload_all(youtube.access_token(piece.channel, env or os.environ), piece, paths)

    from . import writebatch, repeats
    return Deps(topic=topic_fn, research=lambda topic, ch: research.verify_urls(research.deep_sheet(topic, ch)),
                write=lambda piece, sheet, lib, tags: writer.write(piece, sheet, lib, tags, batch_fn=None if due_soon(piece) else writebatch.write_piece), say=lambda *a, **k: voice.say(*a, plain=True, **k), paint=art.paint, avatar=art.avatar,
                render_card=cards.render, build=assemble.build, qa=qa.report, upload=upload_fn,
                lint=lambda piece, prior: (lint.check_script(piece, banned, prior) + lint.check_captions(piece, hashtags)
                                           + lint.check_opener(piece, recent_openers(root, piece)) + lint.check_send(piece)
                                           + repeats.check(piece, root)),        # founder, 27 Dec 2026: no repeated subjects
                claims_check=lambda piece: claims.match(lint.all_text(piece), piece.facts, library,
                                                        context=(piece.topic.get("title"), piece.topic.get("title_hi"))),
                commons=art.commons_photo, library=library, hashtags=hashtags, voice_id=default_voice,
                cartoon=cartoon.talking_head_clip, story_build=storyframe.build, cast_refs=cast.refs_for, subtitles=subtitles_fn,
                voice_batch=lambda piece, texts, vid: "now" if due_soon(piece) else voicebatch.voice_piece(piece, texts, vid),
                art_batch=lambda piece, jobs: "now" if due_soon(piece) else artbatch.paint_piece(piece, jobs), voice_check=voice.transcribe,
                animate_card=newscard.animate, intro_notify=telegram.send, slot_holders=slot_holders_fn,
                look=lambda piece, video: __import__("engine.look", fromlist=["check"]).check(piece, video, root, notify=telegram.send),
                pictures=lambda piece, visuals, deps, out_dir, lines: __import__("engine.picturefix", fromlist=["improve"]).improve(piece, visuals, deps, out_dir, lines),
                watch=lambda piece, video, out_dir: __import__("engine.watch", fromlist=["look"]).look(piece, video, out_dir, notify=telegram.send),
                opening_xray=lambda piece, video, review: __import__("engine.openingxray", fromlist=["check"]).check(piece, video, review),
                av_xray=lambda piece, video: __import__("engine.avxray", fromlist=["check"]).check(piece, video),
                audit=lambda piece, video: audit_and_share(piece, video, root))
    # voice.batched (several scenes per TTS request) stays unwired: on 22 Oct 2026 the model's paragraph pauses were not distinct enough
    # to cut on, and the transcript check sent every group back to line-by-line. Wire it in once the cut is reliable.
