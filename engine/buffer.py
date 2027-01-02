"""What the buffer still needs: Shorts seven days ahead, longs a little further, longs first (spec §3 buffer rule)."""
from datetime import date, timedelta
from pathlib import Path

from . import pieces, slots
from . import config
from .config import CHANNELS, ROOT

DONE = {"uploaded", "posted"}
# founder, 24 Nov 2026: "no need to reserve 7 days ... lets make it for 2 days so that trending topics can be presented immediately to users
# for SG learning channel". Days counted from today: 3 = today, tomorrow and the day after. A long needs his clip and thumbnail and most of
# a day's voice quota, so it is made four days ahead. Channels not named keep the seven-day buffer.
# founder, 28 Nov 2026 (the morning the same-day long was still unwritten at 09:40 WAT): "keep at least 2 day stock for everything
# short/long so in case of any problem uploading will not stop for both channels". Days counted from today: 3 = today and the next
# two days, for Shorts and longs alike. Replaces "max 1 days advance and long videos no advance" of 27 Nov.
# founder, 1 Jan 2027 ('Do 5 only', on keeping a reserve of at least 3 finished Shorts and 1 finished long per channel, after a broken
# test stopped every build for a day and nothing was in stock): Shorts 4 = today and the next three; longs 5 holds today's long and the next one.
HORIZON = {"sglearning": {"short": 7, "long": 7}, "arthvan": {"short": 7, "long": 7}}   # founder, 2 Jan 2027: "raise reserve to 7 days" (was Shorts 4, longs 5: "Do 5 only", 1 Jan)


def long_for_short(channel: str, day: date) -> str:
    """The long whose scenes a mythology Short is cut from: the most recent long publish day strictly before the Short's day."""
    for back in range(1, 15):
        if slots.is_long_day(channel, day - timedelta(days=back)):
            return slots.piece_id(day - timedelta(days=back), channel, "long")
    raise ValueError(f"no long in the 14 days before {day}")


def long_before(channel: str, day: date):
    """The long that went out the day before this Short, or None (founder, 28 Nov 2026: one Short is made from each long, the day
    after it: Learning with SG on Tuesday, Thursday and Saturday, SG-MYTH-WORLD on Wednesday, Friday and Sunday)."""
    prev = day - timedelta(days=1)
    return slots.piece_id(prev, channel, "long") if slots.is_long_day(channel, prev) else None


def next_long_for_short(channel: str, day: date) -> str:
    """The long published after the Short's day (used as a teaser source when the previous long does not exist yet, e.g. launch week)."""
    for ahead in range(1, 15):
        if slots.is_long_day(channel, day + timedelta(days=ahead)):
            return slots.piece_id(day + timedelta(days=ahead), channel, "long")
    raise ValueError(f"no long in the 14 days after {day}")


SHORT_CLIPS = 6               # clips asked for each Short (decisions: Shorts get 6 clips)
CLIPS_AHEAD_DAYS = 7          # founder, 17 Dec 2026: 'Yes change engine, build all with clips now'


def clips_in(root: Path, pid: str) -> int:
    """How many of the founder's raw clips (inbox/scenes/<id>/clipN.mp4) are in for a piece."""
    d = Path(root) / "inbox" / "scenes" / pid
    return sum(1 for f in d.glob("clip*.mp4") if f.stat().st_size > 50_000) if d.is_dir() else 0


def clip_ready_shorts(root: Path = ROOT, today_ist: date | None = None, days: int = CLIPS_AHEAD_DAYS) -> list:
    """[(publish_day, channel, "short")] beyond the usual Short horizon whose clips are all in: built now, not on the day before
    (founder, 17 Dec 2026: 'You already received clips then why can't we schedule'). Within the horizon they are in needed() anyway."""
    today_ist = today_ist or date.today()
    done = {p.id for p in pieces.list_all(root) if p.status in DONE}
    out = []
    for ch in CHANNELS:
        for day in slots.publish_dates(ch, "short", today_ist, days):
            pid = slots.piece_id(day, ch, "short")
            if pid not in done and clips_in(root, pid) >= SHORT_CLIPS:
                out.append((day, ch, "short"))
    return sorted(out)


def needed(root: Path = ROOT, today_ist: date | None = None, horizon_short: int = 7, horizon_long: int = 14) -> list:   # 7 Shorts and ~4 longs per channel ahead (founder, 22 Oct 2026)
    """[(publish_day, channel, kind)] not yet uploaded, longs first (by date), then Shorts (by date, then channel)."""
    today_ist = today_ist or date.today()
    done = {p.id for p in pieces.list_all(root) if p.status in DONE}
    longs, shorts = [], []
    for ch in CHANNELS:
        own = HORIZON.get(ch, {})
        for day in slots.publish_dates(ch, "long", today_ist, own.get("long", horizon_short + horizon_long)):
            if slots.piece_id(day, ch, "long") not in done:
                longs.append((day, ch, "long"))
        for day in slots.publish_dates(ch, "short", today_ist, own.get("short", horizon_short)):
            if slots.piece_id(day, ch, "short") not in done:
                shorts.append((day, ch, "short"))
    longs, shorts = sorted(longs), sorted(shorts)
    # order: the Shorts due today or tomorrow, then one long, then the rest day by day (a long eats most of the daily voice quota)
    soon = [x for x in shorts if (x[0] - today_ist).days <= 0]        # today's Shorts first (tomorrow's come in tomorrow's run)
    later = [x for x in shorts if (x[0] - today_ist).days > 0]
    ordered = soon + longs[:1]
    rest_longs = longs[1:]
    for x in later:
        ordered.append(x)
        if rest_longs and (x[0] - today_ist).days % 2 == 0:
            ordered.append(rest_longs.pop(0))
    ordered += rest_longs
    ordered += [x for x in clip_ready_shorts(root, today_ist) if x not in ordered]
    return [x for x in ordered if x[2] in config.ENABLED_KINDS]
