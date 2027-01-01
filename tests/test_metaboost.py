import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from engine import metaboost, pieces

NOW = datetime(2026, 11, 8, 3, 30, tzinfo=timezone.utc)
CFG = json.loads((Path(__file__).resolve().parent.parent / "content" / "meta-boost.json").read_text())
ENV = {"META_ACCESS_TOKEN": "t", "META_AD_ACCOUNT_ID": "123", "META_PAGE_ID": "p1", "IG_USER_ID": "ig1"}


def _piece(root, pid, day, ig="r1", intro=True, extra=None):
    p = pieces.Piece(id=pid, channel="sglearning", kind="short", publish_day=day)
    p.status = "posted"; p.ids = {"ig_reel_id": ig, **({"intro": {"ok": 1}} if intro else {}), **(extra or {})}
    pieces.save(p, root); return p


def _metrics(root, rows):
    (root / "logs").mkdir(exist_ok=True)
    (root / "logs" / "diagnosis.json").write_text(json.dumps({"rows": rows}))


GOOD = {"ig_views": 900, "ig_skip_rate": 30, "ig_watch_s": 25}


class FakeMeta:
    def __init__(self, currency="INR"):
        self.calls, self.currency, self.n = [], currency, 0

    def __call__(self, method, path, token, params=None):
        self.calls.append((method, path, params))
        if method == "GET" and "insights" in path:
            return {"data": [{"spend": "349.5", "reach": "4000"}]}
        if method == "GET":
            return {"currency": self.currency}
        self.n += 1
        return {"id": f"id{self.n}"}


def test_the_gate_picks_the_best_reel_with_the_intro(tmp_path):
    _piece(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7))
    _piece(tmp_path, "2026-11-07-arthvan-short", date(2026, 11, 7), ig="r2", extra={})
    _piece(tmp_path, "2026-11-06-sglearning-short", date(2026, 11, 6), ig="r3", intro=False)          # no intro: never boosted
    _piece(tmp_path, "2026-11-05-sglearning-short", date(2026, 11, 5), ig="r4", extra={"ig_reposted_from": {"x": 1}})   # stale numbers
    _metrics(tmp_path, [{"id": "2026-11-07-sglearning-short", **GOOD},
                        {"id": "2026-11-07-arthvan-short", "ig_views": 900, "ig_skip_rate": 65, "ig_watch_s": 30},      # skipped too often
                        {"id": "2026-11-06-sglearning-short", **GOOD}, {"id": "2026-11-05-sglearning-short", **GOOD}])
    got = [p.id for _s, p, _r in metrics_candidates(tmp_path)]
    assert got == ["2026-11-07-sglearning-short"]


def metrics_candidates(root):
    return metaboost.candidates(root, {**CFG, "gate": {**CFG["gate"], "intro_required": True}}, NOW)


def test_probe_mode_creates_everything_paused_and_spends_nothing(tmp_path):
    _piece(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7)); _metrics(tmp_path, [{"id": "2026-11-07-sglearning-short", **GOOD}])
    meta, notes = FakeMeta(), []
    out = metaboost.run(tmp_path, NOW, ENV, notes.append, dict(CFG, mode="probe"), meta)
    assert out == "probe: 2026-11-07-sglearning-short"
    posts = [c for c in meta.calls if c[0] == "POST"]
    assert [c[1].split("/")[-1] for c in posts] == ["campaigns", "adsets", "adcreatives", "ads"]
    assert all(c[2].get("status", "PAUSED") == "PAUSED" for c in posts)
    assert posts[1][2]["lifetime_budget"] == 35000 and "daily_budget" not in posts[1][2] and posts[2][2]["source_instagram_media_id"] == "r1"
    assert "PAUSED" in notes[0]
    assert metaboost.spent(metaboost._state(tmp_path), date(2026, 11, 1)) == 0               # a probe costs nothing


