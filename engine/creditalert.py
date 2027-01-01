"""Credit alert (founder, 1 Jan 2027: 'Yes add the credit alert', after the Anthropic and the Gemini credit both ran out on the same day and
every build stopped). Neither Google nor Anthropic lets the pipeline read the real balance, so:

- Gemini: the estimate of engine/credit.py (counts down from the newest top-up in content/gemini-credit.json).
- Claude: the same idea for the API key: content/anthropic-credit.json top-ups (USD) minus what logs/claude-spend*.json recorded since.
- Either: a credit error in any piece touched in the last day means it has already run out.

A warning goes to Telegram on its own (not buried in the 9 pm card), at most once a day per provider, when the credit is estimated to last
less than WARN_DAYS, when it has run out, or when a top-up amount is missing so no countdown is possible."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import credit, pieces
from .config import CONTENT_DIR, ROOT

WARN_DAYS = 3
RATE_DAYS = 3
STATE = "logs/credit-alert.json"
GEMINI_SIGNS = ("prepayment credits are depleted", "insufficient balance")
CLAUDE_SIGNS = ("credit balance is too low",)
WHERE = {"gemini": "aistudio.google.com → your project → Billing", "claude": "console.anthropic.com → Billing"}
NAME = {"gemini": "Gemini (voice, pictures, backup writer)", "claude": "Claude API (writer, planner)"}


def _read(path: Path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def claude_estimate(today: date, root: Path = ROOT, content: Path = CONTENT_DIR) -> dict | None:
    tops = [t for t in _read(Path(content) / "anthropic-credit.json", {}).get("topups", []) if t.get("day")]
    if not tops:
        return None
    last = tops[-1]
    since = date.fromisoformat(last["day"])
    days = {}
    for f in Path(root, "logs").glob("claude-spend*.json"):
        for d, v in _read(f, {}).items():
            days[d] = days.get(d, 0.0) + float((v or {}).get("usd", 0))
    spent = sum(v for d, v in days.items() if since.isoformat() <= d <= today.isoformat())
    per_day = sum(days.get((today - timedelta(days=k)).isoformat(), 0.0) for k in range(1, RATE_DAYS + 1)) / RATE_DAYS
    out = {"loaded": last.get("usd"), "since": since, "spent": round(spent, 2), "per_day": round(per_day, 2)}
    if out["loaded"] is not None:
        out["left"] = round(out["loaded"] - spent, 2)
        out["days"] = (out["left"] / per_day) if per_day else None
    return out


def ran_out(root: Path, now: datetime, signs: tuple, since: date | None = None) -> str:
    """The id of a piece whose newest reason, written in the last day and after the newest top-up, is a credit error; '' if none."""
    cutoff = now - timedelta(days=1)
    for p in pieces.list_all(root):
        try:
            changed = datetime.fromtimestamp(Path(root, "pieces", f"{p.id}.json").stat().st_mtime, timezone.utc)
        except OSError:
            continue
        if changed < cutoff or (since and changed.date() < since):
            continue
        last = (p.reasons or [""])[-1].lower()
        if any(s in last for s in signs):
            return p.id
    return ""


def warnings(today: date, now: datetime, root: Path = ROOT, content: Path = CONTENT_DIR) -> dict:
    """{provider: message} for every credit that needs the founder now."""
    out = {}
    for key, est, unit, signs in (("gemini", credit.estimate(today, root, content), "₹", GEMINI_SIGNS),
                                  ("claude", claude_estimate(today, root, content), "$", CLAUDE_SIGNS)):
        if est and est["loaded"] == 0:            # recorded as empty on purpose (Claude on 31 Dec): Gemini writes instead; no daily nag
            continue
        since = est["since"] if est else None
        if (pid := ran_out(root, now, signs, since)):
            out[key] = f"🚨 {NAME[key]} credit has RUN OUT ({pid} failed on it). New videos stop until it is topped up: {WHERE[key]}."
        elif est is None or est["loaded"] is None:
            out[key] = (f"💳 {NAME[key]}: the last top-up amount is not recorded, so I cannot warn you before it runs out. "
                        f"Tell Claude the amount you added.")
        elif est["left"] <= 0 or (est.get("days") is not None and est["days"] < WARN_DAYS):
            left = max(est["left"], 0)
            when = f", about {est['days']:.1f} days at {unit}{est['per_day']} a day" if est.get("days") is not None and est["days"] > 0 else ""
            out[key] = f"🔴 {NAME[key]} credit running low (estimate): about {unit}{left} left{when}. Top up soon: {WHERE[key]}."
    return out


def check(root: Path = ROOT, notify=None, now: datetime | None = None, content: Path = CONTENT_DIR) -> list:
    """Send each provider's warning at most once a day. Returns the messages sent."""
    now = now or datetime.now(timezone.utc)
    today = now.date()
    state_path = Path(root, STATE)
    state = _read(state_path, {})
    sent = []
    for key, msg in warnings(today, now, root, content).items():
        kind = msg.split(" ", 1)[0]
        if state.get(key) == f"{today.isoformat()} {kind}":
            continue
        if notify:
            notify(msg)
        state[key] = f"{today.isoformat()} {kind}"
        sent.append(msg)
    if sent:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=1))
    return sent
