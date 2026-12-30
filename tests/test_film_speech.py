"""scripts/film_speech.py saves each sound's transcript with word times next to it."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import film_speech  # noqa: E402


def test_the_transcript_is_saved_next_to_the_sound(tmp_path):
    snd = tmp_path / "final.mp3"
    snd.write_bytes(b"")
    fake = {"segments": [{"start": 1.234, "end": 2.5, "text": " Main SG.",
                          "words": [{"word": " Main", "start": 1.23, "end": 1.6}, {"word": " SG.", "start": 1.6, "end": 2.5}]}]}
    film_speech.main([str(snd)], transcribe=lambda p: fake)
    out = json.loads((tmp_path / "final.json").read_text())
    assert out["segments"][0]["text"] == "Main SG."
    assert out["segments"][0]["words"][1] == {"w": "SG.", "s": 1.6, "e": 2.5}
