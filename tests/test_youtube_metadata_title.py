from datetime import datetime, timezone
from engine import youtube
from engine.pieces import Piece


def _long(title):
    p = Piece.__new__(Piece)
    p.__dict__.update(id="2026-12-15-arthvan-long", channel="arthvan", kind="long", topic={}, ids={}, status="voiced",
                      timings=[], publish_day=None, script={"hook": "Hook.", "captions": {"youtube": {"title": title, "description": "Desc.", "tags": []}}})
    return p


def test_a_long_title_loses_emphasis_marks_and_emoji_and_its_searched_phrase_leads_the_description():
    snip = youtube.metadata(_long("नूह की *नाव* का सच? 🤯 | Noah's Ark Hindi"), datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc))["snippet"]
    assert snip["title"] == "नूह की नाव का सच? | Noah's Ark Hindi"
    assert snip["description"].startswith("नूह की नाव का सच? पूरी कहानी और सबूत, हिंदी में।")


def test_a_latin_long_title_gets_no_hindi_lead():
    snip = youtube.metadata(_long("Start With Why | Golden Circle"), datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc))["snippet"]
    assert not snip["description"].startswith("Start With Why पूरी")
