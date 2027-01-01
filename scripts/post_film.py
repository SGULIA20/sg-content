"""Post a finished AI film episode (founder, 28 Dec 2026: "Build setup", after choosing B: the engine posts the film itself).

    python scripts/post_film.py films/<id>

films/<id>/film.mp4    the finished, edited film (vertical, under 3 minutes)
films/<id>/meta.json   {"channel": "arthvan", "title": ..., "description": ..., "tags": [...], "ig_caption": ..., "hashtags": [...],
                        "publish_at": "2026-12-29T16:00:00Z" (optional; YouTube goes public then, else 20 minutes from now)}
films/<id>/thumb.jpg   optional YouTube thumbnail

YouTube: a Short on the channel, private until publish_at, with YouTube's altered-or-synthetic-media flag (containsSyntheticMedia).
Instagram: a Trial Reel only, shown to non-followers first (founder, 28 Dec 2026: "Instagram trial reel only not to my followers"),
video fetched from main on GitHub.
If publish_at is more than 15 minutes away, only YouTube is done (scheduled, private until then) and Instagram waits: run it again at
publish time and it posts the Reel then (founder, 31 Dec 2026: "Yes change posting job", so the film shows in YouTube Studio ahead of time
while the Reel, which Instagram cannot schedule here, still goes live on the day).
Each step is done once: what is already posted is recorded in films/<id>/posted.json and skipped on a re-run. He gets the links on
Telegram."""
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import instagram, secrets, telegram, youtube  # noqa: E402
from engine.config import CHANNELS, ROOT  # noqa: E402

AI_LINE = "Yeh ek AI film hai: kirdaar, jagah aur ghatnaayein AI se bani hain. Lok-katha ko lok-katha ki tarah bataya gaya hai."
MUSIC_LINE = ('Music: "Nerves" Kevin MacLeod (incompetech.com)\nLicensed under Creative Commons: By Attribution 4.0\n'
              "http://creativecommons.org/licenses/by/4.0/")
MAX_S = 180.0


def youtube_meta(meta: dict, now: datetime) -> dict:
    when = meta.get("publish_at")
    at = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if when else now + timedelta(minutes=20)
    if at < now + timedelta(minutes=15):
        at = now + timedelta(minutes=15)
    desc = "\n\n".join(p for p in [meta.get("description", "").strip(), AI_LINE, meta.get("music", MUSIC_LINE),
                                     " ".join(meta.get("hashtags", []))] if p)
    return {"snippet": {"title": meta["title"][:100], "description": desc[:5000], "tags": meta.get("tags", [])[:15],
                        "categoryId": CHANNELS[meta["channel"]].youtube_category, "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": "private", "publishAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def ig_caption(meta: dict) -> str:
    music = "Music: Kevin MacLeod (incompetech.com), CC BY 4.0"
    return "\n\n".join(p for p in [meta.get("ig_caption", "").strip(), AI_LINE, music, " ".join(meta.get("hashtags", []))] if p)[:2200]


def main(argv: list, env=None, now=None, yt=youtube, ig=instagram, tg=telegram, sleep=time.sleep) -> int:
    folder = Path(argv[0])
    if not folder.is_absolute():
        folder = ROOT / folder
    meta = json.loads((folder / "meta.json").read_text())
    film = folder / "film.mp4"
    secs = ig.mp4_seconds(film)
    if secs is None or secs > MAX_S:
        print(f"{film}: {secs} s; a Short and a Reel must be under {MAX_S:.0f} s", flush=True)
        return 1
    done_path = folder / "posted.json"
    done = json.loads(done_path.read_text()) if done_path.exists() else {}
    now = now or datetime.now(timezone.utc)
    if done.get("replace") and done.get("youtube"):
        # founder, 1 Jan 2027 ('Replace Dwarka part 3 with the fixed sound'): a new file goes up on the same schedule; the old upload is
        # taken off its schedule and left private (never deleted), so only the new one goes public
        token = yt.access_token(meta["channel"], env)
        old_id = done.pop("youtube")
        m = youtube_meta(meta, now)
        done["youtube"] = yt.upload(token, film, m)
        done["youtube_public_at"] = m["status"]["publishAt"]
        if (folder / "thumb.jpg").exists():
            yt.set_thumbnail(token, done["youtube"], folder / "thumb.jpg")
        done["replaced"] = old_id if yt.unschedule(token, old_id) else f"{old_id} (NOT unscheduled: take it down in Studio)"
        done.pop("replace")
        done_path.write_text(json.dumps(done, indent=1))
    if not done.get("youtube"):
        token = yt.access_token(meta["channel"], env)
        m = youtube_meta(meta, now)
        done["youtube"] = yt.upload(token, film, m)
        done["youtube_public_at"] = m["status"]["publishAt"]
        if (folder / "thumb.jpg").exists():
            yt.set_thumbnail(token, done["youtube"], folder / "thumb.jpg")
        done_path.write_text(json.dumps(done, indent=1))
    when = meta.get("publish_at")
    at = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if when else None
    if not done.get("instagram") and at and now < at - timedelta(minutes=15):
        msg = (f"🎬 {meta['title']}\nYouTube scheduled (public at {done.get('youtube_public_at', '?')} UTC): https://youtu.be/{done['youtube']}\n"
               f"Instagram waits; run film-post again at publish time.")
        print(msg, flush=True)
        tg.send(msg, env)
        return 0
    if not done.get("instagram"):
        token, ig_id = secrets.get("IG_ACCESS_TOKEN", env), secrets.get("IG_USER_ID", env)
        rel = film.relative_to(ROOT).as_posix()
        params = {"media_type": "REELS", "video_url": f"https://raw.githubusercontent.com/{ig.DEFAULT_REPO}/main/{rel}",
                  "caption": ig_caption(meta), "thumb_offset": str(ig.THUMB_OFFSET_MS),
                  "trial_params": json.dumps({"graduation_strategy": ig.TRIAL_GRADUATION})}
        done["instagram"] = ig._create_and_publish(ig_id, token, params, "film trial reel", ig.call, sleep)
        try:
            done["instagram_link"] = ig.call("GET", f"/{done['instagram']}", token, {"fields": "permalink"}).get("permalink", "")
        except Exception:                                               # noqa: BLE001  the Reel is live; the link is only for the message
            done["instagram_link"] = ""
        done_path.write_text(json.dumps(done, indent=1))
    msg = (f"🎬 {meta['title']}\nYouTube (public at {done.get('youtube_public_at', '?')} UTC): https://youtu.be/{done['youtube']}\n"
           f"Instagram: {done.get('instagram_link') or done['instagram']}")
    print(msg, flush=True)
    tg.send(msg, env)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
