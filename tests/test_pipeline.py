import json
import json
from datetime import date
from pathlib import Path

import pytest

from engine import pieces, pipeline, voice
from tests.test_writer import good_script

FACTS = [{"text": "Brent crossed $100", "number": 100.0, "unit": "USD", "source_url": "https://e/a", "source_name": "ET", "source_date": "2026-10-19", "quote": "q", "label": "reported"},
         {"text": "India imports 88% of crude", "number": 88.0, "unit": "pct", "source_url": "https://e/b", "source_name": "PPAC", "source_date": "2026-10-19", "quote": "q", "label": "official"}]
TOPIC = {"title": "Crude oil crosses $100", "link": "https://e/a", "summary": "s", "published": None, "source": "ET"}


def deps(tmp_path, **over):
    calls = {"research": 0, "write": 0, "say": 0, "paint": 0, "build": 0, "qa": 0, "upload": 0, "topics": 0}

    def topic_fn(piece, used):
        calls["topics"] += 1
        return dict(TOPIC, link=f"https://e/{calls['topics']}")

    def research_fn(topic, channel):
        calls["research"] += 1; return {"facts": FACTS, "summary": "s"}

    def write_fn(piece, sheet, library, hashtags):
        calls["write"] += 1; return {"script": good_script(), "writer": "claude", "note": ""}

    def say_fn(text, voice_id, out_wav):
        calls["say"] += 1
        import wave
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x00" * 24000)
        return 1.0

    def paint_fn(prompt, out, **kw):
        calls["paint"] += 1; Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"png"); return Path(out)

    def card_fn(kind, data, out, size):
        Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"png"); return Path(out)

    def build_fn(piece, lines, visuals, size, out_dir, **kw):
        calls["build"] += 1; piece.timings = [float(i) for i in range(len(lines))]
        out = Path(out_dir) / ("reel.mp4" if piece.kind == "short" else "long.mp4"); out.write_bytes(b"mp4"); return out

    def qa_fn(path, kind, voiced_seconds, caption_cues, **kw):
        calls["qa"] += 1; return []

    def upload_fn(piece, video, thumb):
        calls["upload"] += 1; return "yt123"

    d = pipeline.Deps(topic=topic_fn, research=research_fn, write=write_fn, say=say_fn, paint=paint_fn, avatar=lambda pose: Path(tmp_path / f"{pose}.png"),
                      render_card=card_fn, build=build_fn, qa=qa_fn, upload=upload_fn, lint=lambda piece, prior: [],
                      claims_check=lambda piece: [], commons=lambda q, out: None)
    for k, v in over.items():
        setattr(d, k, v)
    return d, calls


def _piece(kind="short", channel="sglearning", day=date(2026, 10, 20)):
    return pieces.Piece(id=f"{day.isoformat()}-{channel}-{kind}", channel=channel, kind=kind, publish_day=day)


def test_make_runs_all_steps_and_uploads(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece("long"), d, tmp_path)
    assert p.status == "uploaded" and p.ids["yt_id"] == "yt123" and p.writer == "claude"
    assert calls == {"research": 1, "write": 1, "say": 3, "paint": 1, "build": 1, "qa": 1, "upload": 1, "topics": 1}
    assert (tmp_path / "out" / p.id / "long.mp4").exists()
    assert pieces.load(p.id, tmp_path).status == "uploaded"


def test_make_rejected_script_tries_next_topic_up_to_three(tmp_path):
    d, calls = deps(tmp_path, lint=lambda piece, prior: ["originality: too close to an earlier script"])
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "rejected" and calls["topics"] == 3 and calls["say"] == 0
    assert any("originality" in r for r in p.reasons)


def test_make_number_without_source_rejects(tmp_path):
    d, calls = deps(tmp_path, claims_check=lambda piece: [12.0])
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "rejected" and any("12" in r for r in p.reasons)


def test_make_voice_budget_marks_failed_voice_and_returns(tmp_path):
    def say_fn(text, voice_id, out_wav):
        raise voice.VoiceBudget("cap")
    d, calls = deps(tmp_path, say=say_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "failed-voice" and calls["build"] == 0 and pieces.load(p.id, tmp_path).status == "failed-voice"


def test_make_qa_failure_is_not_uploaded(tmp_path):
    d, calls = deps(tmp_path, qa=lambda *a, **k: ["loudness: -22 LUFS"])
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "qa_failed" and calls["upload"] == 0


def test_dry_run_never_calls_upload(tmp_path):
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece(), d, tmp_path, dry_run=True)
    assert p.status == "assembled" and calls["upload"] == 0


def test_make_is_idempotent_for_uploaded_piece(tmp_path):
    d, calls = deps(tmp_path)
    p = _piece(); p.status = "uploaded"; p.ids["yt_id"] = "x"; pieces.save(p, tmp_path)
    pipeline.make(p, d, tmp_path)
    assert calls["write"] == 0


def _long_with_section(tmp_path, channel="sglearning", day=date(2026, 10, 21), section=(5, 9)):
    long_p = _piece("long", channel, day)                                    # a Wednesday: a Learning with SG long day
    s = good_script(); s["scenes"] = [dict(sc, vo=f"line {i + 1}") for i, sc in enumerate(s["scenes"] * 4)]
    if section:
        s["short_section"] = list(section)
    long_p.script = s; long_p.facts = FACTS; long_p.status = "uploaded"; long_p.topic = {"id": "gold-fall", "title": "Sona kyun gira", "hooks": ["h1"]}
    pieces.save(long_p, tmp_path)
    return long_p


def test_the_short_of_the_day_after_a_long_is_made_from_its_marked_section(tmp_path):
    _long_with_section(tmp_path)
    seen = {}
    def write_fn(piece, sheet, library, hashtags):
        seen.update(sheet=sheet)
        return {"script": good_script(), "writer": "claude"}
    d, calls = deps(tmp_path, write=write_fn)
    p = pipeline.make(_piece("short", "sglearning", date(2026, 10, 22)), d, tmp_path)
    assert calls["research"] == 0 and calls["topics"] == 0 and p.status == "uploaded"        # no research, no other topic
    assert p.topic["from_long"] == "2026-10-21-sglearning-long" and p.topic["id"] == "gold-fall#short"
    assert [sc["vo"] for sc in seen["sheet"]["long_scenes"]] == ["line 5", "line 6", "line 7", "line 8", "line 9"]
    assert "whole by itself" in seen["sheet"]["summary"] and seen["sheet"]["facts"] == FACTS


