import json
from datetime import date, datetime, timezone
from pathlib import Path

from engine import intro, pieces


def _piece(kind="short", channel="sglearning", pid=None, day=date(2026, 11, 7)):
    p = pieces.Piece(id=pid or f"{day.isoformat()}-{channel}-{kind}", channel=channel, kind=kind, publish_day=day, status="assembled")
    p.script = {"title": "SIP giri, phir bhi *fund house* jeeta?", "hook": "Aapki SIP doobe, phir bhi fund house kyun kamata hai?",
                "scenes": [{"index": 0, "vo": "Aapki SIP doobe, phir bhi fund house kyun kamata hai?"},
                           {"index": 1, "vo": "Har mahine salary aate hi SIP kat jaati hai."}, {"index": 2, "vo": "Market gira, Papa bole SIP band karo."}]}
    p.timings = [0.0, 4.01, 10.9]
    return p


import pytest


@pytest.fixture
def old_prompt(monkeypatch):
    """The reporter-style prompt of 7 Nov 2026, kept behind intro.STANDARD_PROMPT (off since 10 Nov 2026)."""
    monkeypatch.setattr(intro, "STANDARD_PROMPT", False)


def test_enabled_for_painted_shorts_and_longs_not_code_card_reels():
    assert intro.enabled(_piece()) and intro.enabled(_piece("long", "arthvan"))
    x = _piece(pid="2026-11-07-sglearning-x1"); assert intro.enabled(x)          # founder, 5 Nov 2026: compulsory on every Reel and video
    n = _piece(); n.topic = {"news": True, "graphics": True}; assert intro.enabled(n)
    c = _piece(); c.kind = "carousel"; assert not intro.enabled(c)


def test_plan_is_question_then_closing_within_20_words_the_bridge_only_when_it_fits(old_prompt):
    p = _piece()
    plan = intro.plan(p, ask=lambda prompt: "Aapka paisa doobta hai, unki fees phir bhi pakki rehti hai")
    assert plan["question"] == p.script["hook"] and (plan["bridge"] == "" or plan["bridge"].endswith(".")) and plan["closing"] in intro.CLOSINGS
    assert plan["text"].endswith(plan["closing"]) and plan["words"] <= 20 and plan["aspect"] == "9:16"      # founder, 9 Nov 2026: about 8 s
    assert plan["closing"].rstrip(".") in plan["prompt"]
    for must in ("9:16 vertical, 1080x1920", "key light", "Body language in three beats", "mutual-fund statement", "@SGLearning watermark top right", "Speaks from the first frame", "wearing"):
        assert must in plan["prompt"], must


def test_the_avatar_prompt_changes_setting_outfit_pose_and_camera_from_day_to_day(old_prompt):
    """4 Nov 2026 (founder): "clothes, position, walk or background should change in every reel; all can't be the same"."""
    from datetime import timedelta
    seen = set()
    for k in range(5):
        p = _piece(day=date(2026, 11, 5) + timedelta(days=k))
        pr = intro.prompt_for(p, {"text": ""})
        key = (intro._pick(p, intro.SETTINGS["sglearning"]), intro._pick(p, intro.OUTFITS, 1), intro._pick(p, intro.POSES, 2))
        assert key not in seen; seen.add(key)
        assert any(w in pr for w in ("walking", "striding", "pacing", "standing", "leaning"))
    short, long = _piece(day=date(2026, 11, 6)), _piece("long", day=date(2026, 11, 5))         # a long and the next day's Short differ too
    assert intro._pick(short, intro.SETTINGS["sglearning"]) != intro._pick(long, intro.SETTINGS["sglearning"])
    myth = _piece("short", "arthvan", day=date(2026, 11, 5))
    assert "@SGMythWorld" in intro.prompt_for(myth, {"text": ""}) and "old map" in intro.prompt_for(myth, {"text": ""})


def test_a_long_bridge_or_a_failed_ask_leaves_question_and_closing_only(old_prompt):
    p = _piece("long", "arthvan")
    too_long = intro.plan(p, ask=lambda _p: " ".join(["bahut"] * 30))
    assert too_long["bridge"] == "" and too_long["text"] == p.script["hook"] + " " + intro.closing_for(p) and too_long["aspect"] == "16:9"
    def boom(_p): raise RuntimeError("no key")
    assert intro.plan(p, ask=boom)["bridge"] == "" and "old map" in intro.plan(p, ask=boom)["prompt"]


def test_deadline_is_three_hours_before_the_earliest_slot():
    short = _piece()                                           # Learning Short: Instagram 18:30 India comes before YouTube 20:00
    assert intro.earliest_slot_utc(short) == datetime(2026, 11, 7, 13, 0, tzinfo=timezone.utc)
    assert intro.deadline_utc(short) == datetime(2026, 11, 7, 10, 0, tzinfo=timezone.utc)
    long = _piece("long", "sglearning", day=date(2026, 11, 11))      # a long: YouTube 19:00 India
    assert intro.deadline_utc(long) == datetime(2026, 11, 11, 10, 30, tzinfo=timezone.utc)


def test_request_text_names_the_piece_the_words_the_caption_and_the_deadline_in_wat():
    p = _piece(); plan = intro.plan(p, ask=lambda _p: "Aapka paisa doobta hai, unki fees pakki rehti hai")
    text = intro.request_text(p, plan)
    assert "Intro for 2026-11-07-sglearning-short" in text and plan["text"] in text and "intro 2026-11-07-sglearning-short" in text
    assert "Sat 07 Nov 11:00 WAT" in text and "FILE" in text


def test_check_wants_6_to_12_seconds_the_words_and_the_closing_line(tmp_path):
    clip = tmp_path / "c.mp4"; clip.write_bytes(b"x")
    plan = {"text": "Aapki SIP doobe, phir bhi fund house kyun kamata hai? Aapka paisa doobta hai. Aaiye isko samajhte hain."}
    heard = "aapki sip doobe phir bhi fund house kyun kamata hai aapka paisa doobta hai aaiye isko samajhte hain"
    assert intro.check(clip, plan, transcribe=lambda c: heard, seconds=9.9) == []
    assert any("6-12 s" in r for r in intro.check(clip, plan, transcribe=lambda c: heard, seconds=14.2))
    bad = intro.check(clip, plan, transcribe=lambda c: "namaste doston aaj gold ki baat", seconds=9.9)
    assert any("missing words" in r for r in bad) and any("closing line" in r for r in bad)
    extra = heard + " aapka paisa doobta hai unki fees phir bhi pakki rehti hai"        # he said more than the plan: still his script
    assert intro.check(clip, {"text": "Aapki SIP doobe, phir bhi fund house kyun kamata hai? Aaiye isko samajhte hain."}, transcribe=lambda c: extra, seconds=9.9) == []
    assert intro.recall("a b c d", "b c d e f g h i j") == 0.75


def test_cues_deal_the_phrases_to_the_speech_segments_by_syllables_never_a_lone_hai():
    """4 Nov 2026: the 7 Nov clip has four speech segments; the script has five phrases once "hai?" joins its question."""
    text = "Aapki SIP doobe, phir bhi fund house kyun kamata hai? Aapka paisa doobta hai, unki fees phir bhi pakki rehti hai. Aaiye isko samajhte hain."
    segs = [(0.508, 1.556), (1.852, 3.219), (4.287, 7.007), (7.55, 8.494)]
    cues = intro.cues_for(text, segs, 9.9)
    texts = [c[2] for c in cues]
    assert texts == ["Aapki SIP doobe,", "phir bhi fund house kyun kamata hai?", "Aapka paisa doobta hai,", "unki fees phir bhi pakki rehti hai.", "Aaiye isko samajhte hain."]
    assert cues[0][0] == 0.458 and cues[1][0] == 1.802 and cues[2][0] == 4.237 and 4.9 < cues[3][0] < 6.2 and cues[4][0] == 7.5 and cues[-1][1] == 9.9
    short = intro.cues_for("Aapki SIP doobe, phir bhi fund house kyun kamata hai? Aaiye isko samajhte hain.", segs, 9.9)
    assert [c[2] for c in short] == ["Aapki SIP doobe,", "phir bhi fund house kyun kamata hai?", "Aaiye isko samajhte hain."] and short[-1][0] == 7.5


