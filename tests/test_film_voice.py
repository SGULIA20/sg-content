"""scripts/film_voice.py records each narration line in the clone voice (founder, 29 Dec 2026: 'Yes record narration')."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import film_voice  # noqa: E402


def test_each_line_is_said_in_the_clone_voice(tmp_path):
    (tmp_path / "narration.json").write_text(json.dumps({"lines": ["Ek.", "Do."]}))
    calls = []
    assert film_voice.main([str(tmp_path)], say=lambda t, v, out, plain: calls.append((t, v, out.name, plain)) or 1.0) == 0
    clone = json.loads((film_voice.ROOT / "content" / "voice.json").read_text())["clone"]
    assert calls == [("Ek.", clone, "01.wav", True), ("Do.", clone, "02.wav", True)]


def test_a_voice_named_in_the_narration_file_is_used(tmp_path):
    (tmp_path / "narration.json").write_text(json.dumps({"lines": ["Ek."], "voice": "voice_g8azc8xcwhlu"}))
    used = []
    film_voice.main([str(tmp_path)], say=lambda line, v, out, plain: used.append(v) or 1.0)
    assert used == ["voice_g8azc8xcwhlu"]
