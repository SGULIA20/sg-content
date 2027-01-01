from datetime import date

from engine import lint, pieces

BANNED = {
    "politics": ["modi", "rahul gandhi", "bjp", "congress party", "vote"],
    "communal": ["hindu vs muslim", "musalman", "dharm yudh"],
    "advice": ["kharid lo", "bech do", "target price", "guaranteed", "pakka return", "100% safe", "multibagger"],
    "myth_forbidden": ["science proves god", "andhvishwas", "bhagwan nahi hai"],
}
HASHTAGS = {
    "sglearning": {"instagram": ["#PaiseKiKhabar", "#SeedhiBaat", "#StockMarketIndia", "#MoneyTipsHindi", "#HinglishFinance",
                                 "#ShareMarket", "#InvestingIndia", "#PersonalFinanceIndia", "#CrudeOil", "#RBI", "#SEBI", "#Nifty"],
                   "youtube": ["#Shorts", "#Finance", "#Hindi", "#StockMarket", "#India"], "threads": ["#PaiseKiKhabar", "#Finance"]},
    "arthvan": {"instagram": ["#SabutKeSaath", "#Mahabharat", "#Ramayan", "#Dwarka", "#IndianHistory", "#Mythology",
                              "#Archaeology", "#AncientIndia", "#HinduMythology", "#Itihaas", "#Rahasya", "#Sanatan"],
                "youtube": ["#Shorts", "#Mythology", "#Hindi", "#History", "#India"], "threads": ["#SabutKeSaath", "#Mythology"]},
}
DISCLAIMER = "Yeh investment advice nahi hai"


def _words(n):
    return " ".join(["paisa"] * n)


def piece_with(vo: str, channel="sglearning", kind="short", scenes=None, label="reported"):
    p = pieces.Piece(id=f"2026-10-20-{channel}-{kind}", channel=channel, kind=kind, publish_day=date(2026, 10, 20))
    p.topic = {"title": "Oil 100 dollar hua to petrol kitna mehnga?"}       # a money topic, so the disclaimer rules apply
    p.script = {
        "hook": (" ".join(vo.split()[:6]) + "?") if vo else "Oil 100 dollar?",     # the first spoken line starts with the hook
        "scenes": scenes or [{"vo": vo, "visual": {"type": "art", "prompt": "oil"}, "facts_used": [0], "label": label}],
        "end_question": "Aapko kya lagta hai?",
        "cards": [],
        "captions": {"youtube": {"title": "Oil 100 dollar hua to?", "description": "x", "tags": ["a"], "chapters": []},
                     "instagram": {"caption": f"Oil 100 dollar. {DISCLAIMER} Share karo us dost ko jo petrol daily bharta hai.", "hashtags": HASHTAGS["sglearning"]["instagram"][:6]},
                     "threads": {"text": "Oil 100 dollar?"}},
        "carousel": False,
    }
    return p


def test_clean_finance_script_passes():
    p = piece_with("2,000 ka note 97 percent wapas aaya 2023 mein. " + _words(100) + " " + DISCLAIMER)       # money Shorts are 35-45 s (founder, 30 Oct 2026)
    assert lint.check_script(p, BANNED, []) == []


def test_a_short_without_hard_facts_is_sent_back():
    """founder, 28 Nov 2026, on the 2,000 note Short: 'where were the facts, worst script we uploaded ever'."""
    p = piece_with(_words(100) + " " + DISCLAIMER)                            # no number or year in the spoken lines
    assert any(r.startswith("facts: only 0") for r in lint.check_script(p, BANNED, []))
    scenes = [{"vo": "Pehli baat 2,000 ka note.", "visual": {"type": "art", "prompt": "a"}, "facts_used": [0], "label": "reported"}] + \
             [{"vo": _words(25), "visual": {"type": "art", "prompt": "a"}, "facts_used": [], "label": "reported"} for _ in range(4)]
    q = piece_with("", scenes=scenes)
    q.script["scenes"][-1]["vo"] += " " + DISCLAIMER
    reasons = lint.check_script(q, BANNED, [])
    assert any("scenes state a fact" in r for r in reasons) and any(r.startswith("facts: only 1") for r in reasons)
    assert lint.fact_hits(piece_with(_words(100), channel="arthvan")) == []   # SG-MYTH-WORLD keeps its own evidence labels


def test_blocks_buy_call():
    reasons = lint.check_script(piece_with("Reliance kharid lo abhi " + _words(120)), BANNED, [])
    assert any(r.startswith("advice") for r in reasons)