def test_cues_follow_the_spoken_phrases_one_per_segment_else_the_syllable_split():
    text = "Aapki SIP doobe, phir bhi fund house kyun kamata hai? Aapka paisa doobta hai. Aaiye isko samajhte hain."
    n = len(intro._phrases(text))
    segs = [(0.5 + i * 2.0, 1.9 + i * 2.0) for i in range(n)]
    cues = intro.cues_for(text, segs, 9.9)
    assert len(cues) == n and cues[0][0] == 0.45 and cues[0][1] == segs[1][0] and cues[-1][1] == 9.9 and cues[-1][2].startswith("Aaiye")
    other = intro.cues_for(text, [(0.5, 8.5)], 9.9)
    assert other[0][0] == 0.45 and other[-1][1] == 9.9 and all(len(t.split()) > 1 for _s, _e, t in other)   # "hai?" never stands alone
    assert " ".join(t for _s, _e, t in other) == text


class _Deps:
    intro_notify = None
    subtitles = None
    def __init__(self): self.uploaded = []
    def upload(self, piece, video, thumb): self.uploaded.append(piece.id); return "yt" + piece.id[:4]


def _waiting(tmp_path, with_clip=True):
    p = _piece(); p.status = "intro-wait"; p.topic["intro"] = intro.plan(p, ask=lambda _p: "Aapka paisa doobta hai, unki fees pakki rehti hai")
    p.ids["intro_sent"] = "2026-11-06T08:00:00+00:00"                                                   # the pipeline asked when it parked
    out = tmp_path / "out" / p.id; out.mkdir(parents=True); (out / "reel.mp4").write_bytes(b"reel"); (out / "thumb.jpg").write_bytes(b"t")
    pieces.save(p, tmp_path)
    if with_clip:
        c = intro.clip_path(tmp_path, p); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    return p


def test_collect_merges_a_good_clip_and_uploads(tmp_path, monkeypatch):
    p = _waiting(tmp_path); deps = _Deps(); sent, composed = [], []
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    heard = "aapki sip doobe phir bhi fund house kyun kamata hai aapka paisa doobta hai unki fees pakki rehti hai aaiye isko samajhte hain"
    action, p = intro.collect(p, deps, tmp_path, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=sent.append,
                              transcribe=lambda c: heard, compose_fn=lambda piece, clip, out: composed.append(clip.name))
    assert action == "uploaded-intro" and composed == ["2026-11-07-sglearning-short.mp4"] and deps.uploaded == [p.id]
    assert pieces.load(p.id, tmp_path).status == "uploaded" and any("merged" in t for t in sent)


def test_collect_rejects_a_wrong_clip_once_and_waits_then_plain_at_the_deadline(tmp_path, monkeypatch):
    p = _waiting(tmp_path); deps = _Deps(); sent = []
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    early = datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc)
    action, p = intro.collect(p, deps, tmp_path, now=early, notify=sent.append, transcribe=lambda c: "kuch aur", compose_fn=lambda *a: None)
    assert action == "rejected" and deps.uploaded == [] and "not used" in sent[0] and p.ids.get("intro_rejected")
    action, p = intro.collect(p, deps, tmp_path, now=early, notify=sent.append, transcribe=lambda c: "kuch aur", compose_fn=lambda *a: None)
    assert action == "waiting" and len(sent) == 1                       # the same clip is not checked twice
    assert intro.needed(tmp_path, early) is False
    late = datetime(2026, 11, 7, 10, 0, tzinfo=timezone.utc)
    assert intro.needed(tmp_path, late) is True                          # the one overdue reminder is due
    action, p = intro.collect(p, deps, tmp_path, now=late, notify=sent.append, transcribe=lambda c: "kuch aur", compose_fn=lambda *a: None)
    assert action == "waiting" and deps.uploaded == [] and p.ids.get("intro_overdue") and "goes out without your opening" in sent[-1]
    assert intro.needed(tmp_path, late) is False                         # reminded once
    action, p = intro.collect(p, deps, tmp_path, now=late, notify=sent.append, transcribe=lambda c: "kuch aur", compose_fn=lambda *a: None)
    assert action == "waiting" and len(sent) == 2
    last = datetime(2026, 11, 7, 12, 5, tzinfo=timezone.utc)             # under an hour to the slot (founder, 28 Nov 2026: "post videos without it")
    assert intro.needed(tmp_path, last) is True
    action, p = intro.collect(p, deps, tmp_path, now=last, notify=sent.append, transcribe=lambda c: "kuch aur", compose_fn=lambda *a: None)
    assert action == "uploaded-plain" and deps.uploaded == [p.id] and "without your opening" in sent[-1] and p.ids.get("intro_skipped")


def test_sweep_never_raises_and_reports_each_piece(tmp_path, monkeypatch):
    p = _waiting(tmp_path); deps = _Deps(); sent = []
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    def boom(*a, **k): raise RuntimeError("ffmpeg died")
    heard = "aapki sip doobe phir bhi fund house kyun kamata hai aapka paisa doobta hai unki fees pakki rehti hai aaiye isko samajhte hain"
    out = intro.sweep(tmp_path, deps, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=sent.append, transcribe=lambda c: heard, compose_fn=boom)
    assert out[0][0] == p.id and out[0][1].startswith("failed: RuntimeError") and "stays waiting" in sent[-1]
    assert pieces.load(p.id, tmp_path).status == "intro-wait"


def _scheduled(tmp_path, pid="2026-11-08-sglearning-short", day=date(2026, 11, 8), with_clip=False):
    p = _piece(pid=pid, day=day); p.status = "uploaded"; p.ids["yt_id"] = "old123"
    out = tmp_path / "out" / p.id; out.mkdir(parents=True, exist_ok=True); (out / "reel.mp4").write_bytes(b"reel"); (out / "thumb.jpg").write_bytes(b"t")
    pieces.save(p, tmp_path)
    if with_clip:
        c = intro.clip_path(tmp_path, p); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    return p


def test_scheduled_pieces_are_asked_three_days_ahead_once_and_not_when_their_clip_is_in(tmp_path):
    """4 Nov 2026 (founder: "from tomorrow onwards itself"): the backlog already on YouTube gets the intro too."""
    near = _scheduled(tmp_path); far = _scheduled(tmp_path, "2026-11-12-sglearning-short", date(2026, 11, 12))
    has = _scheduled(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7), with_clip=True)
    posted = _scheduled(tmp_path, "2026-11-06-sglearning-short", date(2026, 11, 6)); posted.status = "posted"; pieces.save(posted, tmp_path)
    now = datetime(2026, 11, 5, 7, 0, tzinfo=timezone.utc); sent = []
    assert [p.id for p in intro.scheduled(tmp_path, now)] == [has.id, near.id, far.id]
    asked = intro.ask_scheduled(tmp_path, sent.append, now, ask=lambda _p: "Aapka paisa doobta hai")
    assert asked == [near.id] and len(sent) == 1 and "Intro for 2026-11-08" in sent[0]
    assert intro.ask_scheduled(tmp_path, sent.append, now, ask=lambda _p: "x") == [] and len(sent) == 1        # asked once
    assert intro.needed(tmp_path, now) is True                                                                # the 7 Nov clip is in


def test_a_scheduled_pieces_clip_replaces_its_youtube_upload_in_the_same_slot(tmp_path, monkeypatch):
    p = _scheduled(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7), with_clip=True)
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Aapka paisa doobta hai, unki fees pakki rehti hai"); pieces.save(p, tmp_path)
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    deps = _Deps(); sent, deleted, composed = [], [], []
    heard = p.topic["intro"]["text"].lower()
    out = intro.sweep(tmp_path, deps, now=datetime(2026, 11, 5, 7, 0, tzinfo=timezone.utc), notify=sent.append, transcribe=lambda c: heard,
                      compose_fn=lambda piece, clip, o: composed.append(piece.id), delete=lambda ch, vid: deleted.append((ch, vid)), find=lambda pc: "")
    assert out == [(p.id, "re-uploaded-intro")] and composed == [p.id] and deleted == [("sglearning", "old123")] and deps.uploaded == [p.id]
    q = pieces.load(p.id, tmp_path)
    assert q.status == "uploaded" and q.ids["yt_id"] == "yt2026" and q.ids["yt_id_replaced"] == "old123" and "re-scheduled" in sent[-1]
    assert intro.scheduled(tmp_path, datetime(2026, 11, 5, 8, 0, tzinfo=timezone.utc)) == []      # done once: it has its intro now


