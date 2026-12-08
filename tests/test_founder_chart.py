"""The founder's own chart is never changed by the engine (founder, 2 Dec 2026, on his December list for SG-MYTH-WORLD: 'do not change
anything until not told by me; if any limitations then before change let me know clearly')."""
import json
from datetime import date
from types import SimpleNamespace

from engine import pieces, pipeline, weekly
from engine.pieces import Piece


def _plan(tmp_path, entries):
    (tmp_path / "content").mkdir(exist_ok=True)
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"generated": "2026-12-02T05:00:00+00:00", "entries": entries}))


def _long(day):
    return Piece(id=f"{day}-arthvan-long", channel="arthvan", kind="long", publish_day=date.fromisoformat(day))


def test_the_live_plan_holds_his_eleven_december_topics_locked():
    from engine.config import ROOT
    e = json.loads((ROOT / "content" / "weekly-plan.json").read_text())["entries"]
    locked = {k[:10]: v["title"] for k, v in e.items() if v.get("locked") and k.endswith("-arthvan-long") and k.startswith("2026-12")}
    made = {p.id[:10] for p in pieces.list_all(ROOT) if p.channel == "arthvan" and p.kind == "long" and p.script}
    want = {"2026-12-08": "Trojan Horse", "2026-12-10": "Purane insaan", "2026-12-12": "Noah's Ark", "2026-12-15": "sabse purana mandir", "2026-12-17": "Punarjanm",
            "2026-12-19": "Bhagavad Gita", "2026-12-22": "Great Zimbabwe", "2026-12-24": "Rashiyan", "2026-12-26": "sardi",
            "2026-12-29": "Bina bijli", "2026-12-31": "Bermuda Triangle"}
    for day, word in want.items():
        assert day in made or word in locked.get(day, ""), f"{day}: {word} is neither locked in the plan nor already made"


def test_a_locked_topic_is_taken_even_when_the_theme_rule_would_turn_it_down(tmp_path, monkeypatch):
    from engine import themes
    _plan(tmp_path, {"2026-12-15-arthvan-long": {"id": "founder-x", "title": "sabse purana mandir", "summary": "s", "locked": True}})
    monkeypatch.setattr(themes, "allowed", lambda *a, **k: False)
    monkeypatch.setattr(themes, "blocked", lambda *a, **k: set())
    got = pipeline._pick_topic(_long("2026-12-15"), SimpleNamespace(intro_notify=None, topic=lambda p, u: {"id": "bank"}), tmp_path, set())
    assert got["title"] == "sabse purana mandir"


def test_a_locked_topic_that_cannot_be_made_is_not_replaced_and_he_is_told(tmp_path, monkeypatch):
    _plan(tmp_path, {"2026-12-15-arthvan-long": {"id": "founder-x", "title": "sabse purana mandir", "summary": "s", "locked": True},
                     "2026-12-17-arthvan-long": {"id": "wk-y", "title": "Another", "summary": "s"}})
    told = []
    deps = SimpleNamespace(intro_notify=told.append, topic=lambda p, u: {"id": "bank", "title": "from the old bank"})
    got = pipeline._pick_topic(_long("2026-12-15"), deps, tmp_path, {"founder-x"})        # its research found nothing earlier
    assert got is None and len(told) == 1 and "sabse purana mandir" in told[0] and "Nothing was put in its place" in told[0]
    assert pipeline._pick_topic(_long("2026-12-15"), deps, tmp_path, {"founder-x"}) is None and len(told) == 1      # told once


def test_a_locked_topic_is_never_lent_to_an_earlier_day(tmp_path):
    _plan(tmp_path, {"2026-12-10-arthvan-long": {"id": "wk-a", "title": "A"},
                     "2026-12-12-arthvan-long": {"id": "founder-b", "title": "Noah's Ark", "locked": True},
                     "2026-12-15-arthvan-long": {"id": "wk-c", "title": "C"}})
    got = weekly.reserve_for(tmp_path, _long("2026-12-10"), {"wk-a"})
    assert got["id"] == "wk-c" and got["borrowed_from"] == "2026-12-15-arthvan-long"


def test_the_morning_search_keeps_locked_topics_beyond_its_21_days(tmp_path, monkeypatch):
    far = "2026-12-31-arthvan-long"
    _plan(tmp_path, {far: {"id": "founder-z", "title": "Bermuda Triangle", "locked": True},
                     "2026-12-29-arthvan-long": {"id": "wk-q", "title": "not locked"}})
    seen = {}

    def build(root, today, rows, ask, keep=None):
        seen.update(keep or {})
        return {"entries": dict(keep or {})}
    monkeypatch.setattr(weekly, "build", build)
    monkeypatch.setattr(weekly, "open_slots", lambda root, today: [])                    # nothing of the 31st is inside the window
    plan = weekly.run(tmp_path, today=date(2026, 12, 3), rows={}, notify=lambda t: None, dry=True)
    assert list(seen) == [far] and list(plan["entries"]) == [far]


def test_while_the_founder_chooses_topics_a_slot_without_his_topic_drafts_nothing_and_asks_once(tmp_path):
    (tmp_path / "content").mkdir(exist_ok=True)
    (tmp_path / "content" / "founder-topics.json").write_text('{"only": true}')
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"entries": {
        "2026-12-15-arthvan-long": {"id": "wk-x", "title": "Planner's own pick", "trend": True}}}))
    told = []
    deps = SimpleNamespace(intro_notify=told.append, topic=lambda p, u: {"id": "bank"})
    assert pipeline._pick_topic(_long("2026-12-15"), deps, tmp_path, set()) is None
    assert pipeline._pick_topic(_long("2026-12-15"), deps, tmp_path, set()) is None and len(told) == 1 and "Send me the topic" in told[0]
    (tmp_path / "content" / "weekly-plan.json").write_text(json.dumps({"entries": {
        "2026-12-15-arthvan-long": {"id": "founder-y", "title": "His topic", "locked": True}}}))
    assert pipeline._pick_topic(_long("2026-12-15"), deps, tmp_path, set())["id"] == "founder-y"
