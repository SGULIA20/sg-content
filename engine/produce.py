"""Fill the buffer: make the pieces the calendar needs, in order, within the day's budgets, then tell the founder (spec §3, §7).

python -m engine.produce [--max 3] [--dry-run] [--only sglearning:short,arthvan:long] [--long-minutes 3] [--date YYYY-MM-DD]
Exit 0 also when a budget stopped the run early (that is normal); exit 1 only on an unexpected exception.
"""
import argparse
import json
import os
import sys
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import buffer, digest, gitsync, pieces, pipeline, secrets, slots, telegram
from .config import ROOT

MAX_DEFAULT = 3
RESEARCH_HORIZON_DAYS = 7        # 3 Nov 2026 (cost): a piece with no script is researched only when due within 7 days (founder: keep the buffer)


def _waits_for_its_turn(root: Path, day, channel: str, kind: str, today: date) -> bool:
    """3 Nov 2026 (cost): a piece with no script yet is researched and written only when it is due within RESEARCH_HORIZON_DAYS.
    A piece that already has its script keeps moving, so nothing half-made is left behind."""
    if (day - today).days <= RESEARCH_HORIZON_DAYS:
        return False
    piece = pieces.load(slots.piece_id(day, channel, kind), root)
    return not (piece and piece.script)


PLAN_WAIT_UNTIL_IST = (16, 0)    # 11:30 Lagos: if the day's plan has still not come by then, yesterday's is better than no video


def _waits_for_todays_plan(root: Path, now_utc: datetime) -> bool:
    """founder, 27 Nov 2026: topics are searched for the same day ("deep search before making reels", "max 1 days advance"), and the
    morning review's lessons must reach the next video. So no NEW video is started on yesterday's plan: the run waits for today's
    (the studio job starts the planner each morning after the review). A started video keeps moving."""
    try:
        made = datetime.fromisoformat(json.loads((Path(root) / "content" / "weekly-plan.json").read_text())["generated"])
    except (OSError, ValueError, KeyError):
        return False                                                  # no plan at all: nothing to wait for
    local = slots.ist(now_utc)
    return slots.ist(made).date() != local.date() and (local.hour, local.minute) < PLAN_WAIT_UNTIL_IST


def _log_run(root: Path, record: dict) -> None:
    path = Path(root) / "logs" / "runs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


FALLBACK_HOURS = 3           # a pack still waiting for clips this close to its slot is rendered the automatic way
PACK_STATUSES = ("awaiting-clips", "awaiting-confirm")


def _nothing_to_do(root: Path, day, channel: str, kind: str) -> bool:
    """A video that is finished, or waits for the founder's intro (the Studio poll sweeps those): it must not use up one of the run's
    places. Until 1 Dec 2026 the run took the first `max` entries of the plan and then skipped these, so with four such videos at the
    head of the plan four runs in a row made nothing and Wednesday's long sat voiced for 18 hours."""
    piece = pieces.load(slots.piece_id(day, channel, kind), root)
    return bool(piece and (piece.status in buffer.DONE or piece.status == "intro-wait"))


def _waits_for_script_ok(root: Path, day, channel: str, kind: str) -> bool:
    """A new-style long video that is written and waits for the founder's yes on its script (pipeline.script_wait)."""
    if kind != "long":
        return False
    piece = pieces.load(slots.piece_id(day, channel, kind), root)
    return bool(piece and piece.script and piece.status == "written" and pipeline.script_wait(piece))


def _waits_for_clips(root: Path, day, channel: str, kind: str) -> bool:
    """A new-style Short that is written and voiced and waits for the founder's moving clips (pipeline.clips_wait): nothing is to be
    done for it until they come or the wait ends, so it must not use up one of the run's places (1 Dec 2026; the same fault as the
    pieces waiting for an intro, which once kept the long videos from being started)."""
    if kind != "short":
        return False
    piece = pieces.load(slots.piece_id(day, channel, kind), root)
    return bool(piece and piece.script and piece.status == "voiced" and pipeline.clips_wait(piece))


