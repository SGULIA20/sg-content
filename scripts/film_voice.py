"""Record a film episode's narration in SG's cloned voice (founder, 29 Dec 2026: "Yes record narration").

    python scripts/film_voice.py films/<id>

Reads films/<id>/narration.json {"lines": [...]} and writes films/<id>/vo/01.wav, 02.wav ... in the clone voice, the same plain request
the daily Shorts use. Lines already recorded are kept (the voice cache), so a re-run costs nothing.
narration.json may name another voice in "voice" (founder, 30 Dec 2026: "remove my artifical voice and use gemini voice of girl which
we are using for existing shorts"): the Shorts' "B bright female" is voice_g8azc8xcwhlu. A changed voice re-records every line."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import voice  # noqa: E402
from engine.config import ROOT  # noqa: E402


def main(argv: list, say=voice.say) -> int:
    folder = Path(argv[0])
    folder = folder if folder.is_absolute() else ROOT / folder
    spec = json.loads((folder / "narration.json").read_text())
    lines = spec["lines"]
    clone = spec.get("voice") or json.loads((ROOT / "content" / "voice.json").read_text())["clone"]
    out = folder / "vo"
    out.mkdir(exist_ok=True)
    for i, line in enumerate(lines, 1):
        secs = say(line, clone, out / f"{i:02d}.wav", plain=True)
        print(f"{i:02d} {secs:.1f}s {line}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