def test_a_scheduled_piece_too_close_to_its_slot_is_left_alone(tmp_path):
    _scheduled(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7), with_clip=True)
    late = datetime(2026, 11, 7, 12, 30, tzinfo=timezone.utc)          # Instagram posts at 13:00 UTC
    assert intro.scheduled(tmp_path, late) == [] and intro.needed(tmp_path, late) is False


def test_a_redo_adopts_the_upload_an_earlier_run_already_made_instead_of_uploading_twice(tmp_path, monkeypatch):
    """4 Nov 2026: the first real redo replaced the video on YouTube, then its git push failed; the next run must not add a second video."""
    p = _scheduled(tmp_path, "2026-11-07-sglearning-short", date(2026, 11, 7), with_clip=True)
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Aapka paisa doobta hai, unki fees pakki rehti hai"); pieces.save(p, tmp_path)
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    deps = _Deps(); sent, deleted = [], []
    out = intro.sweep(tmp_path, deps, now=datetime(2026, 11, 5, 7, 0, tzinfo=timezone.utc), notify=sent.append,
                      transcribe=lambda c: p.topic["intro"]["text"].lower(), compose_fn=lambda *a: None,
                      delete=lambda ch, vid: deleted.append(vid), find=lambda pc: "new777")
    assert out == [(p.id, "adopted-intro")] and deleted == ["old123"] and deps.uploaded == []        # adopted, old copy removed, nothing uploaded
    q = pieces.load(p.id, tmp_path)
    assert q.status == "uploaded" and q.ids["yt_id"] == "new777" and q.ids["yt_id_replaced"] == "old123" and q.ids.get("intro")