def run(root: Path = ROOT, today: date | None = None, max_pieces: int = MAX_DEFAULT, dry_run: bool = False, only: set | None = None,
        long_minutes: int | None = None, deps: pipeline.Deps | None = None, notify=telegram.send, mode: str = "auto",
        now_utc: datetime | None = None, teaser_cards=None) -> int:
    now_utc = now_utc or datetime.now(timezone.utc)
    today = today or slots.ist(now_utc).date()
    if telegram.paused(root):
        print("paused: nothing made", flush=True)
        return 0
    deps = deps or pipeline.real_deps(root)
    plan = buffer.needed(root, today)
    # 27 Nov 2026: a video sent back to be put together again (the founder's moving clips placed into the 3 Dec Short) sat untouched
    # because its day was beyond the one-day lead. A video that already has its script and is part-way through keeps moving, whatever its day.
    started = []
    for p in pieces.list_all(root):
        slot = (p.publish_day, p.channel, p.kind)
        if (p.publish_day and p.publish_day > today and p.script and p.status in pipeline.RESUMABLE and p.status != "intro-wait"
                and p.id == slots.piece_id(*slot) and slot not in plan):
            started.append(slot)
    # after what is due today and tomorrow, before the rest: they only need finishing, but never ahead of today's own videos
    plan = [x for x in plan if (x[0] - today).days <= 1] + started + [x for x in plan if (x[0] - today).days > 1]
    if only:
        plan = [(d, c, k) for d, c, k in plan if f"{c}:{k}" in only]
    made, stopped, ok = [], "", True
    try:
        from . import intro
        # the intro sweep runs only in the Studio poll (studio.yml): a produce run sweeping at the same time uploaded pieces twice (5 Nov 2026)
        for pid in intro.ask_scheduled(root, notify, now_utc):            # already-scheduled pieces get asked, 3 days ahead (4 Nov 2026)
            made.append((pid, "intro asked"))
        plan_stale = _waits_for_todays_plan(root, now_utc)
        plan = [(d, c, k) for d, c, k in plan if not _waits_for_its_turn(root, d, c, k, today)]    # before the slice: far longs come first in the plan
        plan = [(d, c, k) for d, c, k in plan if not _nothing_to_do(root, d, c, k)]               # 1 Dec 2026: four runs in a row made nothing
        plan = [(d, c, k) for d, c, k in plan if not _waits_for_clips(root, d, c, k)]
        plan = [(d, c, k) for d, c, k in plan if not _waits_for_script_ok(root, d, c, k)]         # a long whose script waits for his yes takes no place either             # a voiced Short waiting for his clips takes no place in the run
        for day, channel, kind in plan[:max_pieces]:
            pid = slots.piece_id(day, channel, kind)
            piece = pieces.load(pid, root) or pieces.Piece(id=pid, channel=channel, kind=kind, publish_day=day)
            if piece.status in buffer.DONE or piece.status == "intro-wait":      # a waiting piece was swept above
                continue
            if piece.status == "held":                                             # 8 Dec 2026: a weak audit holds the video for the founder; it is
                print(f"{pid}: held after a weak audit, waits for the founder", flush=True)      # never remade or uploaded by a later run
                continue
            if not piece.script and plan_stale:
                print(f"{pid}: waits for today's topic plan", flush=True)
                continue
            if piece.status in PACK_STATUSES:
                deadline = slots.publish_at(channel, kind, day) - timedelta(hours=FALLBACK_HOURS)
                if mode == "pack" or now_utc < deadline:
                    continue                                               # the founder's clips may still come
                pieces.transition(piece, "written", f"pack cancelled: no clips {FALLBACK_HOURS} h before the slot; rendered the automatic way")
                notify(f"{pid}: pack cancelled, rendering the automatic version instead")
            if not (piece.script and piece.status in pipeline.RESUMABLE) and piece.status != pipeline.PARKED_WRITE:
                piece.status = "planned"                                   # a parked piece keeps its script and resumes
                # 27 Oct 2026: a piece whose draft is cooking in Claude's batch lane stays "writing", or the run re-picks the topic,
                # redoes the research and never collects the draft (the 2 Nov Shorts sat a day like that)
            if kind == "long" and long_minutes:
                pipeline.LONG_TARGET_MINUTES[channel] = long_minutes
            print(f"making {pid}", flush=True)
            try:
                piece = pipeline.make(piece, deps, root, dry_run=dry_run, pack_mode=(mode == "pack"))
            except Exception as e:                          # one piece's surprise never stops the others (21 Oct crash)
                ok = False
                traceback.print_exc()
                reason = f"crashed: {type(e).__name__}: {secrets.scrub(str(e))[:200]}"
                pieces.save(pieces.transition(piece, "failed-crash", reason), root)
                made.append((pid, reason))
                gitsync.safe_commit(root, f"produce: {pid} failed-crash")
                continue
            made.append((pid, piece.status))
            gitsync.safe_commit(root, f"produce: {pid} {piece.status}")
            print(f"  -> {piece.status}" + (f": {piece.reasons[-1]}" if piece.reasons else ""), flush=True)
            if piece.status in ("failed-voice", "failed-art"):
                stopped = piece.status
                break
    except Exception as e:                                  # anything unexpected: log it, report it, exit 1
        ok = False
        traceback.print_exc()
        made.append(("run", f"crashed: {type(e).__name__}: {str(e)[:200]}"))
    if not dry_run and teaser_cards is not None:
        try:                                                # the Instagram Story card for each made long video (founder, 30 Oct 2026)
            if teaser_cards(root):
                gitsync.safe_commit(root, "produce: long-video Story cards")
        except Exception as e:
            print(f"teaser cards: {e}", flush=True)
    if not dry_run and teaser_cards is not None:
        try:                                                # the spoken Story trailer of an uploaded long that has none (2 Dec 2026)
            if pipeline.backfill_trailers(root, deps, now_utc):
                gitsync.safe_commit(root, "produce: long-video Story trailers")
        except Exception as e:
            print(f"story trailers: {e}", flush=True)
    _log_run(root, {"day": today.isoformat(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ok": ok,
                    "dry_run": dry_run, "made": made, "stopped": stopped})
    text = digest.run_summary(root, today)
    pend = []
    try:
        from . import intro as _intro
        if (pend := _intro.pending_lines(root, now_utc)):
            text += "\n" + "\n".join(pend)
    except Exception as e:
        print(f"pending clips line: {e}", flush=True)
    if out_of_credit(root, made):
        text = CREDIT_ALERT + "\n\n" + text
    if not dry_run:
        try:                                                # founder, 1 Jan 2027: a credit warning of its own, before it runs out, once a day
            from . import creditalert
            if creditalert.check(root, notify):
                gitsync.safe_commit(root, "produce: credit alert sent")
        except Exception as e:
            print(f"credit alert: {e}", flush=True)
    if stopped:
        text += f"\nStopped for today: {stopped}. It carries on at the next run."
    alerts = digest.alerts(root, today)
    if alerts:
        text += "\nALERTS:\n" + "\n".join("  ! " + a for a in alerts)
    if not ok:
        text += "\nCRASHED (the other pieces carried on): " + "; ".join(f"{a} {b}" for a, b in made if str(b).startswith("crashed"))
    if not dry_run or os.environ.get("NOTIFY_DRY_RUN") == "1":
        # 24 Nov 2026: this summary went out on every one of the day's five to ten runs, even when a run made nothing. It is sent when
        # something happened in this run or the day's picture changed; a run with nothing new is silent.
        from . import once
        what = [sorted(str(x) for x in made), stopped, alerts]
        if made or stopped or not ok:                                # this run did something: told, unless an earlier run today said exactly this
            send = once.fresh(f"produce:{today.isoformat()}", what, root=root)
        else:                                                        # an idle run: only a new alert or a newly waiting clip is worth a message
            send = bool(alerts or pend) and once.fresh(f"produce-idle:{today.isoformat()}", [alerts, pend], root=root)
        if send:
            notify(text)
    print(text, flush=True)
    return 0 if ok else 1


CREDIT_ALERT = ("🚨 Gemini credit has run out: no new videos can be made until it is topped up "
                "(aistudio.google.com → your project → Billing). Posting from the ready stock carries on.")
CREDIT_SIGNS = ("prepayment credits are depleted", "(402)", "billing account", "insufficient balance")


def out_of_credit(root: Path, made: list) -> bool:
    """True when this run failed because Gemini's prepaid balance is empty (23 Oct 2026: it showed only as failed research)."""
    texts = [str(b) for _a, b in made]
    for pid, _status in made:
        try:
            texts += pieces.load(pid, root=root).reasons[-1:]
        except Exception:
            pass
    return any(sign in t.lower() for t in texts for sign in CREDIT_SIGNS)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max", type=int, default=MAX_DEFAULT)
    ap.add_argument("--dry-run", action="store_true", help="stop before upload; files stay in out/")
    ap.add_argument("--only", help="comma list of channel:kind to make, e.g. sglearning:short,arthvan:long")
    ap.add_argument("--long-minutes", type=int, help="override the long video target (for a quick test render)")
    ap.add_argument("--date", help="IST date YYYY-MM-DD (default today)")
    ap.add_argument("--mode", choices=["auto", "pack"], default="auto", help="pack = write the script and send the Gemini prompt pack, no render")
    a = ap.parse_args(argv)
    telegram.poll_commands(status_fn=lambda: digest.status_line(ROOT))
    from . import teaser
    return run(ROOT, date.fromisoformat(a.date) if a.date else None, a.max, a.dry_run,
               set(a.only.split(",")) if a.only else None, a.long_minutes, mode=a.mode, teaser_cards=teaser.backfill)


if __name__ == "__main__":
    sys.exit(main())
