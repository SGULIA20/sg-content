from datetime import date

from engine import buffer, pieces


def _ready(root, pid, ch, kind, day, status="uploaded"):
    p = pieces.Piece(id=pid, channel=ch, kind=kind, publish_day=day); p.status = status; pieces.save(p, root)


def test_needed_orders_todays_shorts_then_one_long(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "ENABLED_KINDS", {"short", "long"})
    need = buffer.needed(tmp_path, date(2026, 10, 21))             # Wednesday: Learning's long goes out today
    assert need[0] == (date(2026, 10, 21), "arthvan", "short") and need[1] == (date(2026, 10, 21), "sglearning", "short")
    assert need[2] == (date(2026, 10, 21), "sglearning", "long")       # then today's long, then tomorrow's Shorts
    assert {k for _d, _c, k in need} == {"short", "long"}


def test_needed_skips_uploaded_and_posted(tmp_path):
    _ready(tmp_path, "2026-10-19-sglearning-short", "sglearning", "short", date(2026, 10, 19))
    _ready(tmp_path, "2026-10-19-arthvan-short", "arthvan", "short", date(2026, 10, 19), "posted")
    need = buffer.needed(tmp_path, date(2026, 10, 19))
    assert (date(2026, 10, 19), "sglearning", "short") not in need and (date(2026, 10, 19), "arthvan", "short") not in need


def test_needed_retries_rejected_and_failed(tmp_path):
    _ready(tmp_path, "2026-10-19-sglearning-short", "sglearning", "short", date(2026, 10, 19), "rejected")
    _ready(tmp_path, "2026-10-20-sglearning-short", "sglearning", "short", date(2026, 10, 20), "failed-voice")
    need = buffer.needed(tmp_path, date(2026, 10, 19))
    assert (date(2026, 10, 19), "sglearning", "short") in need and (date(2026, 10, 20), "sglearning", "short") in need


def test_three_shorts_and_one_long_of_stock_on_both_channels(tmp_path, monkeypatch):
    monkeypatch.setattr(buffer, "HORIZON", {"sglearning": {"short": 4, "long": 5}, "arthvan": {"short": 4, "long": 5}})   # the mechanics at the old 4/5-day reserve
    """founder, 1 Jan 2027: 'Do 5 only': a reserve of at least 3 finished Shorts and 1 finished long per channel (was 2 days, 28 Nov 2026)."""
    from engine import config
    monkeypatch.setattr(config, "ENABLED_KINDS", {"short", "long"})
    need = buffer.needed(tmp_path, date(2026, 10, 21), horizon_short=7, horizon_long=10)
    for ch in ("sglearning", "arthvan"):
        assert sorted(d for d, c, k in need if c == ch and k == "short") == [date(2026, 10, 21), date(2026, 10, 22), date(2026, 10, 23), date(2026, 10, 24)]
    assert sorted((d, c) for d, c, k in need if k == "long") == [(date(2026, 10, 21), "sglearning"), (date(2026, 10, 22), "arthvan"), (date(2026, 10, 24), "sglearning"),
                                                                   (date(2026, 10, 25), "arthvan")]   # five days hold today's long and the next one (old table, before 29 Nov)


def test_myth_short_needs_its_long(tmp_path):
    # the arthvan Short on Wed 21 Oct belongs to the long of Sat 17 Oct (the week's long is the previous Saturday's)
    assert buffer.long_for_short("arthvan", date(2026, 10, 21)) == "2026-10-18-arthvan-long"     # Sunday's long (longs are Thu + Sun)
    assert buffer.long_for_short("arthvan", date(2026, 10, 24)) == "2026-10-22-arthvan-long"     # Thursday's
    assert buffer.long_for_short("arthvan", date(2026, 10, 25)) == "2026-10-22-arthvan-long"     # strictly before Sunday's own


def test_needed_skips_kinds_not_enabled(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "ENABLED_KINDS", {"short"})
    need = buffer.needed(tmp_path, date(2026, 10, 19))
    assert need and all(k == "short" for _d, _c, k in need)


def test_needed_puts_imminent_shorts_before_longs_and_one_long_per_batch(tmp_path, monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "ENABLED_KINDS", {"short", "long"})
    need = buffer.needed(tmp_path, date(2026, 10, 21))              # Wednesday: both channels have a Short today, sglearning has a long today
    assert need[0] == (date(2026, 10, 21), "arthvan", "short") and need[1] == (date(2026, 10, 21), "sglearning", "short")
    assert need[2] == (date(2026, 10, 21), "sglearning", "long")
    assert need[3][2] == "short"                                      # the next long waits behind the next day's Shorts


def test_long_before_is_only_the_day_after_a_long():
    assert buffer.long_before("sglearning", date(2026, 11, 29)) == "2026-11-28-sglearning-long"      # Sunday, after Saturday's last old-table long
    assert buffer.long_before("sglearning", date(2026, 12, 1)) == "2026-11-30-sglearning-long"       # Tuesday, after Monday's
    assert buffer.long_before("sglearning", date(2026, 12, 3)) == "2026-12-02-sglearning-long"
    assert buffer.long_before("sglearning", date(2026, 12, 2)) is None
    assert buffer.long_before("arthvan", date(2026, 12, 2)) == "2026-12-01-arthvan-long"            # Wednesday, after Tuesday's
    assert buffer.long_before("arthvan", date(2026, 12, 1)) is None


def test_short_with_all_clips_in_is_built_early(tmp_path, monkeypatch):
    monkeypatch.setattr(buffer, "HORIZON", {"sglearning": {"short": 4, "long": 5}, "arthvan": {"short": 4, "long": 5}})   # the mechanics at the old 4/5-day reserve
    """founder, 17 Dec 2026: 'Yes change engine, build all with clips now'. A Short beyond the 3-day window joins the plan once its 6 clips are in."""
    far = date(2026, 10, 25)
    pid = f"{far}-sglearning-short"
    assert (far, "sglearning", "short") not in buffer.needed(tmp_path, date(2026, 10, 21))
    d = tmp_path / "inbox" / "scenes" / pid
    d.mkdir(parents=True)
    for n in range(1, 6):
        (d / f"clip{n}.mp4").write_bytes(b"x" * 60_000)
    assert (far, "sglearning", "short") not in buffer.needed(tmp_path, date(2026, 10, 21))      # 5 of 6: waits
    (d / "clip6.mp4").write_bytes(b"x" * 60_000)
    assert (far, "sglearning", "short") in buffer.needed(tmp_path, date(2026, 10, 21))
    _ready(tmp_path, pid, "sglearning", "short", far)
    assert (far, "sglearning", "short") not in buffer.needed(tmp_path, date(2026, 10, 21))      # uploaded: done


def test_the_reserve_is_seven_days_on_both_channels():
    """founder, 2 Jan 2027: 'raise reserve to 7 days'."""
    assert all(v == {"short": 7, "long": 7} for v in buffer.HORIZON.values())