def test_existing_upload_matches_title_privacy_and_publish_time():
    from engine import youtube
    p = _piece(); p.script["captions"] = {"youtube": {"title": "SIP giri, phir bhi fund house jeeta?"}}
    want = youtube.metadata(p, intro.slots.publish_at(p.channel, p.kind, p.publish_day))["snippet"]["title"]
    at = intro.slots.publish_at(p.channel, p.kind, p.publish_day).strftime("%Y-%m-%dT%H:%M:%SZ")
    def call(method, url, token, **k):
        if "channels?" in url: return 200, {}, {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
        if "playlistItems" in url: return 200, {}, {"items": [{"contentDetails": {"videoId": "a"}}, {"contentDetails": {"videoId": "b"}}]}
        return 200, {}, {"items": [{"id": "a", "snippet": {"title": want}, "status": {"privacyStatus": "public", "publishAt": at}},
                                   {"id": "b", "snippet": {"title": want}, "status": {"privacyStatus": "private", "publishAt": at}}]}
    assert intro.existing_upload(p, "tok", call) == "b"
    assert intro.existing_upload(p, "tok", lambda m, u, t, **k: (403, {}, {})) == ""


def test_only_an_upload_newer_than_the_last_recorded_change_is_adopted_and_stray_copies_are_removed():
    """4 Nov 2026, run 15: an older stray private copy of the Tanjore long was adopted and the rebuild never happened."""
    from engine import youtube
    p = _piece("long"); p.script["captions"] = {"youtube": {"title": "T"}}; p.updated = "2026-11-04T16:42:38+00:00"
    want = youtube.metadata(p, intro.slots.publish_at(p.channel, p.kind, p.publish_day))["snippet"]["title"]
    at = intro.slots.publish_at(p.channel, p.kind, p.publish_day).strftime("%Y-%m-%dT%H:%M:%SZ")
    def call(method, url, token, **k):
        if "channels?" in url: return 200, {}, {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
        if "playlistItems" in url: return 200, {}, {"items": [{"contentDetails": {"videoId": "stray"}}, {"contentDetails": {"videoId": "fresh"}}]}
        return 200, {}, {"items": [
            {"id": "stray", "snippet": {"title": want, "publishedAt": "2026-11-04T15:30:00Z"}, "status": {"privacyStatus": "private", "publishAt": at}, "contentDetails": {"duration": "PT13M"}},
            {"id": "fresh", "snippet": {"title": want, "publishedAt": "2026-11-04T17:10:00Z"}, "status": {"privacyStatus": "private", "publishAt": at}, "contentDetails": {"duration": "PT13M"}}]}
    assert [f["id"] for f in intro.existing_uploads(p, "tok", call)] == ["fresh", "stray"]
    assert intro.existing_upload(p, "tok", call, after=intro._last_change(p)) == "fresh"
    p.updated = "2026-11-04T17:30:00+00:00"
    assert intro.existing_upload(p, "tok", call, after=intro._last_change(p)) == ""      # nothing newer: rebuild, never adopt the stray
    gone = []
    assert intro.remove_duplicates(p, "fresh", token_for=lambda ch: "t", delete=lambda vid: gone.append(vid) or True,
                                   uploads=lambda pc, tok: intro.existing_uploads(pc, tok, call)) == ["stray"]
    assert gone == ["stray"] and p.ids["yt_duplicates_removed"] == ["stray"]


def test_a_founder_thumbnail_is_set_once_on_the_uploaded_video_and_rides_a_re_upload(tmp_path, monkeypatch):
    """4 Nov 2026: "for long videos will give you thumbnails"."""
    p = _scheduled(tmp_path, "2026-11-05-arthvan-long", date(2026, 11, 5)); p.kind = "long"; pieces.save(p, tmp_path)
    jpg = intro.thumb_path(tmp_path, p); jpg.parent.mkdir(parents=True, exist_ok=True); jpg.write_bytes(b"jpg1")
    assert [q.id for q in intro.pending_thumbs(tmp_path)] == [p.id] and intro.needed(tmp_path, datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc))
    calls, sent = [], []
    out = intro.set_thumbs(tmp_path, notify=sent.append, set_thumb=lambda tok, vid, path: calls.append((vid, path.name)) or True, token_for=lambda ch, env=None: "t")
    assert out == [(p.id, "thumb-set")] and calls == [("old123", "2026-11-05-arthvan-long.jpg")] and "set on YouTube" in sent[0]
    assert intro.pending_thumbs(tmp_path) == [] and (tmp_path / "out" / p.id / "thumb.jpg").read_bytes() == b"jpg1"
    jpg.write_bytes(b"jpg2")                                                               # a new file is set again, once
    assert [q.id for q in intro.pending_thumbs(tmp_path)] == [p.id]


def test_a_waiting_long_without_its_video_is_rebuilt_by_the_pipeline_and_the_old_upload_removed(tmp_path, monkeypatch):
    """4 Nov 2026: out/**/long.mp4 is never in git, so a long carrying the intro is re-made from the voice and picture caches."""
    from engine import pipeline, youtube
    p = _piece("long"); p.status = "intro-wait"; p.ids["yt_id"] = "oldlong"; p.ids["intro_sent"] = "x"
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Chhote print ka ek rule"); pieces.save(p, tmp_path)
    c = intro.clip_path(tmp_path, p); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    made, deleted = [], []
    def fake_make(piece, deps, root, **k):
        made.append(piece.status); piece.ids["yt_id"] = "newlong"; piece.status = "uploaded"; pieces.save(piece, root); return piece
    monkeypatch.setattr(pipeline, "make", fake_make)
    monkeypatch.setattr(youtube, "access_token", lambda ch, env=None: "t")
    monkeypatch.setattr(youtube, "delete", lambda tok, vid: deleted.append(vid) or True)
    action, q = intro.collect(p, _Deps(), tmp_path, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=lambda t: None, find=lambda pc: "")
    assert action == "rebuilt-uploaded" and made == ["drawn"] and deleted == ["oldlong"]
    assert pieces.load(p.id, tmp_path).ids["yt_id_replaced"] == "oldlong"


def test_a_long_an_earlier_run_already_rebuilt_and_uploaded_is_adopted_not_built_again(tmp_path, monkeypatch):
    """4 Nov 2026: run 10 re-made the Tanjore long and uploaded it, then its push failed on a 114 MB intermediate; the next run adopts."""
    from engine import pipeline, youtube
    p = _piece("long"); p.status = "intro-wait"; p.ids["yt_id"] = "oldlong"; p.ids["intro_sent"] = "x"
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Chhote print ka ek rule"); pieces.save(p, tmp_path)
    c = intro.clip_path(tmp_path, p); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    monkeypatch.setattr(pipeline, "make", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built again")))
    deleted = []
    monkeypatch.setattr(youtube, "access_token", lambda ch, env=None: "t")
    monkeypatch.setattr(youtube, "delete", lambda tok, vid: deleted.append(vid) or True)
    monkeypatch.setattr(intro, "existing_uploads", lambda pc, tok, call=None: [{"id": "newlong", "uploaded": None, "duration": ""}, {"id": "stray", "uploaded": None, "duration": ""}])
    sent = []
    action, q = intro.collect(p, _Deps(), tmp_path, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=sent.append, find=lambda pc: "newlong")
    assert action == "adopted-intro" and q.status == "uploaded" and q.ids["yt_id"] == "newlong" and q.ids["yt_id_replaced"] == "oldlong"
    assert deleted == ["oldlong", "stray"] and q.ids["yt_duplicates_removed"] == ["oldlong", "stray"]      # the old slot copy never publishes twice
    assert pieces.load(p.id, tmp_path).ids["intro"]["adopted"] and "newlong" in sent[0]


def test_a_long_body_resumes_right_after_the_hook_sentence_and_a_short_at_scene_two(tmp_path):
    """4 Nov 2026 (the Tanjore long): the first scene of a long is hook plus set-up; cutting all 22 s made it start from the middle."""
    p = _piece("long"); p.timings = [0.0, 22.05, 42.14]
    p.script["hook"] = "Kehte hain, Tanjore ke mandir ki parchhai dopahar mein zameen par girti hi nahi."
    out = tmp_path / "out" / p.id; out.mkdir(parents=True)
    out.joinpath("captions.ass").write_text("[Events]\n"
        "Dialogue: 0,0:00:00.00,0:00:00.91,Default,,0,0,0,,Kehte hain,\n"
        "Dialogue: 0,0:00:00.91,0:00:04.56,Default,,0,0,0,,Tanjore ke mandir ki parchhai dopahar\n"
        "Dialogue: 0,0:00:04.56,0:00:07.30,Default,,0,0,0,,mein zameen par girti hi nahi.\n"
        "Dialogue: 0,0:00:07.30,0:00:10.04,Default,,0,0,0,,Log ise chamatkar kehte hain,\n")
    assert intro.body_cut(p, out) == 7.3
    p.script["hook"] = "Some other hook entirely"
    assert intro.body_cut(p, out) == 0.0                      # not placed: the whole long, the hook heard twice, never a jump
    q = _piece("short"); q.timings = [0.0, 5.2, 9.9]
    assert intro.body_cut(q, out) == 5.2


def test_the_closing_line_rotates_per_piece_and_check_wants_the_planned_one(tmp_path):
    """Founder, 4 Nov 2026: "we are mentioning the same aaiye isko samajhte hain in every reel"; new wordings, same purpose."""
    seen = {intro.closing_for(_piece(day=date(2026, 11, d))) for d in range(5, 13)}
    assert len(seen) >= 6 and seen <= set(intro.CLOSINGS)
    assert intro.closing_for(_piece(day=date(2026, 11, 8))) != intro.closing_for(_piece(channel="arthvan", day=date(2026, 11, 8)))
    clip = tmp_path / "c.mp4"; clip.write_bytes(b"x")
    plan = {"text": "Aapki SIP doobe, phir bhi fund house kyun kamata hai? Chaliye, sach jaante hain.", "closing": "Chaliye, sach jaante hain."}
    assert intro.check(clip, plan, transcribe=lambda c: "aapki sip doobe phir bhi fund house kyun kamata hai chaliye sach jaante hain", seconds=9.9) == []
    bad = intro.check(clip, plan, transcribe=lambda c: "aapki sip doobe phir bhi fund house kyun kamata hai bye bye", seconds=9.9)
    assert any("Chaliye, sach jaante hain" in r for r in bad)


def test_a_redo_of_a_long_adopts_the_upload_of_a_run_whose_sync_failed(tmp_path, monkeypatch):
    """4 Nov 2026, run 34: the long was rebuilt and uploaded, the final sync clashed; the next redo must adopt it, not build again.
    The floor is the piece's last change before this run's own save."""
    from engine import pipeline
    p = _scheduled(tmp_path, "2026-11-07-sglearning-long", date(2026, 11, 7), with_clip=True); p.kind = "long"
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Chhote print ka ek rule"); p.updated = "2026-10-23T13:13:52+00:00"; pieces.save(p, tmp_path)
    monkeypatch.setattr(pipeline, "make", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built again")))
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    from engine import youtube
    monkeypatch.setattr(youtube, "access_token", lambda ch, env=None: "t")
    seen = {}
    def find_after(pc, token, call=None, after=None):
        seen["after"] = after; return "fresh77"
    monkeypatch.setattr(intro, "existing_upload", find_after)
    out = intro.redo_piece(p, _Deps(), tmp_path, notify=lambda t: None, transcribe=lambda c: p.topic["intro"]["text"].lower())
    assert out == "adopted-intro" and seen["after"].isoformat().startswith("2026-10-23")
    q = pieces.load(p.id, tmp_path)
    assert q.status == "uploaded" and q.ids["yt_id"] == "fresh77" and q.ids["yt_id_replaced"] == "old123"


def test_numbers_with_commas_are_spelt_out_for_the_avatar():
    """Founder, 5 Nov 2026: "error in reading digits" on 99,99,999."""
    assert intro.spell_number(25000) == "pachchees hazaar" and intro.spell_number(9999999) == "ninyaanve lakh ninyaanve hazaar nau sau ninyaanve"
    assert intro.spoken("25,000 chuhe aur 829 points, Rs 1,50,000 ka bill") == "pachchees hazaar chuhe aur 829 points, Rs ek lakh pachaas hazaar ka bill"
    p = _piece(); p.script["hook"] = "Karni Mata ke 25,000 chuhe, ek bhi bimari nahi?"
    assert intro.plan(p, ask=lambda _p: "")["text"].startswith("Karni Mata ke pachchees hazaar chuhe")


def test_the_setting_matches_the_reels_subject(tmp_path):
    """Founder, 5 Nov 2026: "RBI means RBI building, bank means any bank, shops means in market"."""
    p = _piece(); p.script["title"] = "RBI poochh raha hai, ghar ka *haal*"; p.script["hook"] = "Kya RBI sach mein poochhta hai, ghar kaisa chal raha?"
    assert "RBI headquarters" in intro.setting_for(p) and "RBI headquarters" in intro.plan(p, ask=lambda _p: "")["prompt"]
    p.script["title"] = "Sabzi ka bill aur aapki *EMI*"; p.script["hook"] = "Aapke ghar ka sabzi bill RBI ka byaaj tay karta hai?"
    assert "RBI headquarters" in intro.setting_for(p)                       # the first match in the list order wins: RBI before market
    p.script["title"] = "Subah hara, shaam laal"; p.script["hook"] = "Sensex 829 points chadha, phir bhi shaam ko laal?"
    assert "broker's office" in intro.setting_for(p)
    m = _piece(channel="arthvan"); m.script["title"] = "*Asirgarh* ke band mandir mein taaze phool"; m.script["hook"] = "Asirgarh ke mandir mein roz phool kaun chadhata hai?"
    assert intro.setting_for(m).startswith("the courtyard of the Asirgarh temple")
    k = _piece(channel="arthvan"); k.script["title"] = "Kumbhalgarh, China ke baad sabse lambi *deewar*?"; k.script["hook"] = "Kumbhalgarh ki deewar, China ke baad duniya mein sabse lambi?"
    assert intro.setting_for(k).startswith("the ramparts of Kumbhalgarh fort")
    t = _piece(channel="arthvan"); t.script["title"] = "Tirupati ke *Balaji* ka Kubera wala karza"; t.script["hook"] = "Tirupati ke Balaji, Kubera ka karza aaj bhi chuka rahe hain?"
    t.script["scenes"] = [{"vo": "Mandir ka karza, bank nahi."}]
    assert "Tirupati" in intro.setting_for(t) and "bank" not in intro.setting_for(t)      # a Myth place beats a money word
    s2 = _piece(channel="arthvan"); s2.script["title"] = "Sanchi Stupa ke andar *asthiyan* thi?"; s2.script["hook"] = "1822 mein Sanchi stupa ko khazane ke liye cheera gaya."
    assert intro.setting_for(s2).startswith("the courtyard of the Sanchi temple")
    q = _piece(); q.script["title"] = "Kuch aur"; q.script["hook"] = "Ek sawaal"; q.script["scenes"] = []
    assert intro.setting_for(q) in intro.SETTINGS["sglearning"]                 # nothing known: the rotating list
    assert intro.prompt_for(q, {"closing": "x.", "setting": "a tea stall"}).count("Setting: a tea stall") == 1


def test_a_first_upload_drops_the_other_copies_of_its_slot(tmp_path, monkeypatch):
    """5 Nov 2026: two sweeps in parallel uploaded the same piece twice; YouTube Studio showed Tirupati and Unakoti twice, Karni Mata thrice."""
    from engine import youtube
    p = _piece(); p.status = "intro-wait"; p.ids["intro_sent"] = "x"
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Aapka paisa doobta hai"); pieces.save(p, tmp_path)
    out = tmp_path / "out" / p.id; out.mkdir(parents=True); (out / "reel.mp4").write_bytes(b"reel")
    c = intro.clip_path(tmp_path, p); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    deleted = []
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    monkeypatch.setattr(youtube, "access_token", lambda ch, env=None: "t")
    monkeypatch.setattr(youtube, "delete", lambda tok, vid: deleted.append(vid) or True)
    monkeypatch.setattr(intro, "existing_uploads", lambda pc, tok, call=None: [{"id": "twin", "uploaded": None, "duration": ""}, {"id": pc.ids["yt_id"], "uploaded": None, "duration": ""}])
    deps = _Deps(); sent = []
    action, q = intro.collect(p, deps, tmp_path, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=sent.append,
                              transcribe=lambda c: p.topic["intro"]["text"].lower(), compose_fn=lambda *a: None)
    assert action == "uploaded-intro" and deleted == ["twin"] and q.ids["yt_duplicates_removed"] == ["twin"]


def test_a_clip_the_redo_checked_is_not_checked_again_after_the_rebuild(tmp_path, monkeypatch):
    """6 Nov 2026, Nalanda: the redo passed the clip, the rebuilt long's second transcription failed it, and 22 minutes were lost."""
    from engine import pipeline
    p = _scheduled(tmp_path, "2026-11-15-arthvan-long", date(2026, 11, 15), with_clip=True); p.kind = "long"
    p.topic["intro"] = intro.plan(p, ask=lambda _p: "Chhote print ka ek rule"); pieces.save(p, tmp_path)
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    calls = []
    def transcribe(c):
        calls.append(1)
        return p.topic["intro"]["text"].lower() if len(calls) == 1 else "kuch aur bilkul alag"      # the second verdict would fail
    def fake_make(piece, deps, root, **k):
        out = tmp_path / "out" / piece.id
        action = intro.before_upload(piece, root, out, lambda t: None, None, transcribe, lambda *a: None)
        piece.status = "uploaded" if action == "compose" else "intro-wait"; piece.ids["yt_id"] = "newlong"; pieces.save(piece, root); return piece
    monkeypatch.setattr(pipeline, "make", fake_make)
    (tmp_path / "out" / p.id / "reel.mp4").unlink()                                   # a long: no plain video on this machine
    out = intro.redo_piece(p, _Deps(), tmp_path, notify=lambda t: None, transcribe=transcribe, find=lambda pc: "", delete=lambda ch, vid: True)
    assert out == "rebuilt-uploaded" and len(calls) == 1 and p.ids.get("intro_checked") and not p.ids.get("intro_rejected")


def test_a_long_request_carries_a_thumbnail_prompt_without_the_founder_and_pending_clips_are_listed(tmp_path):
    """Founder, 6 Nov 2026: "are you going to remind me or should I remind you every day?"."""
    p = _piece("long", "arthvan", pid="2026-11-19-arthvan-long", day=date(2026, 11, 19)); p.status = "intro-wait"
    p.script["title"] = "Chausath Yogini Mandir aur *Sansad* ka sach 🤯"; p.script["captions"] = {"youtube": {"description": "Kya Sansad ka gol design Morena ke mandir se aaya?"}}
    pieces.save(p, tmp_path)
    plan = intro.plan(p, ask=lambda _p: "")
    msgs = intro.request_messages(p, plan)
    assert len(msgs) >= 2 and "Thumbnail" not in msgs[0] and all(len(m) <= 4000 for m in msgs)     # 19 Nov 2026: its own message, never cut
    assert msgs[0].index("intro 2026-11-19-arthvan-long") < msgs[0].index("Prompt:")                # the caption comes before the prompt
    text = msgs[-1]
    assert "Thumbnail for 2026-11-19-arthvan-long" in text and "no people" in text and "Chausath" in text and "thumb 2026-11-19-arthvan-long" in text
    assert "SG [locked]" not in intro.thumb_prompt(p)
    s = _piece(pid="2026-11-13-sglearning-short", day=date(2026, 11, 13)); s.status = "intro-wait"; pieces.save(s, tmp_path)
    lines = intro.pending_lines(tmp_path, datetime(2026, 11, 6, 8, 0, tzinfo=timezone.utc))
    assert lines[0] == "🎬 Intro clips pending: 2" and "2026-11-13-sglearning-short (Short): clip, by" in lines[1] and "clip + thumbnail" in lines[2]
    c = intro.clip_path(tmp_path, s); c.parent.mkdir(parents=True, exist_ok=True); c.write_bytes(b"clip")
    assert len(intro.pending_lines(tmp_path, datetime(2026, 11, 6, 8, 0, tzinfo=timezone.utc))) == 2        # the Short's clip is in


def test_a_transcription_outage_never_rejects_a_clip(tmp_path, monkeypatch):
    """6 Nov 2026: Gemini answered 402 (credit gone) and four good clips were marked rejected; an outage waits and is retried."""
    p = _waiting(tmp_path); deps = _Deps(); sent = []
    monkeypatch.setattr(intro, "duration", lambda path: 9.9)
    def down(c): raise RuntimeError("GeminiError 402")
    action, p = intro.collect(p, deps, tmp_path, now=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc), notify=sent.append, transcribe=down, compose_fn=lambda *a: None)
    assert action == "waiting" and not p.ids.get("intro_rejected") and p.ids.get("intro_unheard") and "could not be checked yet" in sent[0]
    action, p = intro.collect(p, deps, tmp_path, now=datetime(2026, 11, 6, 9, 5, tzinfo=timezone.utc), notify=sent.append, transcribe=down, compose_fn=lambda *a: None)
    assert action == "waiting" and len(sent) == 1                                     # told once
    heard = "aapki sip doobe phir bhi fund house kyun kamata hai aapka paisa doobta hai unki fees pakki rehti hai aaiye isko samajhte hain"
    action, p = intro.collect(p, deps, tmp_path, now=datetime(2026, 11, 6, 9, 10, tzinfo=timezone.utc), notify=sent.append, transcribe=lambda c: heard, compose_fn=lambda *a: None)
    assert action == "uploaded-intro"                                                   # credit back: the same clip goes through


def test_the_audit_lists_scheduled_videos_and_marks_the_ones_no_piece_recorded(tmp_path):
    """6 Nov 2026: YouTube Studio showed several different videos for one day; the audit says which ones the repo knows."""
    p = _piece(); p.status = "uploaded"; p.ids["yt_id"] = "known1"; pieces.save(p, tmp_path)
    def call(method, url, token, **k):
        if "channels?" in url: return 200, {}, {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
        if "playlistItems" in url: return 200, {}, {"items": [{"contentDetails": {"videoId": "known1"}}, {"contentDetails": {"videoId": "stray2"}}, {"contentDetails": {"videoId": "pub3"}}]}
        return 200, {}, {"items": [
            {"id": "known1", "snippet": {"title": "A", "publishedAt": "2026-11-05T10:00:00Z"}, "status": {"privacyStatus": "private", "publishAt": "2026-11-07T08:00:00Z"}, "contentDetails": {"duration": "PT1M"}},
            {"id": "stray2", "snippet": {"title": "B", "publishedAt": "2026-11-05T11:00:00Z"}, "status": {"privacyStatus": "private", "publishAt": "2026-11-07T08:00:00Z"}, "contentDetails": {"duration": "PT1M5S"}},
            {"id": "pub3", "snippet": {"title": "C", "publishedAt": "2026-11-01T11:00:00Z"}, "status": {"privacyStatus": "public"}, "contentDetails": {"duration": "PT1M"}}]}
    lines = []
    res = intro.audit_channels(tmp_path, call=call, token_for=lambda ch: "t", out=lines.append)
    assert [r["id"] for r in res["sglearning"]] == ["known1", "stray2"] and res["sglearning"][1]["piece"] == ""
    assert any("stray2" in l and "NOT IN REPO" in l for l in lines) and any("known1" in l and p.id in l for l in lines)


def test_outfits_never_match_across_channels_or_on_back_to_back_days_and_no_screens_appear(tmp_path, old_prompt):
    """7 Nov 2026 (founder: similar clothes in both Shorts, a blue device in every reel): fourteen outfits, different for each channel and
    day, props that are paper or objects, and a standing instruction against laptops, tablets and glowing screens."""
    from datetime import date
    def mk(ch, d):
        return pieces.Piece(id=f"2026-11-{d:02d}-{ch}-short", channel=ch, kind="short", publish_day=date(2026, 11, d))
    for d in range(1, 29):
        assert intro._pick(mk("sglearning", d), intro.OUTFITS, 1) != intro._pick(mk("arthvan", d), intro.OUTFITS, 1)
        assert intro._pick(mk("sglearning", d), intro.OUTFITS, 1) != intro._pick(mk("sglearning", d + 1), intro.OUTFITS, 1)
    assert len(set(intro.OUTFITS)) == 14
    assert not [s for room in intro.SETTINGS.values() for s in room if "laptop" in s or "blue chairs" in s]
    assert not [p for _k, p in intro.PROPS if "phone" in p]
    p = mk("sglearning", 14)
    assert "No laptop, tablet, monitor, TV or glowing blue screen" in intro.prompt_for(p, {"text": "x", "closing": "Chaliye."})


def test_the_intro_asks_for_a_news_reporter_delivery_and_the_closings_are_punchy_and_short_enough(old_prompt):
    """7 Nov 2026 (founder: 'my personality looks dull, it should be energetic like a news reporter, walking, talking in excitement')."""
    from datetime import date
    p = pieces.Piece(id="2026-11-14-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 11, 14))
    prompt = intro.prompt_for(p, {"text": "x", "closing": "Suniye, twist yahan hai!"})
    for must in ("TV news reporter", "Delivery:", "never monotone", "bright high-key light", "friendly eye contact", "never angry", "no scowl"):
        assert must in prompt, must
    assert all("walking" in x or "striding" in x or "pacing" in x or "leaning" in x or "standing right in the middle" in x for x in intro.POSES)
    assert len(intro.CLOSINGS) >= 8 and sum(len(c.split()) <= 4 for c in intro.CLOSINGS) >= 3 and all(c.endswith("!") for c in intro.CLOSINGS if c != intro.CLOSING)


def test_the_writer_is_told_to_open_on_the_shock_and_to_keep_pictures_short():
    from engine.config import CONTENT_DIR
    system = (CONTENT_DIR / "prompts" / "writer-system.txt").read_text()
    assert "RETENTION RULES" in system and "news reporter" in system and "every 12 seconds" in system
    assert "22-32 words" in (CONTENT_DIR / "prompts" / "formula-sglearning.txt").read_text() and "22-32 words" in (CONTENT_DIR / "prompts" / "formula-arthvan.txt").read_text()


def test_every_rotating_list_cycles_through_all_its_entries_day_by_day():
    """7 Nov 2026: a day multiplier of 5 froze the pose and camera lists (5 entries) and the closings (10): each list must show every entry."""
    from datetime import date, timedelta
    for name in ("OUTFITS", "POSES", "CAMERAS", "BEATS", "CLOSINGS", "NEUTRAL_PROPS"):
        options = getattr(intro, name)
        days = [pieces.Piece(id="x", channel="sglearning", kind="short", publish_day=date(2026, 11, 7) + timedelta(days=i)) for i in range(len(options))]
        assert len({intro._pick(p, options, 1) for p in days}) == len(options), name
        assert all(intro._pick(a, options, 1) != intro._pick(b, options, 1) for a, b in zip(days, days[1:])), name
    for name, options in intro.SETTINGS.items():
        days = [pieces.Piece(id="x", channel=name, kind="short", publish_day=date(2026, 11, 7) + timedelta(days=i)) for i in range(len(options))]
        assert len({intro._pick(p, options, 0) for p in days}) == len(options), name


def test_the_avatar_prompt_keeps_clear_of_words_a_video_tools_safety_filter_may_refuse():
    """7 Nov 2026: Gemini refused to make the founder's clip ('I can't make videos of real people in situations like that'): the wording stays energetic
    but free of aggressive or violent verbs."""
    import re
    text = " ".join(intro.POSES + intro.CAMERAS + intro.BEATS + [intro.DELIVERY]).lower()
    for bad in ("aggressive", "stabbing", "slicing", "stopping dead", "fist", "conspirator", "attack", "kill", "weapon", "blood", "sharp point"):
        assert not re.search(bad, text), bad


def test_a_new_style_short_asks_for_the_storys_own_scene_behind_him_with_headroom_and_no_screens(tmp_path, monkeypatch):
    from engine import opening
    (tmp_path / "hero-test.json").write_text('{"channel": "sglearning", "from": "2026-11-01", "to": "2026-11-30", "scenes": 99}')
    monkeypatch.setattr(opening, "CONTENT_DIR", tmp_path)
    p = _piece()
    p.script["scenes"][0]["visual"] = {"type": "art", "prompt": "Photorealistic rocky seashore at sunrise, waves on dark rocks, no text"}
    prompt = intro.plan(p, ask=lambda _p: "")["prompt"]
    assert "rocky seashore at sunrise, waves on dark rocks" in prompt and "Photorealistic rocky" not in prompt
    for must in ("waist up", "do not crop the top of his head", "Empty hands, no prop", "watermark in the top right corner", "No hologram, no floating screen"):
        assert must in prompt, must


def test_every_intro_prompt_sets_a_moving_background_a_calm_face_and_headroom_for_both_channels():
    """Founder, 10 Nov 2026: "I want background like this in the prompt always, a moving background"; the over-acted face was not attractive."""
    for kind, ch, size in (("short", "sglearning", "1080x1920"), ("long", "arthvan", "1920x1080"), ("short", "arthvan", "1080x1920")):
        p = _piece(kind, ch)
        plan = intro.plan(p, ask=lambda _p: "")
        prompt = plan["prompt"]
        for must in (size, "Setting: ", "real and in motion behind him", "waist up", "do not crop the top of his head",
                     "excited, high-energy presenter", "energetic, upbeat, punchy", "very slight slow push-in", "Empty hands, no prop",   # 17 Nov 2026: energetic, never flat
                     "watermark in the top right corner", "Never sad, gloomy", "No hologram, no floating screen"):
            assert must in prompt, (ch, kind, must)
        for never in ("bubbling over", "eyebrows high", "big grin on the reveal", "no smile on this line"):
            assert never not in prompt, never
    assert intro._key_phrase("Kehte hain, Hanuman ji ne apni Ramayan khud samundar mein phenk di.") == "samundar mein phenk di"


def test_no_background_of_the_standard_prompt_asks_for_a_screen_or_a_blur():
    for _pat, place in intro.PLACES:
        clean = intro._moving(place)
        assert "blurred" not in clean and "ticker" not in clean and "monitor" not in clean and "display" not in clean, clean
    for place in intro.SETTINGS["sglearning"] + intro.SETTINGS["arthvan"]:
        assert "blurred" not in intro._moving(place), place


def test_the_closing_line_is_heard_even_when_the_transcriber_spells_hinglish_differently_or_writes_digits(tmp_path):
    """10 Nov 2026: the 16 Nov Learning clip said the right words; the check wanted "logon ... saath ... mein" letter for letter."""
    closing = "pachaas hazaar logon ke saath yeh sach mein hua."
    assert intro.heard_share(closing, "share market me paisa lagaya hi nahi phir bhi sab doob gaya 50,000 logo ke sath yah sach me hua") >= 0.5
    assert intro.heard_share(closing, "pachas hajar logo ke sath ye sach me hua") >= 0.5
    assert intro.heard_share(closing, "namaste doston aaj hum gold ki baat karenge") < 0.5
    clip = tmp_path / "c.mp4"; clip.write_bytes(b"x")
    plan = {"text": "Share market mein paisa lagaya hi nahi, phir bhi sab doob gaya. " + closing, "closing": closing}
    heard = "share market mein paisa lagaya hi nahi phir bhi sab doob gaya 50,000 logo ke sath yah sach me hua"
    assert intro.check(clip, plan, transcribe=lambda c: heard, seconds=10.0) == []


def test_the_face_follows_the_words_and_a_myth_scene_is_ancient_india():
    """10 Nov 2026: a smile on a line about a killing, and European knights behind a Ramayan story."""
    assert intro.tone_for("Valmiki ki Ramayan kholo, Surpanakha ke pati ko Ravan ne maara. Suniye, twist yahan hai!") == "grave"
    assert intro.tone_for("Share market mein paisa lagaya hi nahi, phir bhi sab doob gaya.") == "grave"
    assert intro.tone_for("Kumbhalgarh ki deewar, China ke baad duniya mein sabse lambi? Poora sach yahan!") == "warm"
    grim = _piece("short", "arthvan"); grim.script["hook"] = "Surpanakha ke pati ko Ravan ne maara."
    prompt = intro.plan(grim, ask=lambda _p: "")["prompt"]
    assert "alert, bright, wide-awake face" in prompt and "Never sad, gloomy" in prompt and "never European knights" in prompt   # never a sad face; 17 Nov 2026: energetic
    light = _piece("short", "sglearning"); light.script["hook"] = "Ek chai ke daam mein SIP shuru ho sakti hai?"
    prompt = intro.plan(light, ask=lambda _p: "")["prompt"]
    assert "big, bright, genuine smile" in prompt and "big confident smile" in prompt and "European knights" not in prompt


def test_blazers_on_learning_and_traditional_clothes_on_myth_world_never_the_same_two_days_running():
    """Founder, 11 Nov 2026: "blazers every time on SG Learning reels and traditional on SG-MYTH"."""
    from datetime import date, timedelta
    seen = {"sglearning": [], "arthvan": []}
    for n in range(8):
        for ch in seen:
            p = _piece("short", ch, day=date(2026, 11, 17) + timedelta(days=n))
            seen[ch].append(intro.outfit_for(p))
            assert f"wearing {seen[ch][-1]}" in intro.plan(p, ask=lambda _p: "")["prompt"]
    assert all("blazer" in o for o in seen["sglearning"])
    assert all(any(w in o for w in ("kurta", "bandhgala")) for o in seen["arthvan"])
    for ch in seen:
        assert all(a != b for a, b in zip(seen[ch], seen[ch][1:]))


def test_an_exact_big_number_is_rounded_for_the_founder_to_say():
    assert intro.sayable(9593875) == "lagbhag chhiyaanve lakh"
    assert intro.sayable(5000000) == intro.spell_number(5000000) and intro.sayable(829) == intro.spell_number(829)
    assert intro.sayable(48249) == "lagbhag " + intro.spell_number(48000)
    assert intro.sayable(12345678).startswith("lagbhag ek crore")
    assert "tiraanve" not in intro.spoken("50,00,000 ka home loan, aur bank ko wapas 95,93,875 rupaye?")


def test_the_founder_gets_hooks_written_to_his_brief_and_any_of_them_is_accepted(tmp_path):
    """Founder, 17 Nov 2026: "give me always 2-3 options", then his own hook brief ("yes, use this prompt"): 20-23 words, no fixed closing."""
    import json as _json
    p = _piece("short", "arthvan"); p.script["hook"] = "Boodhe Jatayu ne Ravan ka rath sach mein toda tha?"
    hooks = ["Ravan ke paas sone ka rath tha, kavach tha, jawani thi. Jatayu ke paas sirf pankh aur chonch. Phir bhi rath kiska toota?",
             "Sita ko le jaate Ravan ko aasman mein kisi ne roka tha. Na koi yoddha, na devta. Ek boodha pakshi. Phir kya hua?",
             "Ravan ka sone ka rath beech aasman mein choor choor ho gaya tha. Todne wala koi yoddha nahi tha. Toh woh kaun tha?",
             "Yeh bahut chhota hook hai?"]                                                          # too short: dropped
    seen = []
    def ask(prompt):
        seen.append(prompt)
        return _json.dumps({"hooks": hooks, "strongest": 1, "why": "contrast"}) if "opening hooks" in prompt else ""
    plan = intro.plan(p, ask=ask)
    brief = next(x for x in seen if "opening hooks" in x)
    assert "exactly 20-23 words" in brief and "Poora sach yahan" in brief and "VIDEO SUMMARY" in brief and "Hinglish" in brief
    opts = plan["options"]
    assert [o["text"] for o in opts] == [hooks[1], hooks[0], hooks[2]]                              # the writer's pick first; 20-23 words only
    assert plan["text"] == hooks[1] and plan["closing"] == "" and plan["words"] == 23
    text = intro.request_text(p, plan)
    assert "Say ONE of these" in text and "1. ⭐" in text and '3. "' in text
    for must in ("walks toward the camera", "TV news reporter", "energetic and confident", "do not crop the top of his head"):
        assert must in plan["prompt"], must
    clip = tmp_path / "c.mp4"; clip.write_bytes(b"x")
    assert intro.check(clip, plan, transcribe=lambda c: hooks[2], seconds=9.5) == []                # he said the third; no closing is needed
    assert plan["text"] == hooks[2]                                                                 # the captions follow it
    quiet = intro.plan(p, ask=lambda prompt: "")                                                    # no writer: the planned line alone
    assert len(quiet["options"]) == 1 and quiet["closing"] and "Say exactly" in intro.request_text(p, quiet)


def test_the_writer_is_asked_again_until_five_hooks_fit(tmp_path):
    """Founder, 19 Nov 2026: 'Why only 1 option script for founder, we decided for 5 minimum'."""
    import json as _json
    p = _piece("long", "arthvan"); p.script["hook"] = "Valmiki Ramayan mein Lakshman Rekha hai hi nahi?"
    w = lambda n, tag: " ".join([tag] + ["shabd"] * (n - 1))
    replies = iter(["not json at all",
                    _json.dumps({"hooks": [w(21, "a"), w(30, "long"), w(22, "b")], "strongest": 0}),
                    _json.dumps({"hooks": [w(20, "c"), w(23, "d"), w(22, "e"), w(21, "f")], "strongest": 1})])
    asked = []
    def ask(prompt):
        if "opening hooks" not in prompt:
            return ""
        asked.append(prompt)
        return next(replies)
    opts = intro.plan(p, ask=ask)["options"]
    assert len(opts) == 5 and opts[0]["text"].startswith("a ") and all(20 <= o["words"] <= 23 for o in opts)
    assert len(asked) == 3 and "rejected for their word count" in asked[2] and "(30 words)" in asked[2] and "do not repeat" in asked[2]


def test_resend_plans_afresh_and_asks_again_only_while_waiting(tmp_path):
    (tmp_path / "pieces").mkdir()
    p = _piece("short", "arthvan"); p.status = "intro-wait"
    p.topic["intro"] = {"text": "old line", "closing": "x"}; p.ids["intro_sent"] = "2026-11-16T00:00:00+00:00"; p.ids["intro_rejected"] = "abc"
    pieces.save(p, tmp_path)
    sent = []
    assert intro.resend(p.id, tmp_path, sent.append, ask=lambda prompt: "").startswith("sent again")
    q = pieces.load(p.id, tmp_path)
    assert len(sent) == 1 and q.topic["intro"]["text"] != "old line" and q.ids.get("intro_sent") and "intro_rejected" not in q.ids
    q.status = "uploaded"; pieces.save(q, tmp_path)
    assert "nothing sent" in intro.resend(p.id, tmp_path, sent.append, ask=lambda prompt: "") and len(sent) == 1


def test_the_clip_is_never_shot_dark_and_gawahi_is_not_a_loss_and_hooks_come_in_short_beats():
    """Founder, 23 Nov 2026, on the Sakshi Gopal clip: "not attractive again boring script", "why founder is looking dull"."""
    assert "never night, dusk, storm clouds" in intro.BRIGHT
    assert intro.tone_for("Bhagwan ko khud gawahi dene chalna pada") == "warm"      # testimony, read as 'gawaya' (lost) before
    assert intro.tone_for("Usne sab kuch gawaya") == "grave"
    assert "three to five SHORT beats" in intro.HOOK_BRIEF and "first three words" in intro.HOOK_BRIEF


def test_the_five_hooks_sent_are_the_panels_best_of_the_pool(tmp_path):
    """Founder, 24 Nov 2026: 'Build the hook tournament next'."""
    import json
    words = lambda i: " ".join([f"hook{i}"] + ["w"] * 20) + " Kyun?"                       # 22 words each
    pool = [words(i) for i in range(12)]
    asked = []
    def writer(prompt):
        asked.append(prompt)
        return json.dumps({"hooks": pool, "strongest": 0, "why": "x"})
    def panel(prompt):
        assert "Three people are scrolling" in prompt and "12. hook11" in prompt
        return json.dumps({"scores": [{"line": i + 1, "a": i % 10 + 1, "b": i % 10 + 1, "c": i % 10 + 1} for i in range(12)]})
    p = pieces.Piece(id="2026-12-05-arthvan-short", channel="arthvan", kind="short", publish_day=date(2026, 12, 5))
    p.script = {"title": "Trojan Horse sach tha?", "scenes": [{"vo": "Ek ghoda."}]}
    first = {"text": "x", "question": "x", "closing": "", "words": 1}
    out = intro.options(p, first, ask=writer, panel=panel)
    assert len(out) == 5 and len(asked) == 1 and "write 12 alternative" in asked[0]
    assert [o["text"].split()[0] for o in out] == ["hook9", "hook8", "hook7", "hook6", "hook5"]     # the highest scores, best first
    assert out[0]["score"] == 10.0 and "[10.0]" in intro.request_text(p, {**first, "options": out, "prompt": "P"}) and "panel of three" in intro.request_text(p, {**first, "options": out, "prompt": "P"})
    plain = intro.options(p, first, ask=writer, panel=lambda prompt: "sorry")                    # an unreadable panel: the writer's order stands
    assert len(plain) == 5 and plain[0]["text"].startswith("hook0") and "score" not in plain[0]


def test_the_opening_picture_test_alternates_halves_and_the_picture_covers_only_the_first_moments(tmp_path):
    """Founder, 25 Nov 2026: 'yes test'. Half the Shorts of the week open on the story's picture, his voice already speaking."""
    import json, subprocess
    from types import SimpleNamespace as P
    from engine import intro, opening
    (tmp_path / "hero-test.json").write_text(json.dumps({"picture_first": {"from": "2026-12-01", "to": "2026-12-07"}}))
    arm = lambda day, ch, kind="short": opening.picture_first(P(id=f"{day}-{ch}-{kind}", kind=kind, channel=ch), tmp_path)
    assert arm("2026-11-30", "arthvan") is None and arm("2026-12-08", "sglearning") is None and arm("2026-12-02", "arthvan", "long") is None
    days = [f"2026-12-0{d}" for d in range(1, 8)]
    for ch in ("arthvan", "sglearning"):
        halves = [arm(d, ch) for d in days]
        assert halves == [not halves[0] if i % 2 else halves[0] for i in range(7)]            # each channel alternates
    assert all(arm(d, "arthvan") != arm(d, "sglearning") for d in days)                       # each day has one of each
    def clip(path, colour, secs):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color={colour}:s=108x192:r=30:d={secs}", "-pix_fmt", "yuv420p", str(path)], check=True)
        return path
    him, bg = clip(tmp_path / "him.mp4", "red", 4), clip(tmp_path / "bg.mp4", "blue", 6)
    out = intro.picture_open(him, bg, [], (108, 192), tmp_path / "out.mp4", 1.5)
    assert abs(intro.duration(out) - 4) < 0.15                                                # same length: nothing added, nothing lost
    def blue_red(t):
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        return raw[2] > raw[0]
    assert blue_red(0.5) and blue_red(1.3) and not blue_red(1.8) and not blue_red(3.5)        # the picture, then him


def test_the_hook_writer_has_room_to_answer_and_the_reviews_note_stays_out_of_his_clip_prompt(monkeypatch):
    """26 Nov 2026: he was sent ONE old-style hook for 3 Dec because the writer ran out of tokens four times, and the clip prompt
    carried 'Correction after review: Remove the centre watermark'."""
    from types import SimpleNamespace as P
    from engine import intro, opening, watch
    assert intro.HOOK_TOKENS >= 16000
    monkeypatch.setattr(opening, "is_trial", lambda piece, root=None: True)
    piece = P(script={"scenes": [{"visual": {"prompt": "Photorealistic view of the Great Pyramid at sunset. Correction after review: Remove the centre watermark"}}]})
    setting = intro._scene_setting(piece)
    assert "Great Pyramid" in setting and "Correction" not in setting and "watermark" not in setting
    scenes = [{"visual": {"type": "art", "prompt": "a pyramid"}}, {"visual": {"type": "art", "prompt": "a tomb"}}]
    r = {"opening": 9, "scene_of_frame": {0: 0, 1: 1}, "issues": [{"frame": 0, "fix": "Remove the centre watermark or make it fainter"},
                                                                   {"frame": 1, "fix": "Show the workers' names carved on the tomb wall"}]}
    p2 = P(script={"scenes": scenes}, ids={})
    assert watch.redraw(p2, r) == [1] and "Correction" not in scenes[0]["visual"]["prompt"]      # the painter cannot fix a watermark


def test_sg_myth_presenter_dresses_for_the_place_and_keeps_traditional_wear_for_indian_stories():
    """Founder, 27 Nov 2026: 'can founder wear cloths as per background in SGMYTH world'."""
    from datetime import date
    from types import SimpleNamespace as P
    from engine import intro
    def myth(title, picture=""):
        return P(id="2026-12-03-arthvan-short", channel="arthvan", kind="short", publish_day=date(2026, 12, 3), topic={"title": title}, script={"title": title, "scenes": [{"visual": {"prompt": picture}}]})
    assert "khaki field shirt" in intro.outfit_for(myth("Pyramid *gulamon* ne banaye the?", "view of the Great Pyramid of Giza"))
    assert "flight jacket" in intro.outfit_for(myth("Great Wall, kya *chand* se dikhti hai?", "an astronaut at a space station window"))
    assert "winter jacket" in intro.outfit_for(myth("Vikings ke sing wale helmet?"))
    assert intro.outfit_for(myth("Jagannath ka *jhanda*, roz kaun chadhta hai?", "the temple spire at Puri")) in intro.TRADITIONAL
    learn = P(id="2026-12-03-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 12, 3), topic={"title": "Pyramid scheme kya hai?"}, script={"title": "Pyramid scheme", "scenes": [{}]})
    assert intro.outfit_for(learn) in intro.BLAZERS                                           # Learning keeps its blazers whatever the subject
    assert not any("pharaoh" in c or "robe" in c or "toga" in c for _p, c in intro.PLACE_OUTFITS)   # a reporter's clothes, never a costume


def test_a_clip_he_sent_is_used_even_though_nothing_waits_for_one(tmp_path, monkeypatch):
    from engine import intro, config, pieces as P
    from datetime import date
    monkeypatch.setattr(config, "INTRO_WAIT", False)
    p = P.Piece(id="2027-01-02-sglearning-short", channel="sglearning", kind="short", publish_day=date(2027, 1, 2))
    assert not intro.enabled(p) and not intro.has_clip(tmp_path, p)
    (tmp_path / "inbox" / "intro").mkdir(parents=True)
    (tmp_path / "inbox" / "intro" / f"{p.id}.mp4").write_bytes(b"x")
    assert intro.has_clip(tmp_path, p)
    p.topic = {"intro": {"text": "Sab kehte hain", "closing": ""}}
    def down(clip):
        raise RuntimeError("no transcription")
    done = []
    monkeypatch.setattr(intro, "check", lambda *a, **k: (_ for _ in ()).throw(intro.TranscriptionDown("down")))
    r = intro.before_upload(p, tmp_path, tmp_path / "out", compose_fn=lambda *a: done.append(1))
    assert r == "compose" and done == [1]