def test_live_mode_switches_the_three_objects_on_and_one_boost_a_day(tmp_path):
    _piece(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7)); _metrics(tmp_path, [{"id": "2026-11-07-sglearning-short", **GOOD}])
    meta = FakeMeta()
    assert metaboost.run(tmp_path, NOW, ENV, lambda t: None, dict(CFG, mode="live"), meta) == "live: 2026-11-07-sglearning-short"
    assert len([c for c in meta.calls if c[0] == "POST" and (c[2] or {}).get("status") == "ACTIVE"]) == 3
    assert metaboost.run(tmp_path, NOW, ENV, lambda t: None, dict(CFG, mode="live"), meta).startswith("no boost: today's boost")


def test_caps_use_meta_spend_and_stop_a_boost_that_would_pass_them(tmp_path):
    live = lambda d, spend=None: {"day": f"2026-11-0{d}", "piece": f"p{d}", "mode": "live", "planned": 350, "spend": spend}
    state = {"boosts": [live(d) for d in range(3, 9)]}                    # 6 x 350 planned = 2100 in the window; one more fits (2450)
    assert metaboost.room(dict(CFG), state, date(2026, 11, 9)) is None
    state["boosts"][-1] = live(8, 420.0)                                   # Meta says the last one really cost 420: 2170 + 350 > 2500
    assert "7-day cap" in metaboost.room(dict(CFG), state, date(2026, 11, 9))
    probe = {"day": "2026-11-09", "piece": "x", "mode": "probe", "planned": 350}
    assert metaboost.spent({"boosts": [probe]}, date(2026, 11, 1)) == 0    # a probe is never counted as spend


def test_a_wrong_currency_or_missing_secrets_create_nothing(tmp_path):
    _piece(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7)); _metrics(tmp_path, [{"id": "2026-11-07-sglearning-short", **GOOD}])
    meta, notes = FakeMeta("USD"), []
    assert metaboost.run(tmp_path, NOW, ENV, notes.append, dict(CFG), meta).startswith("failed:")
    assert not [c for c in meta.calls if c[0] == "POST"] and "USD" in notes[0]
    assert metaboost.run(tmp_path, NOW, {}, lambda t: None, dict(CFG), FakeMeta()).startswith("skipped:")
    assert metaboost.run(tmp_path, NOW, ENV, lambda t: None, dict(CFG, enabled=False), FakeMeta()) == "off"


def test_the_founders_pause_pauses_live_boosts(tmp_path, monkeypatch):
    monkeypatch.setattr(metaboost.telegram, "paused", lambda root=None: True)
    metaboost._save(tmp_path, {"boosts": [{"day": "2026-11-07", "piece": "p", "mode": "live", "ids": {"campaign": "c", "adset": "s", "ad": "a"}, "planned": 350}]})
    meta = FakeMeta()
    assert metaboost.run(tmp_path, NOW, ENV, lambda t: None, dict(CFG), meta) == "paused by the founder"
    assert [c[1] for c in meta.calls] == ["/a", "/s", "/c"] and all(c[2] == {"status": "PAUSED"} for c in meta.calls)


def test_the_first_run_is_a_probe_on_a_350_rupee_lifetime_budget_for_one_day(tmp_path):
    # founder, 31 Dec 2026: probe first so the ad is created paused; one Rs 350 lifetime budget, not a daily one
    assert CFG["mode"] == "probe" and CFG["lifetime_budget"] == 350 and CFG["days"] == 1 and "daily_budget" not in CFG
    _piece(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7)); _metrics(tmp_path, [{"id": "2026-11-07-sglearning-short", **GOOD}])
    meta = FakeMeta()
    assert metaboost.run(tmp_path, NOW, ENV, lambda t: None, CFG, meta).startswith("probe:")
    adset = next(p for m, path, p in meta.calls if m == "POST" and path.endswith("/adsets"))
    start, end = (datetime.fromisoformat(adset[k]) for k in ("start_time", "end_time"))
    assert adset["lifetime_budget"] == 35000 and end - start == timedelta(days=1) and adset["status"] == "PAUSED"
    assert not any(m == "POST" and p.get("status") == "ACTIVE" for m, path, p in meta.calls)       # nothing switched on
    assert metaboost._state(tmp_path)["boosts"][0]["planned"] == 350