def test_a_short_two_days_after_a_long_keeps_its_own_topic(tmp_path):
    _long_with_section(tmp_path)
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece("short", "sglearning", date(2026, 10, 23)), d, tmp_path)
    assert "from_long" not in p.topic and calls["topics"] == 1 and calls["research"] == 1


def test_a_topic_the_founder_locked_for_the_slot_outranks_the_short_cut_from_the_long(tmp_path):
    """4 Dec 2026: Sunday's locked Char Dham Short was written as the Qin Shi Huang long's Short."""
    import json
    _long_with_section(tmp_path)
    short = _piece("short", "sglearning", date(2026, 10, 22))
    (tmp_path / "content").mkdir(exist_ok=True)
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"week_of": "2026-10-19", "entries": {
        short.id: {"id": "wk-fixed", "title": "Char Dham kaise tay hue?", "summary": "s", "hooks": ["h"], "weekly": True, "locked": True}}}))
    got = pipeline._pick_topic(short, deps(tmp_path)[0], tmp_path, set())
    assert got and got["id"] == "wk-fixed" and "from_long" not in got


def test_short_from_long_gives_way_when_the_long_is_not_ready_or_already_used(tmp_path):
    short = _piece("short", "sglearning", date(2026, 10, 22))
    assert pipeline.short_from_long(short, tmp_path) is None                              # no long yet
    _long_with_section(tmp_path, section=None)
    got = pipeline.short_from_long(short, tmp_path)
    assert got and len(got["long_scenes"]) == 12                                          # no marked run: the writer gets the whole long
    assert pipeline.short_from_long(short, tmp_path, {"gold-fall#short"}) is None         # tried and turned down: the planned topic follows
    other = _piece("short", "sglearning", date(2026, 10, 22)); other.id = "2026-10-22-sglearning-short-b"; other.topic = {"from_long": "2026-10-21-sglearning-long"}
    pieces.save(other, tmp_path)
    assert pipeline.short_from_long(short, tmp_path) is None                              # one Short per long
    assert pipeline.short_from_long(_piece("long", "sglearning", date(2026, 10, 22)), tmp_path) is None


def test_a_topic_whose_research_was_cut_off_is_tried_again_by_the_same_piece(tmp_path):
    seen = []
    d, calls = deps(tmp_path)
    d.topic = lambda piece, used: (seen.append("planned-1" in used), dict(TOPIC, id="planned-1", link="https://e/p"))[1]
    p = _piece(); p.topic = {"id": "planned-1", "link": "https://e/p"}; p.status = "failed-research"
    p.reasons = ["try 1, stopped: gemini failed (402): credits are depleted"]
    pieces.save(p, tmp_path)
    out = pipeline.make(p, d, tmp_path)
    assert seen[0] is False and out.status == "uploaded" and out.topic["id"] == "planned-1"


def _plan(tmp_path, entries):
    (tmp_path / "content").mkdir(exist_ok=True)
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"week_of": "2026-10-20", "entries": entries}))


def test_a_slot_whose_planned_topic_is_dead_borrows_the_next_trending_topic_and_says_so(tmp_path):
    _plan(tmp_path, {"2026-10-20-sglearning-short": {"id": "wk-a", "title": "Dead one", "weekly": True, "trend": True},
                     "2026-10-21-arthvan-short": {"id": "wk-x", "title": "Other channel", "weekly": True},
                     "2026-10-21-sglearning-short": {"id": "wk-b", "title": "Next trending", "weekly": True, "trend": True}})
    told = []
    d, calls = deps(tmp_path)
    d.intro_notify = told.append
    p = _piece(); p.ids["dead_topics"] = ["wk-a"]
    got = pipeline._pick_topic(p, d, tmp_path, {"wk-a"})
    assert got["id"] == "wk-b" and got["borrowed_from"] == "2026-10-21-sglearning-short" and calls["topics"] == 0
    assert len(told) == 1 and "Next trending" in told[0] and "Dead one" in told[0]


def test_an_empty_slot_is_silent_and_the_bank_is_not_taken(tmp_path):
    _plan(tmp_path, {})
    told = []
    d, calls = deps(tmp_path)
    d.topic = lambda piece, used: None
    d.intro_notify = told.append
    assert pipeline._pick_topic(_piece(), d, tmp_path, set()) is None and told == []


def test_the_production_picker_never_takes_a_bank_topic_for_a_daily_slot(tmp_path, monkeypatch):
    _plan(tmp_path, {})
    d = pipeline.real_deps(tmp_path)
    assert d.topic(_piece(day=date(2026, 12, 2)), set()) is None


def test_a_deepen_flag_researches_the_same_topic_again_and_keeps_the_old_facts(tmp_path):
    """29 Nov 2026 audit: the blockbuster long was written on 9 facts; it is researched again and rewritten on the larger sheet."""
    seen = {}
    def write_fn(piece, sheet, library, hashtags):
        seen["facts"] = len(sheet["facts"]); seen["revise"] = piece.topic.get("revise")
        return {"script": good_script(), "writer": "claude"}
    d, calls = deps(tmp_path, write=write_fn)
    d.research = lambda topic, ch: (seen.setdefault("kind", topic.get("kind")), {"facts": FACTS + [dict(FACTS[0], text="a brand new fact", number=99.0)], "summary": "s"})[1]
    p = _piece("long")
    p.topic = {"title": "Avengers money", "id": "x", "rewrite": "keep scenes 1-5; speak more figures", "deepen": True}
    p.facts = list(FACTS); p.status = "planned"
    out = pipeline.make(p, d, tmp_path)
    assert seen["kind"] == "long" and seen["facts"] == len(FACTS) + 1 and "keep scenes 1-5" in (seen["revise"] or "") and out.status == "uploaded"
    assert calls["topics"] == 0 and "deepen" not in out.topic


def test_myth_short_reuses_long_scenes(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short")})
    long_p = _piece("long", "arthvan", date(2026, 10, 18))
    s = good_script(); s["scenes"] = s["scenes"] * 4                         # 12 scenes
    long_p.script = s; long_p.facts = FACTS; long_p.status = "uploaded"; long_p.topic = {"id": "dwarka-underwater", "hooks": ["h1", "h2", "h3"]}
    pieces.save(long_p, tmp_path)
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece("short", "arthvan", date(2026, 10, 21)), d, tmp_path)
    assert calls["research"] == 0 and calls["write"] == 1                   # no new research; the writer cuts the Short from the long's scenes
    assert p.topic["from_long"] == "2026-10-18-arthvan-long" and p.status == "uploaded"


