"""The repeat check (founder, 27 Dec 2026: 'check no topic would be repeated which we already uploaded ... Yes add the repeat check')."""
from datetime import date

from engine import repeats
from engine.pieces import Piece


def _p(pid, vo, topic_id="", status="uploaded", title="t"):
    p = Piece(id=pid, channel=pid.split("-")[3], kind=pid.split("-")[4], publish_day=date.fromisoformat(pid[:10]))
    p.status = status
    p.topic = {"id": topic_id}
    p.script = {"title": title, "hook": "", "scenes": [{"vo": v} for v in vo]}
    return p


FILLER = [_p(f"2026-11-{d:02d}-arthvan-short", [f"Kahani {n} ki hai, jahan {n}pur ke log {n}garh gaye."], f"t{d}")
          for d, n in zip(range(1, 25), ["Alwar", "Bundi", "Churu", "Dausa", "Etah", "Fazil", "Gaya", "Hisar", "Itarsi", "Jind",
                                         "Kota", "Latur", "Mandi", "Nagaur", "Ooty", "Pali", "Quilon", "Rewa", "Sikar", "Tonk",
                                         "Udaipur", "Valsad", "Wardha", "Yavatmal"])]
TWO_SLEEPS = ["Historian Roger Ekirch ko 500 se zyada zikr mile.", "Thomas Wehr ne 1992 mein 14 ghante andhere ka prayog kiya.",
              "Ekirch aur Wehr dono kehte hain log 2 baar sote the, Virginia ke records mein."]


def test_the_same_subject_on_the_other_channel_is_a_repeat():
    old = _p("2026-12-24-sglearning-short", TWO_SLEEPS, "a")
    new = _p("2026-12-29-arthvan-long", TWO_SLEEPS[:2] + ["Phir Ekirch ne Virginia mein aur records dekhe."], "b")
    got = repeats.check(new, None, FILLER + [old])
    assert got and "2026-12-24-sglearning-short" in got[0] and got[0].startswith("repeat:")


def test_a_new_subject_passes():
    old = _p("2026-12-24-sglearning-short", TWO_SLEEPS, "a")
    new = _p("2026-12-29-arthvan-long", ["Kerala mein Kathakali poori raat chalti thi.", "Kalivilakku diya nariyal tel se jalta.",
                                         "Bangalore mein 1905 mein pehle bijli ke lamp jale."], "b")
    assert repeats.check(new, None, FILLER + [old]) == []


def test_the_short_cut_from_its_own_long_is_not_a_repeat():
    long_ = _p("2026-12-12-arthvan-long", TWO_SLEEPS, "founder-2026-12-12-arthvan-long")
    short = _p("2026-12-13-arthvan-short", TWO_SLEEPS, "founder-2026-12-12-arthvan-long#short")
    assert repeats.check(short, None, FILLER + [long_]) == []


def test_a_second_video_on_the_same_topic_is_a_repeat():
    first = _p("2026-10-22-arthvan-short", TWO_SLEEPS, "kailash-mystery")
    second = _p("2026-11-03-arthvan-short", TWO_SLEEPS, "kailash-mystery#second")
    assert repeats.check(second, None, FILLER + [first])


def test_only_uploaded_videos_count():
    draft = _p("2026-12-24-sglearning-short", TWO_SLEEPS, "a", status="rejected")
    new = _p("2026-12-29-arthvan-long", TWO_SLEEPS, "b")
    assert repeats.check(new, None, [p for p in FILLER + [draft] if p.status in repeats.DONE]) == []


def test_the_same_hinglish_title_is_a_repeat_even_with_new_names_inside():
    old = _p("2026-12-13-sglearning-short", ["Pyaaz kaatte hi gas banti hai."], "a", title="Pyaaz kaatne par *aansu* kyun aate hain? 🧅")
    new = _p("2026-12-30-sglearning-short", ["Japan ke researchers ne Nature mein bataya."], "b", title="Pyaaz kaatne par *aansu* kyun aate hain? 🧅")
    got = repeats.check(new, None, FILLER + [old])
    assert got and "2026-12-13-sglearning-short" in got[0]


def test_titles_sharing_only_common_words_pass():
    old = _p("2026-12-26-arthvan-long", ["Kaangri ki kahani."], "a", title="Bina Bijli Sardi Ka Rahasya: Kaangri")
    new = _p("2026-12-29-arthvan-long", ["Kathakali poori raat."], "b", title="Bina bijli ke log raat kaise bitate the?")
    assert repeats.check(new, None, FILLER + [old]) == []
