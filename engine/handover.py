"""Clips the founder sends to the Arthvan bot are saved in the arthvan-media repo (inbox/intro/<piece id>.mp4). Until 21 Nov 2026 a
person had to copy each one across before the studio job could join it: on 20 Nov two clips sat there from 08:29 to 16:05 Lagos
because nobody was told. This collects them itself, every studio run.

Only a clip for a piece that is still waiting for one is taken, and only when it differs from the copy already here, so a clip already
joined is never fetched again and an old file never replaces a newer one. arthvan-media is a public repository: the run's own
GitHub token is used only for the higher request allowance.
"""
import hashlib
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import gitsync, intro, pieces, secrets
from .config import ROOT

SOURCE = "SGULIA20/arthvan-media"
SOURCE_DIR = "inbox/intro"
API = "https://api.github.com/repos/{repo}/contents/{path}?ref=main"
MAX_BYTES = 60_000_000


def _get(url: str, token: str = "", raw: bool = False) -> bytes:
    headers = {"Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "sg-content-handover"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120, context=secrets.ssl_context()) as r:
        return r.read()


def blob_sha(path: Path) -> str:
    """The id git gives a file's contents: what GitHub's listing reports, so equal files are spotted without downloading."""
    data = Path(path).read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def wanted(root: Path) -> dict:
    """{piece id: piece} for every piece still waiting for its clip."""
    return {p.id: p for p in list(intro.waiting(root)) + list(intro.scheduled(root))}


def collect(root: Path = ROOT, token: str = "", get=_get) -> list:
    """Fetches every waiting piece's new clip into inbox/intro/; returns the piece ids taken."""
    need = wanted(root)
    if not need:
        return []
    listing = json.loads(get(API.format(repo=SOURCE, path=SOURCE_DIR), token))
    taken = []
    for entry in listing:
        name = str(entry.get("name", ""))
        pid = name[:-4] if name.endswith(".mp4") else ""
        if pid not in need or not 0 < int(entry.get("size") or 0) <= MAX_BYTES:
            continue
        local = intro.clip_path(root, need[pid])
        if local.exists() and blob_sha(local) == entry.get("sha"):
            continue                                               # the same clip is already here (joined, waiting, or turned down)
        data = get(API.format(repo=SOURCE, path=urllib.parse.quote(f"{SOURCE_DIR}/{name}")), token, raw=True)
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != entry.get("sha"):
            print(f"{pid}: the download does not match the listing, left for the next run", flush=True)
            continue
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
        taken.append(pid)
    return taken


SCENES_DIR = "inbox/scenes"


def collect_scenes(root: Path = ROOT, token: str = "", get=_get) -> list:
    """The founder's moving clips for a video's body, sent to the Arthvan bot as "clip <piece id> <number>" (28 Nov 2026): every
    inbox/scenes/<piece id>/clip<number>.mp4 there that is not here yet, or has changed, is fetched. Returns ["<piece id>/clipN.mp4"]."""
    try:
        folders = json.loads(get(API.format(repo=SOURCE, path=SCENES_DIR), token))
    except urllib.error.HTTPError as e:
        if e.code == 404:                                          # no clip has ever been sent there
            return []
        raise
    taken = []
    for folder in folders:
        pid = str(folder.get("name", ""))
        if folder.get("type") != "dir" or not pid:
            continue
        for entry in json.loads(get(API.format(repo=SOURCE, path=urllib.parse.quote(f"{SCENES_DIR}/{pid}")), token)):
            name = str(entry.get("name", ""))
            if not (name.startswith("clip") and name.endswith(".mp4")) or not 0 < int(entry.get("size") or 0) <= MAX_BYTES:
                continue
            local = Path(root) / SCENES_DIR / pid / name
            if local.exists() and blob_sha(local) == entry.get("sha"):
                continue
            data = get(API.format(repo=SOURCE, path=urllib.parse.quote(f"{SCENES_DIR}/{pid}/{name}")), token, raw=True)
            if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != entry.get("sha"):
                continue
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(data)
            taken.append(f"{pid}/{name}")
    return taken


THUMB_DIR = "inbox/thumb"
SEEN = "logs/handover.json"                 # {piece id: the id of the bot's thumbnail last taken}
PAST_DAYS = 30                              # a long this many days past its day can still get a new thumbnail from the bot


def collect_thumbs(root: Path = ROOT, token: str = "", get=_get, today=None) -> list:
    """Thumbnails the founder sent to the Arthvan bot (22 Nov 2026: one sat there untaken). A bot thumbnail is taken once per upload
    to the bot: the id of the last one taken is remembered, so a thumbnail saved later from the Claude chat is not put back to the
    bot's older one. The studio sweep sets the picture on YouTube. A long already past its day is looked at for PAST_DAYS more
    (founder, 8 Dec 2026: 'yes set thumbnails', after his new Madoff and Qin Shi Huang thumbnails sat in the bot four and three days
    after their videos went out), but only a thumbnail he sends AFTER the first look is taken: what the bot held at the first look
    is only noted, so an old bot file never replaces the thumbnail the video already has."""
    from datetime import timedelta
    from .config import today_ist
    today = today or today_ist()
    longs = {p.id: p for p in pieces.list_all(root) if p.kind == "long" and p.publish_day >= today - timedelta(days=PAST_DAYS)}
    if not longs:
        return []
    try:
        listing = json.loads(get(API.format(repo=SOURCE, path=THUMB_DIR), token))
    except urllib.error.HTTPError as e:
        if e.code == 404:                                           # the bot has saved no thumbnail yet
            return []
        raise
    seen_file = Path(root) / SEEN
    try:
        seen = json.loads(seen_file.read_text())
    except (FileNotFoundError, ValueError):
        seen = {}
    taken, noted = [], False
    for entry in listing:
        name = str(entry.get("name", ""))
        pid = name[:-4] if name.endswith(".jpg") else ""
        if pid not in longs or seen.get(pid) == entry.get("sha") or not 0 < int(entry.get("size") or 0) <= 4_000_000:
            continue
        if longs[pid].publish_day < today and pid not in seen:      # past its day, first look: note what the bot holds, take nothing
            seen[pid] = entry.get("sha")
            noted = True
            continue
        data = get(API.format(repo=SOURCE, path=urllib.parse.quote(f"{THUMB_DIR}/{name}")), token, raw=True)
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != entry.get("sha"):
            continue
        local = intro.thumb_path(root, longs[pid])
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
        seen[pid] = entry["sha"]
        taken.append(pid)
    if taken or noted:
        seen_file.parent.mkdir(parents=True, exist_ok=True)
        seen_file.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n")
    return taken


def main(argv=None) -> int:
    import os
    try:
        taken = collect(ROOT, os.environ.get("GITHUB_TOKEN", ""))
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:       # never stops the studio run: the next one tries again
        print(f"clip hand-over skipped: {type(e).__name__}: {secrets.scrub(str(e))[:160]}", flush=True)
        return 0
    if taken:
        print(f"collected from the Arthvan bot: {', '.join(taken)}", flush=True)
        gitsync.commit(ROOT, f"handover: clip(s) from the Arthvan bot for {', '.join(taken)}", paths=[f"{intro.INBOX}/{t}.mp4" for t in taken])
    try:
        clips = collect_scenes(ROOT, os.environ.get("GITHUB_TOKEN", ""))
        if clips:
            print(f"moving clips from the Arthvan bot: {', '.join(clips)}", flush=True)
            gitsync.commit(ROOT, f"handover: moving clip(s) from the Arthvan bot: {', '.join(clips)}"[:200], paths=[SCENES_DIR])
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        print(f"moving-clip hand-over skipped: {type(e).__name__}: {secrets.scrub(str(e))[:160]}", flush=True)
    try:
        thumbs = collect_thumbs(ROOT, os.environ.get("GITHUB_TOKEN", ""))
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        print(f"thumbnail hand-over skipped: {type(e).__name__}: {secrets.scrub(str(e))[:160]}", flush=True)
        return 0
    if thumbs:
        print(f"thumbnails from the Arthvan bot: {', '.join(thumbs)}", flush=True)
    gitsync.commit(ROOT, f"handover: thumbnail(s) from the Arthvan bot for {', '.join(thumbs) or 'no video: noted only'}", paths=[THUMB_DIR, SEEN])   # nothing changed: no commit
    return 0


if __name__ == "__main__":
    sys.exit(main())
