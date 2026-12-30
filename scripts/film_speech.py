"""Write down what is actually said in a film's sound, word by word with times (founder, 30 Dec 2026: "Yes add the speech check
and run it"). Claude cannot hear audio in its sessions, so captions and lip-sync were timed from loudness alone; this runs
Whisper on GitHub's machine and saves the transcript next to the sound.

    python scripts/film_speech.py films/<id>/check/<name>.mp3 ...   ->  films/<id>/check/<name>.json"""
import json
import sys
from pathlib import Path


def _whisper(path: Path) -> dict:
    import whisper  # installed only in the film-speech workflow
    model = whisper.load_model("medium")
    return model.transcribe(str(path), language="hi", word_timestamps=True, condition_on_previous_text=False)


def main(argv: list, transcribe=_whisper) -> int:
    for name in argv:
        path = Path(name)
        r = transcribe(path)
        segs = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"].strip(),
                 "words": [{"w": w["word"].strip(), "s": round(w["start"], 2), "e": round(w["end"], 2)} for w in s.get("words", [])]}
                for s in r["segments"]]
        path.with_suffix(".json").write_text(json.dumps({"file": path.name, "segments": segs}, ensure_ascii=False, indent=1))
        for s in segs:
            print(f'{s["start"]:7.2f}-{s["end"]:7.2f}  {s["text"]}', flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
