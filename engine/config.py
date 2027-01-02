"""Channels, slots, budgets and paths for the SG Content pipeline (spec §1, §3, §6.10)."""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)


@dataclass(frozen=True)
class Channel:
    key: str
    youtube_env_token: str
    display_name: str
    niche: str
    short_days: frozenset
    long_days: frozenset
    short_publish_ist: str
    long_publish_ist: str
    ig_slot_ist: str
    hashtags_key: str
    youtube_category: str


YOUTUBE_URLS = {"sglearning": "https://www.youtube.com/@sanjeev_gulia?sub_confirmation=1",       # opens the subscribe prompt (founder, 22 Oct 2026)
                "arthvan": "https://www.youtube.com/@sgmythworld?sub_confirmation=1"}


CHANNELS = {
    "sglearning": Channel(
        key="sglearning", youtube_env_token="YT_SGLEARNING_REFRESH_TOKEN", display_name="Learning with SG",
        niche="Har sawaal ki seedhi baat", short_days=frozenset({MON, TUE, WED, THU, FRI, SAT, SUN}), long_days=frozenset({MON, WED, FRI}),   # founder, 28 Nov 2026: Mon, Wed, Fri from 29 Nov (engine/slots.py keeps the old Wed/Sat for earlier dates); table of 21 Oct 2026 before
        short_publish_ist="20:00", long_publish_ist="19:00", ig_slot_ist="21:40", hashtags_key="sglearning",   # 21:40 India from 16 Nov 2026 (founder: "same time as SG-MYTH, 5-10 minutes apart"); was 18:30 from 30 Oct, 14:00 before
        youtube_category="22"),
    "arthvan": Channel(
        key="arthvan", youtube_env_token="YT_ARTHVAN_REFRESH_TOKEN", display_name="SG-MYTH-WORLD",
        niche="Sabut ke saath", short_days=frozenset({MON, TUE, WED, THU, FRI, SAT, SUN}), long_days=frozenset({TUE, THU, SAT}),   # founder, 28 Nov 2026: Tue, Thu, Sat from 29 Nov (the old Thu/Sun for earlier dates); table of 21 Oct 2026 before: daily Shorts
        short_publish_ist="20:00", long_publish_ist="19:00", ig_slot_ist="21:30", hashtags_key="arthvan",
        youtube_category="27"),
}

BUDGETS = {"voice_requests_per_day": 120, "image_inr_per_day": 200, "claude_usd_per_day": 10.0,     # founder, 13 Dec 2026 ('Do all'): ₹200 of pictures a day, down from ₹300, as his clips and two-line long pictures paint less; founder, 1 Dec 2026 ('yes caps', after about ₹6,000 in five days): 120 voice requests and ₹300 of pictures a day, down from the fill-the-stock 300 and ₹900 (22 Oct 2026); was to go back to 450 / 6 once 7 days + 4 longs are in hand
           "image_inr_per_month": 8000, "claude_usd_per_month": 75.0}      # raised 29 Oct 2026 for 3-4 Learning with SG Reels a day (founder, "A")      # hard monthly ceilings (founder, 22 Oct 2026): production stops, never the card   # raised 22 Oct 2026 to build the 7-day / 4-long buffer; a steady day is ≈ ₹160 + $1   # ceilings, not targets: a normal day is 2 Shorts + 1 long ≈ ₹190 of pictures (21 Oct 2026)

VIDEO = {"short": (1080, 1920), "long": (1920, 1080), "fps": 30}

APP_JOB_IG_SLOT_IST = "20:07"      # the arthvan-media Reel job posts here; never post within 60 minutes of it
IG_GUARD_MINUTES = 60

PIECES_DIR = ROOT / "pieces"
OUT_DIR = ROOT / "out"
LOGS_DIR = ROOT / "logs"
CACHE_DIR = ROOT / "cache"
CONTENT_DIR = ROOT / "content"
ASSETS_DIR = ROOT / "assets"
TEMPLATES_DIR = ROOT / "templates"


IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def today_pacific(now: datetime | None = None) -> date:
    """Gemini API daily quotas (the 100 TTS requests) reset at midnight US Pacific, so the voice counter is keyed by that day."""
    from zoneinfo import ZoneInfo
    now = now or datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo("America/Los_Angeles")).date()