def test_check_only_reads_and_never_prints_the_token():
    # founder, 31 Dec 2026: a read-only check of the ad account, the Page and the Instagram account
    env = {"META_ACCESS_TOKEN": "SECRET-TOKEN-123", "META_AD_ACCOUNT_ID": "42", "META_PAGE_ID": "p9", "IG_USER_ID": "ig7"}
    seen = []
    def fake(method, path, token, params=None):
        seen.append((method, path))
        return {"/act_42": {"name": "SG ads", "currency": "INR", "account_status": 1}, "/p9": {"name": "SG Page"}, "/ig7": {"username": "sg"}}[path]
    ok, lines = metaboost.check(env, fake)
    assert ok and [m for m, _ in seen] == ["GET", "GET", "GET"] and [p for _, p in seen] == ["/act_42", "/p9", "/ig7"]
    assert "SG ads" in lines[0] and "SG Page" in lines[1] and "sg" in lines[2]
    def failing(method, path, token, params=None):
        raise metaboost.BoostError("HTTP 400: bad token SECRET-TOKEN-123")
    ok, lines = metaboost.check(env, failing)
    assert not ok and all("cannot read" in l and "SECRET-TOKEN-123" not in l for l in lines)


def test_check_says_which_key_is_missing():
    ok, lines = metaboost.check({"META_ACCESS_TOKEN": "t"}, lambda *a, **k: {})
    assert not ok and any("META_AD_ACCOUNT_ID" in l for l in lines) and any("META_PAGE_ID" in l for l in lines)
    assert metaboost.check({}, lambda *a, **k: {}) == (False, ["META_ACCESS_TOKEN: not set in the repo secrets"])


def test_ads_report_lists_recent_ads_with_their_results_and_only_reads():
    env = {"META_ACCESS_TOKEN": "TOKEN-XYZ", "META_AD_ACCOUNT_ID": "42"}
    seen = []
    def fake(method, path, token, params=None):
        seen.append(method)
        new = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return {"data": [
            {"name": "Noah", "effective_status": "ACTIVE", "created_time": new,
             "insights": {"data": [{"spend": "120", "impressions": "9000", "reach": "7000",
                                    "actions": [{"action_type": "ig_profile_visit", "value": "40"}],
                                    "cost_per_action_type": [{"action_type": "ig_profile_visit", "value": "3"}]}]}},
            {"name": "old", "effective_status": "PAUSED", "created_time": "2026-01-01T00:00:00+0000"}]}
    out = metaboost.ads_report(env, fake)
    assert seen == ["GET"] and "Noah" in out and "Rs 120" in out and "ig_profile_visit 40 (Rs 3 each)" in out
    assert "old" not in out and "TOKEN-XYZ" not in out


def test_the_daily_pick_uses_todays_instagram_numbers_and_no_longer_needs_the_intro(tmp_path):
    cfg = json.loads((Path(__file__).resolve().parent.parent / "content" / "meta-boost.json").read_text())
    assert cfg["gate"]["intro_required"] is False and cfg["lifetime_budget"] == 350 and cfg["days"] == 1
    a = _piece(tmp_path, "2026-11-06-arthvan-short", date(2026, 11, 6), ig="weak", intro=False)
    b = _piece(tmp_path, "2026-11-06-sglearning-short", date(2026, 11, 6), ig="strong", intro=False)
    nums = {"weak": {"ig_views": 400, "ig_skip_rate": 58, "ig_watch_s": 8.5}, "strong": {"ig_views": 300, "ig_skip_rate": 40, "ig_watch_s": 11}}
    now = metaboost._posted_at(b) + timedelta(hours=14)
    got = metaboost.candidates(tmp_path, cfg, now, live=lambda mid: nums[mid])
    assert [p.id for _s, p, _r in got] == ["2026-11-06-sglearning-short", "2026-11-06-arthvan-short"]
    nums["strong"]["ig_skip_rate"] = 75                                  # a weak Reel is never boosted
    assert [p.id for _s, p, _r in metaboost.candidates(tmp_path, cfg, now, live=lambda mid: nums[mid])] == ["2026-11-06-arthvan-short"]
