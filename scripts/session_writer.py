"""Claude writes the scripts in a session on the founder's plan, not through the paid API (founder, 15 Dec 2026: 'Set up option 1, you
write the scripts'). The engine takes inbox/scripts/<piece id>.json first (engine.pipeline._session_script). Steps: docs/session-writer.md.

  python scripts/session_writer.py list            videos of the next 3 days that still need a script
  python scripts/session_writer.py prompt <id>     the exact brief the engine would send the API (system rules + facts + topic)
  python scripts/session_writer.py check <id>      the engine's own checks on inbox/scripts/<id>.json (lint and sourced numbers)
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import lint, pieces, pipeline, writer  # noqa: E402

NEEDS = {"planned", "researched", "rejected", "failed-write", "failed-research", "writing"}


def _piece(pid: str):
    p = pieces.load(pid, ROOT)
    if p is None:
        raise SystemExit(f"{pid}: no piece yet (the engine has not started it); wait for the next build")
    return p


def needing(today: date | None = None, days: int = 3) -> list:
    today = today or date.today()
    out = []
    for p in pieces.list_all(ROOT):
        if not p.publish_day or not (today <= p.publish_day <= today + timedelta(days=days)) or p.id != f"{p.publish_day}-{p.channel}-{p.kind}":
            continue
        has_file = (ROOT / "inbox" / "scripts" / f"{p.id}.json").exists()
        if (p.status in NEEDS or (p.status.startswith("failed-") and not (p.script and p.status in pipeline.RESUMABLE))) and not (has_file and p.ids.get("session_script") is None):
            out.append(p)
    return out


def main(argv: list) -> int:
    cmd = argv[1] if len(argv) > 1 else "list"
    if cmd == "list":
        for p in needing():
            print(f"{p.id}  {p.status}  facts={len(p.facts)}  {str((p.topic or {}).get('title') or '')[:70]}")
        return 0
    pid = argv[2]
    p = _piece(pid)
    d = pipeline.real_deps(ROOT)
    if cmd == "prompt":
        sheet = {"facts": p.facts, "summary": (p.topic or {}).get("summary", "")}
        params = writer.claude_params(p, sheet, d.library, d.hashtags)
        print("=== SYSTEM ===\n" + params["system"][0]["text"])
        print("\n=== USER ===\n" + json.dumps(params["messages"][0]["content"], ensure_ascii=False) if not isinstance(params["messages"][0]["content"], str)
              else "\n=== USER ===\n" + params["messages"][0]["content"])
        return 0
    if cmd == "check":
        got = json.loads((ROOT / "inbox" / "scripts" / f"{pid}.json").read_text())
        p.script, p.facts = got["script"], got.get("facts") or p.facts
        _used, prior = pipeline._used(ROOT)
        mine = lint.script_text(pieces.load(pid, ROOT)) if pieces.load(pid, ROOT).script else None
        prior = [x for x in prior if x != mine]
        reasons = d.lint(p, prior)
        unmatched = d.claims_check(p)
        if unmatched:
            reasons.append("numbers without a source: " + ", ".join(f"{n:g}" for n in unmatched))
        words = sum(len(str(s.get("vo", "")).split()) for s in p.script.get("scenes", []))
        print(f"{pid}: {len(p.script.get('scenes', []))} scenes, {words} words")
        print("PASS" if not reasons else "FAIL: " + "; ".join(reasons))
        return 0 if not reasons else 1
    raise SystemExit(__doc__)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