def test_blocks_politician_name():
    reasons = lint.check_script(piece_with("Modi ji ne kaha " + _words(120)), BANNED, [])
    assert any(r.startswith("politics") for r in reasons)


def test_myth_claim_without_label_fails():
    p = piece_with(_words(120), channel="arthvan", label=None)
    assert any(r.startswith("label") for r in lint.check_script(p, BANNED, []))


def test_myth_forbidden_phrase_fails():
    p = piece_with("science proves god " + _words(120), channel="arthvan", label="legend")
    assert any(r.startswith("myth_forbidden") for r in lint.check_script(p, BANNED, []))


def test_near_duplicate_script_fails():
    text = "crude oil sau dollar ke paar gaya to petrol diesel ka daam badhega aur EMI par asar " * 10
    p = piece_with(text)
    assert any(r.startswith("originality") for r in lint.check_script(p, BANNED, [text]))
    assert lint.similarity(text, text) == 1.0
    assert lint.similarity("a b c", "d e f") == 0.0


def test_short_word_count_bounds(monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", set())      # the 90-135 rule applies to non-story Shorts
    # non-story Shorts (mythology) keep the 90-135 rule
    assert any(r.startswith("length") for r in lint.check_script(piece_with(_words(80), channel="arthvan"), BANNED, []))
    assert not any(r.startswith("length") for r in lint.check_script(piece_with(_words(120), channel="arthvan"), BANNED, []))
    assert any(r.startswith("length") for r in lint.check_script(piece_with(_words(150), channel="arthvan"), BANNED, []))


def test_long_word_count_uses_target_minutes():
    scenes = [{"vo": _words(140 * 12), "visual": {"type": "art", "prompt": "x"}, "facts_used": [], "label": "reported"}]
    p = piece_with("", kind="long", scenes=scenes)
    p.topic["target_minutes"] = 12
    assert not any(r.startswith("length") for r in lint.check_script(p, BANNED, []))


def test_avatar_share_cap():
    scenes = [{"vo": _words(14), "visual": {"type": "avatar" if i < 4 else "art", "prompt": "x"}, "facts_used": [], "label": "reported"}
              for i in range(10)]
    assert any(r.startswith("avatar") for r in lint.check_script(piece_with("", scenes=scenes), BANNED, []))
    scenes[2]["visual"]["type"] = scenes[3]["visual"]["type"] = "art"     # 2 of 10 = 20 %, under the 25 % cap
    assert not any(r.startswith("avatar") for r in lint.check_script(piece_with("", scenes=scenes), BANNED, []))


def test_finance_caption_needs_disclaimer_and_5_to_8_tags():
    p = piece_with(_words(120))
    assert lint.check_captions(p, HASHTAGS) == []
    p.script["captions"]["instagram"]["caption"] = "Oil 100 dollar."
    assert any(r.startswith("disclaimer") for r in lint.check_captions(p, HASHTAGS))
    p.script["captions"]["instagram"]["caption"] = f"Oil. {DISCLAIMER}"
    p.script["captions"]["instagram"]["hashtags"] = ["#PaiseKiKhabar"]
    assert any(r.startswith("hashtags") for r in lint.check_captions(p, HASHTAGS))


def test_caption_rejects_unknown_hashtag():
    p = piece_with(_words(120))
    p.script["captions"]["instagram"]["hashtags"] = HASHTAGS["sglearning"]["instagram"][:5] + ["#GetRichQuick"]
    assert any(r.startswith("hashtags") for r in lint.check_captions(p, HASHTAGS))


def test_caption_rejects_phone_or_email():
    p = piece_with(_words(120))
    p.script["captions"]["instagram"]["caption"] = f"Call +91 98765 43210. {DISCLAIMER}"
    assert any(r.startswith("pii") for r in lint.check_captions(p, HASHTAGS))
    p.script["captions"]["threads"]["text"] = "mail me at sg@example.com"
    assert any(r.startswith("pii") for r in lint.check_captions(p, HASHTAGS))


def test_caption_limits():
    p = piece_with(_words(120))
    p.script["captions"]["youtube"]["title"] = "x" * 61
    assert any(r.startswith("title") for r in lint.check_captions(p, HASHTAGS))
    p.script["captions"]["youtube"]["title"] = "ok"
    p.script["captions"]["threads"]["text"] = "y" * 501
    assert any(r.startswith("threads") for r in lint.check_captions(p, HASHTAGS))


def test_load_lists_reads_content_yaml():
    banned, tags = lint.load_lists()
    assert set(banned) >= {"politics", "communal", "advice", "myth_forbidden"}
    assert len(tags["sglearning"]["instagram"]) >= 10 and len(tags["arthvan"]["instagram"]) >= 10


def test_banned_matches_whole_words_only():
    assert not any(r.startswith("politics") for r in lint.check_script(piece_with("Commodity prices badh gaye " + _words(120)), BANNED, []))
    assert any(r.startswith("politics") for r in lint.check_script(piece_with("Modi ne kaha " + _words(120)), BANNED, []))


def test_captions_and_cards_are_checked_for_banned_and_numbers():
    p = piece_with(_words(120))
    p.script["captions"]["youtube"]["title"] = "Reliance kharid lo: Modi ka plan"
    p.script["captions"]["youtube"]["tags"] = ["bjp"]
    p.script["cards"] = [{"big_number": "₹5 lakh crore", "line": "guaranteed return", "source": "x"}]
    reasons = lint.check_captions(p, HASHTAGS)
    assert any(r.startswith("advice") for r in reasons) and any(r.startswith("politics") for r in reasons)
    assert "₹5 lakh crore" in lint.all_text(p) and "guaranteed return" in lint.all_text(p)


def test_real_banned_list_has_no_bare_conversion_and_catches_variants():
    banned, _ = lint.load_lists()
    text = "FD conversion rate acha hai, " + _words(120)
    assert not any(r.startswith("communal") for r in lint.check_script(piece_with(text), banned, []))
    for bad in ("buy karo", "sell karo", "guarantee hai 20% return", "pakka munafa", "Nirmala Sitharaman"):
        assert lint.check_script(piece_with(bad + " " + _words(120)), banned, []), bad


def test_short_word_bounds_fit_59_seconds_of_hinglish(monkeypatch):
    from engine import config
    monkeypatch.setattr(config, "STORY_FORMAT", set())      # the 90-135 rule applies to non-story Shorts
    # measured 20 Oct 2026: the clone speaks Hinglish at about 2.5 words a second; 59 s minus pads leaves room for ~135 words
    assert lint.SHORT_WORDS == (90, 135)
    assert not any(r.startswith("length") for r in lint.check_script(piece_with(_words(120), channel="arthvan"), BANNED, []))
    assert any(r.startswith("length") for r in lint.check_script(piece_with(_words(150), channel="arthvan"), BANNED, []))


def test_card_big_number_must_be_short():
    p = piece_with(_words(120))
    p.script["cards"] = [{"big_number": "₹1,50,735 cr maange", "line": "x", "source": "RBI"}]
    assert any(r.startswith("card") for r in lint.check_captions(p, HASHTAGS))
    p.script["cards"] = [{"big_number": "₹1.5 lakh cr", "line": "x", "source": "RBI"}]
    assert not any(r.startswith("card") for r in lint.check_captions(p, HASHTAGS))


def test_story_shorts_allow_longer_scripts():
    p = piece_with(_words(110))                                               # sglearning short = story format, 35-45 s since 30 Oct 2026
    assert not any(r.startswith("length") for r in lint.check_script(p, BANNED, []))
    assert any(r.startswith("length") for r in lint.check_script(piece_with(_words(200)), BANNED, []))
    assert any(r.startswith("length") for r in lint.check_script(piece_with(_words(60)), BANNED, []))
    p2 = piece_with(_words(200), channel="arthvan"); p2.script["scenes"][0]["label"] = "legend"
    assert not any(r.startswith("length") for r in lint.check_script(p2, BANNED, []))      # mythology Shorts are stories too


def test_myth_scene_without_facts_may_skip_label():
    p = piece_with(_words(200), channel="arthvan", label="archaeology")
    p.script["scenes"].append({"vo": "Aapko kya lagta hai?", "visual": {"type": "art", "prompt": "x"}, "facts_used": [], "label": None})
    assert not any(r.startswith("label") for r in lint.check_script(p, BANNED, []))
    p.script["scenes"].append({"vo": "36 metre neeche deewar.", "visual": {"type": "art", "prompt": "x"}, "facts_used": [0], "label": None})
    assert any(r.startswith("label") for r in lint.check_script(p, BANNED, []))


def test_captions_need_share_line_and_three_youtube_hashtags():
    p = piece_with(_words(180))
    p.script["captions"]["instagram"]["caption"] = f"Oil 100 dollar. {DISCLAIMER}"
    assert any(r.startswith("share") for r in lint.check_captions(p, HASHTAGS))
    p.script["captions"]["instagram"]["caption"] = f"Oil 100 dollar. {DISCLAIMER} Share karo us dost ko jo abhi bhi FD mein paisa rakhta hai."
    assert not any(r.startswith("share") for r in lint.check_captions(p, HASHTAGS))


def _hooked(hook, first=None, channel="sglearning"):
    from datetime import date
    from engine.pieces import Piece
    p = Piece(id=f"2026-10-30-{channel}-short", channel=channel, kind="short", publish_day=date(2026, 10, 30))
    p.script = {"hook": hook, "scenes": [{"vo": first if first is not None else hook}]}
    return p


def test_hook_rule_rejects_slow_openings_and_keeps_good_ones():
    from engine import lint
    assert lint.check_hook(_hooked("Dividend ka paisa sach mein free hai?")) == []
    assert lint.check_hook(_hooked("Samundar ke beech ek pul, kya woh aaj bhi dikhta hai?", channel="arthvan")) == []
    assert lint.check_hook(_hooked("Kya Kurukshetra ke pattharon par Chakravyuh ka 5,000 saal purana naksha hai?", channel="arthvan")) == []
    slow = lint.check_hook(_hooked("Subah chai ke saath, Bhai ke phone par headline chamki."))
    assert any("setting a scene" in r for r in slow)
    assert any("needs a question" in r for r in lint.check_hook(_hooked("Ek poora mandir pahaad kaat kar bana.")))
    assert any("first spoken line" in r for r in lint.check_hook(_hooked("Petrol 2 rupaye sasta?", first="Aaj ki khabar suniye.")))
    assert lint.check_hook(_hooked("")) == ["hook: missing"]


def test_opener_refuses_cast_with_phone_and_repeats():
    from datetime import date
    from engine import lint
    from engine.pieces import Piece
    p = Piece(id="2026-10-30-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 10, 30))
    p.script = {"scenes": [{"visual": {"prompt": "BHAI in a hoodie on a sofa, staring at his phone, chai in hand"}}]}
    assert any("with a phone" in r for r in lint.check_opener(p, []))
    p.script = {"scenes": [{"visual": {"prompt": "A petrol pump price board at dawn, the diesel price glowing red"}}]}
    assert lint.check_opener(p, []) == []
    assert any("too close" in r for r in lint.check_opener(p, [("x", "A petrol pump price board at dawn, the diesel price glowing")]))


def test_short_ends_with_a_named_send_line():
    from datetime import date
    from engine import lint
    from engine.pieces import Piece
    p = Piece(id="2026-10-30-sglearning-short", channel="sglearning", kind="short", publish_day=date(2026, 10, 30))
    p.script = {"end_question": "Yeh Papa ko bhejo, jo kehte hain FD sabse safe hai.", "scenes": [{"vo": "a"}, {"vo": "Yeh Papa ko bhejo, jo kehte hain FD sabse safe hai."}]}
    assert lint.check_send(p) == []
    p.script["end_question"] = "Aapke ghar mein kya mehnga hua?"
    assert any("who to send" in r for r in lint.check_send(p))
    p.script["end_question"] = "Yeh Papa ko bhejo."; p.script["scenes"][-1]["vo"] = "Bas itna hi."
    assert any("last spoken scene" in r for r in lint.check_send(p))
    p.kind = "long"
    assert lint.check_send(p) == []


def test_money_jargon_must_be_said_in_plain_words():
    from engine.pieces import Piece
    from datetime import date
    p = Piece(id="x", channel="sglearning", kind="short", publish_day=date(2026, 11, 1))
    p.script = {"scenes": [{"vo": "Free cash flow minus mein, aur leverage wale traders liquidated."}, {"vo": "Kharche ke baad paisa nahi bacha."}]}
    hits = lint.jargon_hits(p)
    assert hits and "free cash flow" in hits[0] and "leverage" in hits[0] and "liquidated" in hits[0]
    p.script = {"scenes": [{"vo": "Kharche ke baad haath mein paisa nahi bacha; udhaar wale daanv zabardasti bike."}]}
    assert lint.jargon_hits(p) == []


def test_a_new_style_short_keeps_its_channels_full_script_length():
    """Founder, 11 Nov 2026: the shorter scripts 'don't explain anything'; only pictures and movement were to change."""
    import inspect
    from engine import lint
    assert "opening.words" not in inspect.getsource(lint)


def test_a_learning_long_needs_twelve_figures_and_four_in_ten_scenes_citing_a_fact():
    """28 Nov 2026: the gold 'detailed study' spoke 9 different numbers and cited a fact in 11 of 66 scenes."""
    thin = [{"vo": "Sona gira.", "visual": {"type": "art", "prompt": "a"}, "facts_used": [], "label": "reported"} for _ in range(20)]
    thin[0]["vo"] = "Sona 24.6 percent gira, 1982 ke baad."
    p = piece_with("", kind="long", scenes=thin)
    got = lint.fact_hits(p)
    assert any(r.startswith("facts: only 2") and "need at least 12" in r for r in got) and any("0 of 20 scenes" in r for r in got)
    rich = [{"vo": f"Din {i + 1} par {100 + i} dollar ka bhaav.", "visual": {"type": "art", "prompt": "a"}, "facts_used": [0], "label": "reported"} for i in range(20)]
    assert lint.fact_hits(piece_with("", kind="long", scenes=rich)) == []


def test_the_disclaimer_is_for_money_videos_only():
    """Founder, 24 Nov and 7 Dec 2026: a Learning video that is not about money neither speaks nor prints the investment disclaimer."""
    space = piece_with("Voyager 1 25 arab km door hai. " + _words(100) + " " + DISCLAIMER)
    space.topic = {"title": "Voyager 1 25 arab km door se aaj bhi baat kaise karta hai?"}
    assert not lint.money(space)
    assert any("not a money video" in r for r in lint.check_script(space, BANNED, []))
    assert any("not a money video" in r for r in lint.check_captions(space, HASHTAGS))
    for sc in space.script["scenes"]:
        sc["vo"] = sc["vo"].replace(DISCLAIMER, "paisa")
    space.script["captions"]["instagram"]["caption"] = "Voyager 1. Share karo us dost ko jo space pasand karta hai."
    assert not any(r.startswith("disclaimer") for r in lint.check_script(space, BANNED, []) + lint.check_captions(space, HASHTAGS))
    assert lint.money(piece_with("x")) and not lint.money(piece_with("x", channel="arthvan"))
    space.topic["money"] = True
    assert lint.money(space)


def test_a_short_opens_on_a_famous_name_and_number_or_a_belief_being_wrong():
    """Founder, 10 Dec 2026 ('Yes 2nd'): 'Socho' and scene openings lost 53-58% in 3 seconds, name-and-number 39%."""
    from engine import lint
    for good in ("Voyager 1 dharti se lagbhag 25.9 arab kilometre door hai. Toh NASA theek kaise karta hai?",
                 "Char Dham mein Kedarnath hai hi nahi.", "Einstein maths mein kabhi fail nahi hue.",
                 "Giza ke pyramid gulamon ne banaye? Kabron par likha kuch aur.", "No-Cost EMI par naya phone liya?"):
        assert lint.check_opening(_hooked(good)) == [], good
    for bad in ("Socho, aapke khet ke neeche tel ka khazana nikle.", "Dadi kehti thi, hichki aaye toh koi yaad kar raha hai.",
                "Mandir ki seedhiyon par ek chhota ladka panjon par uchhalta hai.", "Saal 1983, Allahabad ke paas ek khudai.",
                "Aapke ghar mein bhi koi kehta hai ki game khel kar ameer banunga?"):
        assert lint.check_opening(_hooked(bad, channel="arthvan")), bad


def test_a_long_opens_on_a_name_or_number_too_never_on_a_year():
    """Founder, 10 Dec 2026 ('Yes 1,3'): 'Saal 1964, Botswana...' and 'Saal 1929, Iraq...' opened the slow longs."""
    from engine.pieces import Piece
    from engine import lint
    import datetime as dt
    p = Piece(id="2026-12-20-arthvan-long", channel="arthvan", kind="long", publish_day=dt.date(2026, 12, 20), topic={},
              script={"hook": "Saal 1929, dakshin Iraq ka purana shehar Ur. Khudai chal rahi hai.", "scenes": []})
    assert any(r.startswith("opening:") for r in lint.check_opening(p))
    p.script["hook"] = "Noah ki baadh ka saboot zameen ke neeche mil gaya? 1929 mein Ur mein Woolley ki team ruk gayi."
    assert lint.check_opening(p) == []


def test_the_length_test_gives_short_arm_days_the_shorter_word_range():
    from engine.config import length_arm
    assert length_arm("2027-01-04-arthvan-short") == "short" and length_arm("2027-01-05-arthvan-short") == ""
    assert length_arm("2027-01-04-arthvan-long", "long") == "" and length_arm("2027-01-20-arthvan-short") == ""
