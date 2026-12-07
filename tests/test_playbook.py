"""The playbook (founder, 30 Nov 2026: "yes, all ... just do best and best"): from config.PLAYBOOK_FROM a Short opens on a scene or a broken
belief, is told in flowing sentences at 200-330 words, ends on the story's last line with the send line on the end card only, and is not
held to a quota of figures. Earlier pieces keep the rules they were written under."""
import json
from datetime import date

from engine import config, lint, opening, writer
from engine.pieces import Piece


def P(day="2026-12-02", channel="sglearning", kind="short", **kw):
    return Piece(id=f"{day}-{channel}-{kind}", channel=channel, kind=kind, publish_day=date.fromisoformat(day), **kw)


def test_the_playbook_starts_on_its_day():
    assert not config.playbook("2026-12-01-sglearning-short") and config.playbook("2026-12-02-arthvan-long")


def test_a_scene_opening_of_two_sentences_is_allowed_from_the_playbook_day():
    hook = "Saal 1970, Connecticut. Ek nursing student subah uthti hai aur gudiya sofe par baithi milti hai."
    script = {"hook": hook, "scenes": [{"vo": hook + " Roommates ke mutabiq raat ko woh bistar par thi."}]}
    assert lint.check_hook(P(channel="arthvan", script=script)) == []
    old = lint.check_hook(P(day="2026-12-01", channel="arthvan", script=script))
    assert any("at most 12" in r for r in old)
    long_hook = " ".join(["shabd"] * 25) + "?"
    assert any("at most 24" in r for r in lint.check_hook(P(script={"hook": long_hook, "scenes": [{"vo": long_hook}]})))


def test_the_send_line_is_on_the_end_card_and_not_spoken():
    send = "Yeh Papa ko bhejo, jo kehte hain sona kabhi nahi girta."
    p = P(script={"end_question": send, "scenes": [{"vo": "a"}, {"vo": "Agli baar koi kahe sona kabhi nahi girta, use yeh November yaad dila dena."}]})
    assert lint.check_send(p) == []
    p.script["scenes"][-1]["vo"] = send
    assert any("not spoken" in r for r in lint.check_send(p))
    p.script["end_question"] = "Aapke ghar mein kya hua?"
    assert any("who to send" in r for r in lint.check_send(p))
    old = P(day="2026-12-01", script={"end_question": send, "scenes": [{"vo": "a"}, {"vo": send}]})
    assert lint.check_send(old) == []


def test_figures_are_not_a_quota_any_more():
    scenes = [{"vo": "Socho, ghar mein rakha sona 13 percent sasta ho gaya.", "facts_used": [0]}, {"vo": "Chandi 20 percent giri.", "facts_used": [1]}] + \
             [{"vo": "Aur phir bade funds ne ek saath bechna shuru kiya.", "facts_used": [2]}] + [{"vo": "Kyunki unhe doosri jagah ka ghaata bharna tha."}] * 7
    assert lint.fact_hits(P(script={"scenes": scenes})) == []
    assert any("need at least 3" in r or "scenes state a fact" in r for r in lint.fact_hits(P(day="2026-12-01", script={"scenes": scenes})))


def test_a_playbook_short_runs_200_to_330_words_and_news_keeps_its_own_length():
    def reasons(n, day="2026-12-02", topic=None, channel="sglearning"):
        scenes = [{"vo": " ".join(["shabd"] * (n // 10)), "label": "legend"} for _ in range(10)]
        p = P(day=day, channel=channel, topic=topic or {"trend": True}, script={"hook": "shabd shabd?", "scenes": scenes})
        return [r for r in lint.check_script(p, {}, []) if r.startswith("length")]
    assert reasons(250) == [] and reasons(120) == ["length: 120 words, allowed 200-330"]
    assert reasons(120, day="2026-12-01") == []
    assert reasons(220, channel="arthvan") == [] and reasons(100, channel="arthvan") == ["length: 100 words, allowed 170-300"]
    assert reasons(90, topic={"news": True, "trend": True}) == []


def test_the_disclaimer_is_spoken_in_the_middle_not_at_the_end():
    line = lint.DISCLAIMER
    body = [{"vo": " ".join(["shabd"] * 25)} for _ in range(9)]
    end = P(topic={"money": True}, script={"hook": "shabd?", "scenes": body + [{"vo": "Udhaar lekar khareedna bhaari pad sakta hai. " + line + "."}]})
    assert any(r.startswith("disclaimer: say it once in the middle") for r in lint.check_script(end, {}, []))
    mid = P(topic={"money": True}, script={"hook": "shabd?", "scenes": body[:4] + [{"vo": "Udhaar lekar khareedna bhaari pad sakta hai. " + line + "."}] + body[4:]})
    assert not any(r.startswith("disclaimer") for r in lint.check_script(mid, {}, []))


def test_the_writer_is_given_the_playbook_last_and_only_from_its_day():
    sheet = {"facts": [], "summary": ""}
    for ch in ("sglearning", "arthvan"):
        topic = {"title": "x", "trend": True} if ch == "sglearning" else {"title": "x"}
        new = writer.claude_params(P(channel=ch, topic=topic), sheet, [], {})["system"][0]["text"]
        assert new.rstrip().endswith((config.CONTENT_DIR / "prompts" / f"playbook-{ch}.txt").read_text().rstrip())
        old = writer.claude_params(P(day="2026-12-01", channel=ch, topic=topic), sheet, [], {})["system"][0]["text"]
        assert "THE PLAYBOOK" not in old
        assert "PACE (founder, 27 Nov 2026" not in new and "FACTS BEFORE FEELINGS" not in new
    news = writer.claude_params(P(topic={"title": "x", "news": True}), sheet, [], {})["system"][0]["text"]
    assert "THE PLAYBOOK" not in news


def test_every_short_opens_on_the_picture_and_the_first_pill_waits(tmp_path):
    (tmp_path / "hero-test.json").write_text(json.dumps({"channels": {"arthvan": "2026-11-16"}, "scenes": 99, "picture_first": {"always_from": "2026-12-02"}}))
    assert opening.picture_first(P(), tmp_path) is True and opening.picture_first(P(channel="arthvan"), tmp_path) is True
    assert opening.picture_first(P(day="2026-12-01"), tmp_path) is None and opening.picture_first(P(kind="long"), tmp_path) is None
    p = P(channel="arthvan")
    first = opening.frame_overlays(p, 0, 6.0, (1080, 1920), {0: "pill.png"}, 170, 120, 150)
    later = opening.frame_overlays(p, 1, 6.0, (1080, 1920), {1: "pill.png"}, 170, 120, 150)
    assert first[-1][3] == opening.PILL_DELAY_FIRST_S and "(t-3.0)" in first[-1][1]
    assert later[-1][3] == 0.15 and "(t-0.15)" in later[-1][1]
    assert opening.frame_overlays(p, 0, 4.0, (1080, 1920), {0: "pill.png"}, 170, 120, 150)[-1][3] == 0.15     # a very short first scene keeps its pill


def test_the_founders_rules_for_long_scripts_are_in_both_playbooks():
    """4 Dec 2026: 'Yes playbook' after his notes on the Voyager and Trojan Horse scripts."""
    for ch in ("sglearning", "arthvan"):
        text = (config.CONTENT_DIR / "prompts" / f"playbook-{ch}.txt").read_text()
        for rule in ("ONE REAL STORY", "AN IDEA IS EXPLAINED ONCE", "REACH THE SUBJECT FAST", "SPOKEN WORDS", "THE ENDING PAYS MORE"):
            assert rule in text
