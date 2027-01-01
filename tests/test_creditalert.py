import json
from datetime import date, datetime, timezone
from pathlib import Path

from engine import creditalert, pieces

NOW = datetime(2027, 1, 5, 12, 0, tzinfo=timezone.utc)


def _setup(tmp_path, gemini_inr=None, claude_usd=None, claude_spend=None):
    content = tmp_path / "content"; content.mkdir()
    (content / "gemini-credit.json").write_text(json.dumps({"topups": [{"day": "2027-01-01", "inr": gemini_inr}]}))
    (content / "anthropic-credit.json").write_text(json.dumps({"topups": [{"day": "2027-01-01", "usd": claude_usd}]}))
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "claude-spend.json").write_text(json.dumps(claude_spend or {}))
    return content


def test_a_missing_top_up_amount_is_asked_for_once_a_day(tmp_path):
    content = _setup(tmp_path, gemini_inr=None, claude_usd=50)
    sent = []
    creditalert.check(tmp_path, sent.append, NOW, content)
    creditalert.check(tmp_path, sent.append, NOW, content)
    assert len(sent) == 1 and "Gemini" in sent[0] and "not recorded" in sent[0]


def test_claude_credit_low_warns_before_it_runs_out(tmp_path):
    spend = {d: {"usd": 4.0, "requests": 5} for d in ("2027-01-02", "2027-01-03", "2027-01-04")}
    content = _setup(tmp_path, gemini_inr=100000, claude_usd=20, claude_spend=spend)    # $8 left at $4 a day: 2 days
    w = creditalert.warnings(NOW.date(), NOW, tmp_path, content)
    assert "claude" in w and "running low" in w["claude"] and "$8" in w["claude"]


def test_a_credit_error_in_a_fresh_piece_says_it_has_run_out(tmp_path):
    content = _setup(tmp_path, gemini_inr=100000, claude_usd=100)
    p = pieces.Piece(id="2027-01-05-arthvan-long", channel="arthvan", kind="long", publish_day=date(2027, 1, 5))
    p.reasons = ["voice synthesis failed (402): Your prepayment credits are depleted."]
    pieces.save(p, tmp_path)
    w = creditalert.warnings(NOW.date(), datetime.now(timezone.utc), tmp_path, content)
    assert "RUN OUT" in w["gemini"] and "claude" not in w


def test_a_credit_recorded_as_empty_on_purpose_is_not_nagged_about(tmp_path):
    content = _setup(tmp_path, gemini_inr=100000, claude_usd=0)
    assert "claude" not in creditalert.warnings(NOW.date(), NOW, tmp_path, content)