def test_myth_short_without_long_fails_cleanly(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short")})
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece("short", "arthvan", date(2026, 10, 21)), d, tmp_path)
    assert p.status == "failed-topic" and calls["write"] == 0


def test_myth_short_teases_next_long_when_previous_missing(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short")})
    long_p = _piece("long", "arthvan", date(2026, 10, 22))
    long_p.script = good_script(); long_p.facts = FACTS; long_p.status = "uploaded"; long_p.topic = {"id": "dwarka-underwater", "hooks": ["h1", "h2", "h3"]}
    pieces.save(long_p, tmp_path)
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece("short", "arthvan", date(2026, 10, 21)), d, tmp_path)
    assert p.topic["from_long"] == "2026-10-22-arthvan-long" and p.status == "uploaded"


def test_make_resumes_from_written_script_without_rewriting(tmp_path):
    d, calls = deps(tmp_path)
    p = _piece(); p.script = good_script(); p.facts = FACTS; p.topic = dict(TOPIC); p.status = "failed-voice"; p.writer = "claude"
    pieces.save(p, tmp_path)
    q = pipeline.make(p, d, tmp_path)
    assert calls["research"] == 0 and calls["write"] == 0 and calls["say"] == 3 and q.status == "uploaded"


def test_make_voice_api_error_marks_failed_voice(tmp_path):
    def say_fn(text, voice_id, out_wav):
        raise voice.VoiceError("429 quota")
    d, calls = deps(tmp_path, say=say_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "failed-voice" and "429" in p.reasons[-1]


def test_make_research_error_parks_piece_and_tries_next_topic(tmp_path):
    from engine import research
    n = {"calls": 0}

    def research_fn(topic, channel):
        n["calls"] += 1
        if n["calls"] == 1:
            raise research.ResearchError("empty reply")
        return {"facts": FACTS, "summary": "s"}

    d, calls = deps(tmp_path, research=research_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert n["calls"] == 2 and p.status == "uploaded" and any("empty reply" in r for r in p.reasons)


def test_make_all_research_fails_marks_failed_research(tmp_path):
    from engine import gemini

    def research_fn(topic, channel):
        raise gemini.GeminiError("503 busy")

    d, calls = deps(tmp_path, research=research_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "failed-research" and calls["write"] == 0


def test_produce_keeps_resumable_status(tmp_path, monkeypatch):
    from engine import produce
    seen = {}
    p = _piece(); p.script = good_script(); p.facts = FACTS; p.topic = dict(TOPIC); p.status = "failed-voice"
    pieces.save(p, tmp_path)
    d, calls = deps(tmp_path)
    produce.run(tmp_path, date(2026, 10, 20), max_pieces=1, dry_run=True, only={"sglearning:short"}, deps=d, notify=lambda t: True)
    assert calls["write"] == 0 and calls["say"] == 3


def test_source_strip_follows_each_scenes_fact(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    rendered = []
    def card_fn(kind, data, out, size):
        rendered.append((kind, data.get("name"))); Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"png"); return Path(out)
    d.render_card = card_fn
    p = _piece("long"); p.facts = [dict(FACTS[0], source_name="ET"), dict(FACTS[1], source_name="PPAC")]
    pipeline.make(p, d, tmp_path)
    assert {n for k, n in rendered if k == "source"} == {"ET", "PPAC"}


def test_commons_credit_reaches_description_and_scene(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    def commons(q, out):
        Path(out).mkdir(parents=True, exist_ok=True); (Path(out) / "x.jpg").write_bytes(b"j")
        return {"path": Path(out) / "x.jpg", "credit": "Photographer, CC BY-SA 4.0, Wikimedia Commons", "title": "File:x.jpg", "url": "u"}
    d.commons = commons
    def write_fn(piece, sheet, library, hashtags):
        s = good_script(); s["scenes"][2]["visual"] = {"type": "photo", "prompt": "Dwarka", "card": None}; return {"script": s, "writer": "claude", "note": ""}
    d.write = write_fn
    p = pipeline.make(_piece("long"), d, tmp_path)
    assert p.script["scenes"][2].get("credit", "").startswith("Photographer")
    from engine import youtube
    from datetime import datetime, timezone
    assert "Photos:" in youtube.metadata(p, datetime(2026, 10, 20, 14, 30, tzinfo=timezone.utc), {})["snippet"]["description"]


def test_mid_scene_avatar_uses_avatar_card(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    kinds = []
    def card_fn(kind, data, out, size):
        kinds.append(kind); Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"png"); return Path(out)
    d.render_card = card_fn
    def write_fn(piece, sheet, library, hashtags):
        s = good_script(); s["scenes"][1]["visual"] = {"type": "avatar", "prompt": "thinking", "card": None}; return {"script": s, "writer": "claude", "note": ""}
    d.write = write_fn
    pipeline.make(_piece("long"), d, tmp_path)
    assert kinds[:2] == ["hook", "avatar"]


def test_length_only_reject_asks_writer_to_revise_same_topic(tmp_path):
    n = {"lint": 0}

    def lint_fn(piece, prior):
        n["lint"] += 1
        return ["length: 150 words, allowed 90-135"] if n["lint"] == 1 else []

    seen = []

    def write_fn(piece, sheet, library, hashtags):
        seen.append(dict(piece.topic)); return {"script": good_script(), "writer": "claude", "note": ""}

    d, calls = deps(tmp_path, lint=lint_fn, write=write_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "uploaded" and calls["topics"] == 1 and calls["research"] == 1 and len(seen) == 2
    assert "revise" not in seen[0] and "150 words" in seen[1]["revise"]


def test_pack_mode_stops_after_script_and_sends_pack(tmp_path):
    d, calls = deps(tmp_path)
    sent = []
    d.pack = lambda piece: sent.append(piece.id) or [{"part": 1, "scene": 0, "narration": "n", "prompt": "p"}]
    d.pack_send = lambda piece, text: sent.append(("sent", piece.id)) or Path(tmp_path / "pack.txt")
    p = pipeline.make(_piece(), d, tmp_path, pack_mode=True)
    assert calls["say"] == 0 and calls["build"] == 0 and p.topic["pack"][0]["narration"] == "n" and ("sent", p.id) in sent


def test_produce_fallback_renders_stale_pack_near_slot(tmp_path):
    from datetime import datetime, timezone
    from engine import produce
    p = _piece(); p.script = good_script(); p.facts = FACTS; p.topic = dict(TOPIC, pack=[{"part": 1, "scene": 0, "narration": "n", "prompt": "p"}])
    p.status = "awaiting-clips"; pieces.save(p, tmp_path)
    d, calls = deps(tmp_path)
    # 20:00 IST slot on 20 Oct = 14:30 UTC; now = 12:00 UTC is within the 3-hour fallback window
    produce.run(tmp_path, date(2026, 10, 20), max_pieces=1, dry_run=True, only={"sglearning:short"}, deps=d, notify=lambda t: True,
                now_utc=datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc))
    q = pieces.load(p.id, tmp_path)
    assert calls["say"] == 3 and q.status == "assembled" and "pack cancelled" in q.reasons[-1]


def test_produce_leaves_fresh_pack_alone(tmp_path):
    from datetime import datetime, timezone
    from engine import produce
    p = _piece(); p.script = good_script(); p.facts = FACTS; p.topic = dict(TOPIC, pack=[{"part": 1, "scene": 0, "narration": "n", "prompt": "p"}])
    p.status = "awaiting-clips"; pieces.save(p, tmp_path)
    d, calls = deps(tmp_path)
    produce.run(tmp_path, date(2026, 10, 20), max_pieces=1, dry_run=True, only={"sglearning:short"}, deps=d, notify=lambda t: True,
                now_utc=datetime(2026, 10, 20, 3, 0, tzinfo=timezone.utc))
    assert calls["say"] == 0 and pieces.load(p.id, tmp_path).status == "awaiting-clips"


def test_avatar_scenes_use_cartoon_clips_when_enabled(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    made = []
    def cartoon_fn(wav, seconds, size, out, mood):
        made.append(mood); Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"mp4"); return Path(out)
    d.cartoon = cartoon_fn
    seen = {}
    def build_fn(piece, lines, visuals, size, out_dir, **kw):
        seen["visuals"] = [Path(v).suffix for v in visuals]; piece.timings = [0.0, 1.0, 2.0]
        out = Path(out_dir) / "reel.mp4"; out.write_bytes(b"mp4"); return out
    d.build = build_fn
    pipeline.make(_piece("long"), d, tmp_path)
    assert made == ["explaining_front"] and seen["visuals"][0] == ".mp4"            # the hook scene (avatar) became a talking-head clip


def test_story_format_uses_panels_cast_refs_and_storyframe(tmp_path):
    d, calls = deps(tmp_path)
    painted, refs_seen, built = [], [], []
    def paint_fn(prompt, out, **kw):
        painted.append(kw.get("aspect")); refs_seen.append([Path(r).name for r in kw.get("refs", [])])
        Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"png"); return Path(out)
    def story_build(piece, lines, panels, size, out_dir):
        built.append(len(panels)); piece.timings = [0.0] * len(panels); out = Path(out_dir) / "reel.mp4"; out.write_bytes(b"mp4"); return out
    d.paint = paint_fn; d.story_build = story_build
    d.cast_refs = lambda prompt, **kw: [Path("/cast/sg.png")] if "SG" in prompt else []
    def write_fn(piece, sheet, library, hashtags):
        s = good_script(); s["title"] = "Papa ne 20 saal *FD* mein rakha 💔"
        for sc in s["scenes"]:
            sc["visual"] = {"type": "art", "prompt": "SG and PAPA at the dining table", "card": None}
        return {"script": s, "writer": "gemini", "note": ""}
    d.write = write_fn
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "uploaded" and built == [3] and calls["build"] == 0
    assert painted == ["2:3"] * 3 + ["9:16"] and refs_seen[0] == ["sg.png"]          # three tall Short panels (25 Oct 2026), then the thumbnail reaction


def test_myth_story_short_is_standalone_and_panels_carry_labels(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})
    d, calls = deps(tmp_path)
    built = []
    d.story_build = lambda piece, lines, panels, size, out_dir: (built.append(piece.channel), setattr(piece, "timings", [0.0] * len(panels)), Path(out_dir, "reel.mp4").write_bytes(b"m"), Path(out_dir, "reel.mp4"))[-1]
    def write_fn(piece, sheet, library, hashtags):
        s = good_script(); s["title"] = "Samundar ke neeche *Dwarka*? 😱"
        for sc in s["scenes"]:
            sc["visual"] = {"type": "art", "prompt": "divers near stone walls", "card": None}; sc["label"] = "archaeology"
        return {"script": s, "writer": "claude", "note": ""}
    d.write = write_fn
    p = pipeline.make(_piece("short", "arthvan", date(2026, 10, 21)), d, tmp_path)
    assert p.status == "uploaded" and calls["research"] == 1 and built == ["arthvan"] and "from_long" not in p.topic


def test_fixable_rejects_revise_same_topic(tmp_path):
    n = {"lint": 0}
    def lint_fn(piece, prior):
        n["lint"] += 1
        return ["label: scene 11 has no evidence label", "length: 238 words, allowed 150-230"] if n["lint"] == 1 else []
    d, calls = deps(tmp_path, lint=lint_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "uploaded" and calls["topics"] == 1 and calls["write"] == 2


def test_an_advice_word_is_reworded_on_the_same_topic(tmp_path):
    n = {"lint": 0}
    def lint_fn(piece, prior):
        n["lint"] += 1
        return ["advice: becho", "politics: modi"] if n["lint"] == 1 else []
    d, calls = deps(tmp_path, lint=lint_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "uploaded" and calls["topics"] == 1 and calls["write"] == 2


def test_story_pieces_skip_the_freeze_check(tmp_path):
    seen = {}
    def qa_fn(path, kind, voiced_seconds, caption_cues, **kw):
        seen.update(kw); return []
    d, calls = deps(tmp_path, qa=qa_fn)
    d.story_build = lambda piece, lines, panels, size, out_dir: (setattr(piece, "timings", [0.0] * len(panels)), Path(out_dir, "reel.mp4").write_bytes(b"m"), Path(out_dir, "reel.mp4"))[-1]
    pipeline.make(_piece(), d, tmp_path)
    assert seen.get("check_freeze") is False and seen.get("story") is True


def test_make_picks_voice_from_pool_per_piece(tmp_path, monkeypatch):
    from engine import voice
    monkeypatch.setattr(voice, "pick", lambda pid, root=None: "voice_pool_" + pid[-5:])
    heard = []
    def say_fn(text, voice_id, out_wav):
        heard.append(voice_id)
        import wave
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x00" * 24000)
        return 1.0
    d, calls = deps(tmp_path, say=say_fn)
    pipeline.make(_piece("long"), d, tmp_path)
    assert heard and set(heard) == {"voice_pool_-long"}


def test_writer_failure_marks_the_piece_instead_of_crashing(tmp_path):
    from engine import writer

    def boom(piece, sheet, library, hashtags):
        raise writer.WriterError("claude failed: 400; gemini failed: JSONDecodeError")
    d, calls = deps(tmp_path, write=boom)
    p = pipeline.make(_piece("long"), d, tmp_path)
    assert p.status == "failed-write" and "gemini failed" in p.reasons[-1] and calls["say"] == 0


def test_claude_fallback_is_recorded_on_the_piece(tmp_path):
    d, calls = deps(tmp_path, write=lambda piece, sheet, library, hashtags: {"script": good_script(), "writer": "gemini", "note": "claude failed: BadRequestError: 400"})
    p = pipeline.make(_piece(), d, tmp_path, dry_run=True)
    assert p.writer == "gemini" and any(r.startswith("claude failed") for r in p.reasons)


def test_one_crashing_piece_never_stops_the_run(tmp_path, monkeypatch):
    """21 Oct 2026: the long's crash ended the run; the pieces after it were never tried."""
    from engine import produce
    order = []
    real = pipeline.make

    def make(piece, deps_, root, **kw):
        order.append(piece.id)
        if len(order) == 1:
            raise ValueError("unexpected")
        return real(piece, deps_, root, **kw)
    monkeypatch.setattr(pipeline, "make", make)
    monkeypatch.setattr(produce.gitsync, "safe_commit", lambda root, msg: "")
    d, calls = deps(tmp_path)
    texts = []
    code = produce.run(tmp_path, date(2026, 10, 20), max_pieces=2, dry_run=True, only={"sglearning:short"}, deps=d, notify=texts.append)
    assert code == 1 and len(order) == 2                                   # the second piece was still made
    assert pieces.load(order[0], tmp_path).status == "failed-crash"


def test_unsourced_numbers_get_a_rewrite_on_the_same_topic(tmp_path):
    seen = []

    def write_fn(piece, sheet, library, hashtags):
        seen.append(piece.topic.get("revise"))
        return {"script": good_script(), "writer": "claude", "note": ""}
    checks = iter([[11.0], []])
    d, calls = deps(tmp_path, write=write_fn, claims_check=lambda piece: next(checks))
    p = pipeline.make(_piece(), d, tmp_path, dry_run=True)
    assert calls["topics"] == 1 and calls["research"] == 1                 # no new topic, no new research
    assert seen[0] is None and "numbers without a source: 11" in seen[1]
    assert p.status == "assembled"


def test_too_long_video_is_rewritten_shorter_not_retried_forever(tmp_path):
    d, calls = deps(tmp_path, qa=lambda path, kind, voiced, cues, **kw: ["duration: 113.2s, allowed 40-95s"])
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "qa_failed" and p.script is None and "at most" in p.topic["rewrite"]
    notes = []

    def write_fn(piece, sheet, library, hashtags):
        notes.append(piece.topic.get("revise"))
        return {"script": good_script(), "writer": "claude", "note": ""}
    d2, calls2 = deps(tmp_path, write=write_fn)
    p.status = "planned"                                                     # what produce does for a piece without a script
    p = pipeline.make(p, d2, tmp_path, dry_run=True)
    assert calls2["topics"] == 0 and calls2["research"] == 0                 # same topic, same facts
    assert notes[0].startswith("length: the voiced video ran 113s") and p.status == "assembled"


def test_a_draft_cooking_in_claudes_batch_lane_parks_the_piece_and_the_next_run_collects_it(tmp_path):
    d, calls = deps(tmp_path)
    states = iter([{"script": None, "writer": "claude", "note": "", "state": "writing"}, {"script": good_script(), "writer": "claude", "note": "", "state": "ready"}])
    seen = []
    def write_fn(piece, sheet, library, hashtags):
        calls["write"] += 1; seen.append(sheet); return next(states)
    d.write = write_fn
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "writing" and p.topic["sheet"]["facts"] == FACTS and calls["research"] == 1 and calls["say"] == 0
    p = pipeline.make(pieces.load(p.id, tmp_path), d, tmp_path)
    assert p.status == "uploaded" and calls["research"] == 1 and calls["write"] == 2            # no new research: the stored sheet was reused
    assert seen[1]["facts"] == FACTS and "sheet" not in p.topic


def test_weak_shorts_get_one_second_chance_a_day_oldest_first(tmp_path):
    import json
    from datetime import date
    from engine import pieces, pipeline
    (tmp_path / "logs").mkdir()
    rows = [{"id": "2026-10-22-arthvan-short", "channel": "arthvan", "day": "2026-10-22", "ig_views": 78},
            {"id": "2026-10-23-sglearning-short", "channel": "sglearning", "day": "2026-10-23", "ig_views": 65},
            {"id": "2026-10-21-sglearning-short", "channel": "sglearning", "day": "2026-10-21", "ig_views": 1358},
            {"id": "2026-10-26-sglearning-short", "channel": "sglearning", "day": "2026-10-26", "ig_views": 10}]     # not settled yet
    (tmp_path / "logs" / "whatworks.json").write_text(json.dumps({"month": rows}))
    for r in rows:
        p = pieces.Piece(id=r["id"], channel=r["channel"], kind="short", publish_day=date.fromisoformat(r["day"]), status="posted")
        p.topic, p.facts, p.script = {"id": f"t{r['day']}"}, [{"text": "f", "number": 1}], {"hook": "h"}
        pieces.save(p, tmp_path)
    today = date(2026, 10, 27)
    mon_sg = pieces.Piece(id="2026-11-02-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 11, 2))
    mon_av = pieces.Piece(id="2026-11-02-arthvan-short", channel="arthvan", kind="short", publish_day=date(2026, 11, 2))
    assert pipeline.weak_remake_topic(mon_sg, tmp_path, today) is None                         # the oldest weak one is arthvan's
    t = pipeline.weak_remake_topic(mon_av, tmp_path, today)
    assert t["remake_of"] == "2026-10-22-arthvan-short" and t["remake_kind"] == "weak" and "78 views" in t["remake_note"]
    mon_av.topic = t
    pieces.save(mon_av, tmp_path)
    assert pipeline.weak_remake_topic(mon_sg, tmp_path, today) is None                         # one second chance a day
    tue_sg = pieces.Piece(id="2026-11-03-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 11, 3))
    assert pipeline.weak_remake_topic(tue_sg, tmp_path, today)["remake_of"] == "2026-10-23-sglearning-short"
    sun = pieces.Piece(id="2026-11-08-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 11, 8))
    assert pipeline.weak_remake_topic(sun, tmp_path, today) is None                            # Sunday is always a new topic


def test_checking_on_a_parked_draft_does_not_use_the_daily_draft_allowance(tmp_path):
    from engine.config import today_pacific
    d, calls = deps(tmp_path)
    states = iter([{"script": None, "writer": "claude", "note": "", "state": "writing"}, {"script": good_script(), "writer": "claude", "note": "", "state": "ready"}])
    def write_fn(piece, sheet, library, hashtags):
        piece.ids["write_batch"] = {"id": "msgbatch_1"}; return next(states)
    d.write = write_fn
    p = pipeline.make(_piece(), d, tmp_path)
    p = pieces.load(p.id, tmp_path)
    p.ids["budget"] = {"day": today_pacific().isoformat(), "drafts": pipeline.DAILY_DRAFTS}   # 27 Oct 2026: six checks used the whole day's allowance
    pieces.save(p, tmp_path)
    assert pipeline.make(p, d, tmp_path).status == "uploaded"


def test_produce_collects_a_parked_draft_instead_of_picking_the_topic_again(tmp_path):
    from engine import produce
    d, calls = deps(tmp_path)
    states = iter([{"script": None, "writer": "claude", "note": "", "state": "writing"}, {"script": good_script(), "writer": "claude", "note": "", "state": "ready"}])
    d.write = lambda piece, sheet, lib, tags: (calls.__setitem__("write", calls["write"] + 1), next(states))[1]
    produce.run(tmp_path, date(2026, 10, 20), max_pieces=1, dry_run=True, only={"sglearning:short"}, deps=d, notify=lambda t: True)
    assert pieces.load(_piece().id, tmp_path).status == "writing" and calls["topics"] == 1 and calls["research"] == 1
    produce.run(tmp_path, date(2026, 10, 20), max_pieces=1, dry_run=True, only={"sglearning:short"}, deps=d, notify=lambda t: True)
    assert calls["topics"] == 1 and calls["research"] == 1 and calls["write"] == 2      # 27 Oct 2026: it used to re-pick and re-research


def test_a_myth_short_opens_on_a_credited_photo_of_its_place_only_when_the_script_names_it(tmp_path):
    from engine import instagram
    d, calls = deps(tmp_path)
    p = pieces.Piece(id="2026-11-10-arthvan-short", channel="arthvan", kind="short", publish_day=date(2026, 11, 10))
    p.topic = {"place": "Konark, Odisha"}
    p.script = {"title": "Konark ka *chumbak*? 🤯", "hook": "Kya Konark mandir par 52 ton ka chumbak tha?", "scenes": [{"vo": "x", "visual": {"prompt": "temple"}}],
                "captions": {"instagram": {"caption": "c", "hashtags": []}}}
    seen = []
    def commons(q, out_dir):
        seen.append(q); out_dir.mkdir(parents=True, exist_ok=True); f = out_dir / "k.jpg"; f.write_bytes(b"j")
        return {"path": f, "credit": "A. Person, CC BY-SA 4.0, Wikimedia Commons", "title": "File:Konark Sun Temple.jpg"}
    d.commons = commons
    sc = p.script["scenes"][0]
    out = pipeline._visual_for(p, 0, sc, d, tmp_path, (1080, 1920))
    assert seen == ["Konark"] and out.name == "visual00.png" and sc["credit"].startswith("A. Person")
    assert "Photo: A. Person, CC BY-SA 4.0, Wikimedia Commons" in instagram.caption_text(p)
    p.topic = {"place": "Abhaneri, Rajasthan"}                                      # the script is about another place: no photo
    assert pipeline.place_key(p) == ""


def test_the_batch_paints_exactly_what_each_scene_asks_for():
    """26-31 Oct 2026: the batch painted 4:5 without the panel note, every scene missed its cached picture and was paid twice."""
    from datetime import date
    from engine import pipeline
    from engine.pieces import Piece
    for kind in ("short", "long"):
        p = Piece(id=f"2026-11-01-sglearning-{kind}", channel="sglearning", kind=kind, publish_day=date(2026, 11, 1))
        p.script = {"hook": "h", "scenes": [{"vo": "x", "visual": {"type": "art", "prompt": "a kirana shop"}}]}
        asked = []
        deps = pipeline.Deps.__new__(pipeline.Deps)
        deps.cast_refs = None
        deps.paint = lambda prompt, out, aspect=None, refs=(): asked.append((prompt, aspect)) or out
        pipeline._visual_for(p, 0, p.script["scenes"][0], deps, __import__("pathlib").Path("/tmp"), (1080, 1920) if kind == "short" else (1920, 1080))
        job = pipeline.picture_jobs(p, deps)[0]
        assert asked[0] == (job[0], job[2])
    assert job[2] == "21:9"


def test_a_gemini_failure_stops_the_piece_after_one_topic(tmp_path):
    """3 Nov 2026 (cost): a failed Gemini call is not about the topic, so the other two topics are not tried."""
    from engine import gemini
    tries = []

    def research_fn(topic, channel):
        tries.append(topic)
        raise gemini.GeminiError("gemini-3.8-flash failed (402): prepayment credits are depleted")

    d, _calls = deps(tmp_path, research=research_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "failed-research" and len(tries) == 1 and "stopped" in p.reasons[-1]


def test_a_finished_piece_waits_for_the_founders_intro_then_uploads_when_the_clip_comes(tmp_path, monkeypatch):
    """4 Nov 2026: with intro_notify set, step 10 asks for the intro and parks the piece; the sweep merges the clip and uploads."""
    from datetime import datetime, timezone
    from engine import intro, pieces
    sent = []
    d, calls = deps(tmp_path)
    d.intro_notify = sent.append
    monkeypatch.setattr(intro, "_ask_claude", lambda prompt: "Aapka paisa doobta hai, unki fees pakki rehti hai")
    p = pipeline.make(_piece(day=date(2027, 1, 10)), d, tmp_path)                       # a slot well ahead: the deadline has not passed
    assert p.status == "intro-wait" and calls["upload"] == 0 and p.topic["intro"]["text"].endswith(p.topic["intro"]["closing"]) and p.topic["intro"]["closing"] in intro.CLOSINGS
    sent[:] = [m for m in sent if "bank topic" not in m]            # the fake topic is a bank one: its own warning is tested elsewhere
    assert len(sent) == 1 and "Intro for" in sent[0] and p.ids["intro_sent"]
    p2 = pipeline.make(pieces.load(p.id, tmp_path), d, tmp_path)                       # no clip yet, before the deadline: still waiting
    assert p2.status == "intro-wait" and calls["upload"] == 0 and len(sent) == 1
    clip = intro.clip_path(tmp_path, p); clip.parent.mkdir(parents=True, exist_ok=True); clip.write_bytes(b"clip")
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    monkeypatch.setattr(intro, "compose", lambda piece, c, out_dir: (out_dir / "reel.mp4"))
    heard = (p.topic["intro"]["text"]).lower()
    from engine import inbox
    monkeypatch.setattr(inbox, "transcribe", lambda c: heard)
    p3 = pipeline.make(pieces.load(p.id, tmp_path), d, tmp_path)
    assert p3.status == "uploaded" and calls["upload"] == 1 and "merged" in sent[-1]


def test_without_intro_notify_the_piece_uploads_as_before(tmp_path):
    d, calls = deps(tmp_path)
    p = pipeline.make(_piece(day=date(2027, 1, 10)), d, tmp_path)
    assert p.status == "uploaded" and calls["upload"] == 1


def test_a_day_whose_slot_already_holds_a_video_makes_nothing_and_adopts_it(tmp_path):
    notes = []
    d, calls = deps(tmp_path, slot_holders=lambda piece: ["vidA"], intro_notify=notes.append)
    p = pipeline.make(_piece(day=date(2027, 1, 11)), d, tmp_path)
    assert p.status == "uploaded" and p.ids["yt_id"] == "vidA" and p.topic["adopted"] is True
    assert calls["topics"] == 0 and calls["write"] == 0 and calls["paint"] == 0 and calls["say"] == 0 and calls["upload"] == 0
    assert notes and "One day, one video" in notes[0]


def test_an_empty_or_unreachable_slot_check_lets_the_piece_be_made(tmp_path):
    for holders in (lambda piece: [], lambda piece: (_ for _ in ()).throw(RuntimeError("down"))):
        d, calls = deps(tmp_path, slot_holders=holders)
        p = pipeline.make(_piece(day=date(2027, 1, 12)), d, tmp_path / str(id(holders)))
        assert p.status == "uploaded" and calls["upload"] == 1 and not p.topic.get("adopted")


def test_the_weekly_plan_outranks_a_remake_of_a_weak_reel(tmp_path, monkeypatch):
    """8 Nov 2026: the 14 Nov Short was made as a second chance of an old 174-view Reel although the weekly YouTube research had planned another topic."""
    import json
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"entries": {"2026-11-14-sglearning-short": {"id": "wk-1", "title": "Planned topic"}}}))
    monkeypatch.setattr(pipeline, "weak_remake_topic", lambda piece, root: {"id": "remake", "title": "Old topic"})
    d, _calls = deps(tmp_path)
    p = _piece(day=date(2026, 11, 14))
    assert pipeline._pick_topic(p, d, tmp_path, set())["title"] == "Planned topic"
    assert pipeline._pick_topic(p, d, tmp_path, {"wk-1"})["title"] != "Old topic"               # 10 Nov 2026: a failed planned topic is followed by a fresh one, never a weak remake
    monkeypatch.setattr(pipeline, "WEAK_REMAKES", True)
    assert pipeline._pick_topic(p, d, tmp_path, {"wk-1"})["title"] == "Old topic"               # the old order, kept behind the switch


def test_realistic_opening_test_only_touches_the_configured_shorts(tmp_path):
    from engine import pipeline
    from types import SimpleNamespace as NS
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "hero-test.json").write_text('{"channel": "arthvan", "from": "2026-11-16", "to": "2026-11-18", "scenes": 2}')
    p = lambda day, kind="short", ch="arthvan": NS(id=f"{day}-{ch}-{kind}", kind=kind, channel=ch)
    assert pipeline.is_hero(p("2026-11-16"), 0, tmp_path) and pipeline.is_hero(p("2026-11-17"), 1, tmp_path)
    assert not pipeline.is_hero(p("2026-11-17"), 2, tmp_path)               # only the first two pictures
    assert not pipeline.is_hero(p("2026-11-19"), 0, tmp_path)               # outside the dates
    assert not pipeline.is_hero(p("2026-11-16", ch="sglearning"), 0, tmp_path)
    assert not pipeline.is_hero(p("2026-11-16", kind="long"), 0, tmp_path)
    assert not pipeline.is_hero(p("2026-11-16"), 0, tmp_path / "nowhere")   # no file: nothing changes
    full, aspect = pipeline.panel_request(p("2026-11-16"), "A fort", True)
    assert "Photorealistic" in full and aspect == "2:3"


def test_a_topic_whose_research_found_nothing_is_never_tried_again_for_that_piece(tmp_path):
    """10 Nov 2026: the 16 Nov long re-tried the same unresearchable topics on every run and never reached the next one."""
    seen = []

    def topic_fn(piece, used):
        for link in ("https://e/dead1", "https://e/dead2", "https://e/dead3", "https://e/good"):
            if link not in used:
                return dict(TOPIC, link=link)

    def research_fn(topic, channel):
        seen.append(topic["link"])
        return {"facts": FACTS if topic["link"].endswith("good") else [], "summary": "s"}

    d, calls = deps(tmp_path, research=research_fn, topic=topic_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert p.status == "failed-research" and [k for k in p.ids["dead_topics"] if k.startswith("https")] == ["https://e/dead1", "https://e/dead2", "https://e/dead3"]
    p = pipeline.make(pieces.load(p.id, tmp_path), d, tmp_path)                     # the next run starts at the topic behind them
    assert seen[-1] == "https://e/good" and p.status == "uploaded"


def test_a_new_style_long_asks_for_a_realistic_16_by_9_picture():
    from types import SimpleNamespace as NS
    full, aspect = pipeline.panel_request(NS(id="2026-11-22-arthvan-long", kind="long", channel="arthvan"), "A fort at dawn", True)
    assert aspect == "16:9" and "Photorealistic" in full and "lower fifth" in full
    _full, old = pipeline.panel_request(NS(id="2026-11-19-arthvan-long", kind="long", channel="arthvan"), "A fort at dawn")
    assert old == pipeline.LONG_PANEL_ASPECT


def test_a_review_that_redraws_sends_the_piece_back_to_drawing_once_and_then_it_uploads(tmp_path, monkeypatch):
    """Founder, 24 Nov 2026: the analysis acts. The finished-video review may redraw pictures once before upload."""
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})
    seen = []
    def review(piece, video, out_dir):
        if piece.ids.get("watch"):                                 # the rebuilt video: not reviewed again
            return None
        piece.ids["watch"] = {"opening": 4}; piece.ids["watch_redo"] = [0]; seen.append(piece.id)
        return {"redrawn": [0]}
    d, calls = deps(tmp_path)
    d.watch = review
    p = pipeline.make(_piece("long"), d, tmp_path)
    assert p.status == "voiced" and calls["upload"] == 0 and "redrawing 1 picture" in p.reasons[-1]
    p = pipeline.make(pieces.load(p.id, tmp_path), d, tmp_path)   # the next run picks it up, draws, builds and uploads
    assert p.status == "uploaded" and calls["upload"] == 1 and seen == [p.id]


def _weak(score=6, verdict="fix first"):
    return {"score": score, "verdict": verdict, "faults": [{"kind": "opening", "what": "the answer waits 46 seconds", "fix": "answer early"}]}


def test_a_weak_audit_rewrites_an_engine_short_once_then_holds_it(tmp_path):
    """Founder, 8 Dec 2026: 'yes hold weak, even you suppose to imporve the video'. The 12 Jyotirlinga Short went out at 6/10."""
    told = []
    d, calls = deps(tmp_path, audit=lambda piece, video: _weak(), intro_notify=told.append)
    p = pipeline.make(_piece(), d, tmp_path)
    assert calls["upload"] == 0 and p.status == "qa_failed" and p.script is None and "answer early" in p.topic["rewrite"]
    assert p.ids["audit_redo"] == 1 and "audit" not in p.ids and "rewritten once" in told[-1]
    p = pipeline.make(p, d, tmp_path)                                   # the rewrite is voiced, drawn and audited again: still weak
    assert calls["write"] == 2 and calls["upload"] == 0 and p.status == "held" and "HELD" in told[-1]
    assert "held" in pieces.STATUSES and "held" not in pipeline.RESUMABLE


def test_a_rewrite_that_passes_the_audit_is_uploaded(tmp_path):
    marks = iter([_weak(), {"score": 8, "verdict": "publish", "faults": []}])
    d, calls = deps(tmp_path, audit=lambda piece, video: next(marks))
    p = pipeline.make(pipeline.make(_piece(), d, tmp_path), d, tmp_path)
    assert calls["upload"] == 1 and p.status == "uploaded" and p.ids["audit"]["score"] == 8


def test_his_own_video_is_held_not_rewritten_and_his_word_releases_it(tmp_path):
    def audit_fn(piece, video):
        piece.topic["script_ok"] = True                                 # his approved script is never rewritten behind his back
        return _weak(5, "remake")
    d, calls = deps(tmp_path, audit=audit_fn)
    p = pipeline.make(_piece(), d, tmp_path)
    assert calls["write"] == 1 and calls["upload"] == 0 and p.status == "held" and p.script
    p.ids["audit_ok"] = True                                            # "release it as it is"
    p.status = "voiced"
    p = pipeline.make(p, d, tmp_path)
    assert calls["upload"] == 1 and p.status == "uploaded"


def test_a_fix_first_of_seven_or_more_still_goes_out(tmp_path):
    d, calls = deps(tmp_path, audit=lambda piece, video: _weak(8, "fix first"))
    assert pipeline.make(_piece(), d, tmp_path).status == "uploaded" and calls["upload"] == 1
    assert pipeline.audit_weak(_weak(6)) and pipeline.audit_weak(_weak(9, "remake")) and not pipeline.audit_weak(_weak(7)) and not pipeline.audit_weak({})


def test_a_script_claude_wrote_in_a_session_is_used_without_the_api(tmp_path, monkeypatch):
    """Founder, 15 Dec 2026: 'Set up option 1, you write the scripts' (the API credit had run out)."""
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", {("sglearning", "short"), ("arthvan", "short")})   # presenter-era long path
    d, calls = deps(tmp_path)
    p = _piece("long")
    f = tmp_path / "inbox" / "scripts" / f"{p.id}.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"script": good_script(), "facts": [{"text": "a sourced fact", "url": "https://example.org"}]}))
    p = pipeline.make(p, d, tmp_path)
    assert p.status == "uploaded" and p.writer == "claude-session" and calls["write"] == 0 and calls["research"] == 0
    assert p.facts == [{"text": "a sourced fact", "url": "https://example.org"}]


def test_a_session_script_that_fails_the_checks_is_tried_once_then_the_usual_writers_take_over(tmp_path):
    d, calls = deps(tmp_path, claims_check=lambda piece: [12.0] if piece.writer == "claude-session" else [])
    p = _piece("long")
    f = tmp_path / "inbox" / "scripts" / f"{p.id}.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"script": good_script()}))
    p = pipeline.make(p, d, tmp_path)
    assert any("session script: numbers without a source: 12" in r for r in p.reasons)
    assert calls["write"] == 1 and p.writer == "claude"                 # the usual writer wrote it, the same run
    p.status, p.script = "planned", None
    assert pipeline._session_script(p, d, tmp_path, []) is None         # the same file is not tried again


def test_a_corrected_session_script_is_not_turned_down_as_too_close_to_its_own_first_version(tmp_path):
    from engine import lint
    p = _piece("long")
    p.script, p.status = good_script(), "planned"
    first = lint.script_text(p)
    seen = []
    d, _calls = deps(tmp_path, lint=lambda piece, prior: seen.append(list(prior)) or [])
    f = tmp_path / "inbox" / "scripts" / f"{p.id}.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"script": good_script()}))
    assert pipeline._session_script(p, d, tmp_path, [first, "another video"]) is not None
    assert seen == [["another video"]]