def today_ist(now: datetime | None = None) -> date:
    """The founder's calendar day: every daily meter and digest keys on IST, not the machine's clock."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(IST).date()


STORY_FORMAT = {("sglearning", "short"), ("arthvan", "short"), ("sglearning", "long"), ("arthvan", "long")}   # illustrated stories everywhere (founder, 20 Oct 2026)


def is_story(channel: str, kind: str) -> bool:
    return (channel, kind) in STORY_FORMAT


STORY_WORDS = (150, 260)                      # 60-105 s at ~2.5 words/s; the upper limit is soft (founder, 24 Oct 2026: 15 drafts were rewritten for being 2-5 words over 230)
STORY_WORDS_BY_CHANNEL = {"sglearning": (85, 125)}     # money Shorts 35-45 s (founder, 30 Oct 2026, "C": a one-week test against the 60-74 s ones)


NEWS_STORY_WORDS = (75, 105)                  # a breaking-news or extra Reel: 30-40 s, one clear point (founder, 1 Nov 2026: people watched 5-11 s of 50-60 s)
ROUNDUP_WORDS = (125, 170)                    # the Top 10: twelve one-line scenes (31 Oct 2026: a good draft of 156 words was turned down)


INTRO_WAIT = False            # founder, 1 Dec 2026: 'do not wait for founder clip'. No video waits for his opening clip and none is asked for:
                              # a finished video is audited and scheduled at once. Until then every Short and long waited until 3 hours
                              # before its slot (compulsory from 5 Nov, optional from late Nov). A clip he has already sent is still used.
PLAYBOOK_FROM = "2026-12-02"                  # founder, 30 Nov 2026, on the comparison of 36 viral videos with ours: "yes, all ... just do best and best".
VOICE_CAP_DAYS = {"2026-12-15": 250, "2026-12-16": 250, "2026-12-17": 250}   # founder, 15 Dec 2026: 'Yes raise voice cap to 250 for tomorrow', so 16-18 Dec are made overnight; the day is Pacific (ends 09:00 WAT 16 Dec), then 120 again; 17 Dec too (founder: "build all with clips now")


def voice_cap(day) -> int:
    """The day's voice request ceiling: BUDGETS, or a one-day raise the founder approved (VOICE_CAP_DAYS)."""
    return VOICE_CAP_DAYS.get(str(day), BUDGETS["voice_requests_per_day"])


IMAGE_CAP_DAYS = {"2026-12-15": 500, "2026-12-16": 500, "2026-12-17": 500, "2026-12-18": 500, "2027-01-02": 500, "2027-01-03": 500, "2027-01-04": 500, "2027-01-05": 500, "2027-01-06": 500, "2027-01-07": 500, "2027-01-08": 500}   # founder, 15 Dec 2026: 'Yes raise picture cap to ₹500 for tonight' (Pacific day, ends 09:00 WAT 16 Dec), then ₹200 again; 17 Dec too (founder: "build all with clips now"); 18 Dec ("Yes raise picture cap to ₹500 for today"); 2-3 Jan 2027 ("raise picture budget to ₹500": the 4-6 Jan longs made ahead so the x-rays have time); 4-8 Jan ("Yes raise cap", 2 Jan 2027: fill the 7-day reserve), then ₹200 again


def image_cap(day) -> float:
    """The day's picture ceiling in rupees: BUDGETS, or a one-day raise the founder approved (IMAGE_CAP_DAYS)."""
    return IMAGE_CAP_DAYS.get(str(day), BUDGETS["image_inr_per_day"])

PLAYBOOK_WORDS = {"sglearning": (200, 330), "arthvan": (170, 300)}

# founder, 1 Jan 2027 ('Start all 8', item 2): a two-week length test. On alternate days a Short is told in 100-145 words (about 40-55 s)
# instead of the playbook's 75-120 s; the swipe-away rate and watch time of the two arms are compared at the end
# (logs/whatworks.json carries each Short's numbers). Only the ordinary Short: news, extra and Top 10 keep their own lengths.
LENGTH_TEST = {"from": "2027-01-03", "until": "2027-01-16", "words": {"sglearning": (105, 145), "arthvan": (100, 140)}}


def length_arm(piece_id, kind: str = "short") -> str:
    """'short' on the test's odd days (by date ordinal) for a Short, else ''."""
    from datetime import date as _d
    day = str(piece_id)[:10]
    if kind != "short" or not (LENGTH_TEST["from"] <= day <= LENGTH_TEST["until"]):
        return ""
    try:
        return "short" if _d.fromisoformat(day).toordinal() % 2 else ""
    except ValueError:
        return ""
     # Shorts of 75-120 s told in flowing sentences (in-field viral Shorts: 92-172 s; ours ran 47-91 s)


def playbook(piece_id) -> bool:
    """Whether a piece is written and checked by the playbook (content/prompts/playbook-<channel>.txt): every Short and long dated from
    PLAYBOOK_FROM. Earlier pieces keep the rules they were written under, so a rebuild never turns down a script that already went out."""
    return str(piece_id)[:10] >= PLAYBOOK_FROM


def story_words(channel: str, topic: dict | None = None) -> tuple:
    t = {**((topic or {}).get("preset") or {}), **(topic or {})}
    if channel == "sglearning" and "TOP 10 ROUNDUP" in str(t.get("summary", "")):
        return ROUNDUP_WORDS
    if channel == "sglearning" and topic and (t.get("news") or t.get("extra")):
        return NEWS_STORY_WORDS
    return STORY_WORDS_BY_CHANNEL.get(channel, STORY_WORDS)
STORY_MAX_S = 178.0                           # YouTube Shorts allow up to 3 minutes; the writer aims for 60-90 s but nothing is ever cut or sped up (founder, 22 Oct 2026)

ENABLED_KINDS = {"short", "long"}             # longs twice a week per channel (founder, 20 Oct 2026)

VOICE_CREDIT: dict = {}     # no voice credit: the narration is the designed storyteller voices, not the founder's (founder, 29 Oct 2026: "no change")

LINKEDIN_VIDEOS = False                       # founder, 22 Oct 2026: LinkedIn gets picture posts only; no Short or Reel video goes there from this repo
UNLISTED_KINDS = set()                        # founder 21 Oct 2026: longs go public on schedule like Shorts (`python -m engine.youtube --go-public` still releases any unlisted ones)

INSTAGRAM_CAROUSEL = False                    # founder, 31 Oct 2026: "do not add 7 slides on instagram, only videos": Reel + Story only
