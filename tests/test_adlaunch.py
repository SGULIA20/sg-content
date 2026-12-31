import json
from datetime import date, datetime, timezone

from engine import adlaunch, pieces

NOW = datetime(2026, 10, 31, 10, 0, tzinfo=timezone.utc)
CFG = {"customer_id": "601-481-4549", "limits": {"INR": {"budget_per_channel": 2000}, "USD": {"budget_per_channel": 21}}}


def _api(calls, currency="USD", status=200, body=None):
    def call(method, url, tok, json_body=None, data=None, headers=None):
        if url.endswith(":search"):
            return 200, {}, {"results": [{"customer": {"currencyCode": currency}}]}
        calls.append((url, json_body))
        return status, {}, body if body is not None else {}
    return call


def _long(root, channel, day, vid):
    p = pieces.Piece(id=f"{day.isoformat()}-{channel}-long", channel=channel, kind="long", publish_day=day, status="posted")
    p.ids = {"yt_id": vid}
    pieces.save(p, root)


def _setup(tmp_path):
    (tmp_path / "pieces").mkdir()
    (tmp_path / "assets" / "logo").mkdir(parents=True)
    for ch in ("sglearning", "arthvan"):
        (tmp_path / "assets" / "logo" / f"{ch}-320.png").write_bytes(b"png")
    _long(tmp_path, "sglearning", date(2026, 10, 28), "old")
    _long(tmp_path, "sglearning", date(2026, 10, 31), "new")        # public at 19:00 India = 13:30 UTC: not yet at NOW
    _long(tmp_path, "arthvan", date(2026, 10, 29), "myth")


def test_check_mode_validates_only_and_picks_the_newest_public_long(tmp_path):
    _setup(tmp_path)
    calls, sent = [], []
    assert adlaunch.run(tmp_path, NOW, {}, live=False, notify=sent.append, call=_api(calls), token="t", cfg=CFG) == 0
    url, body = calls[0]
    assert url.endswith("/customers/6014814549/googleAds:mutate") and body["validateOnly"] is True
    videos = [o["assetOperation"]["create"]["youtubeVideoAsset"]["youtubeVideoId"] for o in body["mutateOperations"]
              if "assetOperation" in o and o["assetOperation"]["create"]["type"] == "YOUTUBE_VIDEO"]
    assert videos == ["old", "myth"]
    camp = [o["campaignOperation"]["create"] for o in body["mutateOperations"] if "campaignOperation" in o][0]
    assert camp["advertisingChannelType"] == "DEMAND_GEN" and camp["endDateTime"].startswith("2026-11-13")
    assert "check passed" in sent[0] and not (tmp_path / "logs" / "ads-launch.json").exists()


def test_live_launches_each_channel_once(tmp_path):
    _setup(tmp_path)
    calls, sent = [], []
    adlaunch.run(tmp_path, NOW, {}, live=True, notify=sent.append, call=_api(calls), token="t", cfg=CFG)
    assert calls[0][1]["validateOnly"] is False and "Ads launched: $21 per channel" in sent[0] and "$1.50 a day" in sent[0]
    assert set(json.loads((tmp_path / "logs" / "ads-launch.json").read_text())) == {"sglearning", "arthvan"}
    adlaunch.run(tmp_path, NOW, {}, live=True, notify=sent.append, call=_api(calls), token="t", cfg=CFG)
    assert len(calls) == 1 and "nothing to launch" in sent[-1]


def test_google_refusal_is_reported(tmp_path):
    _setup(tmp_path)
    sent = []
    assert adlaunch.run(tmp_path, NOW, {}, live=False, notify=sent.append, call=_api([], status=400, body={"error": {"message": "bad field"}}),
                        token="t", cfg=CFG) == 1
    assert "check found problems" in sent[0] and "bad field" in sent[0]


def test_budget_follows_the_account_currency(tmp_path):
    """31 Oct 2026: Rs 143 a day was sent as a plain number to a USD account and became $143 a day."""
    _setup(tmp_path)
    for currency, daily in (("USD", "1500000"), ("INR", "142860000")):
        calls = []
        adlaunch.run(tmp_path, NOW, {}, live=False, notify=lambda m: None, call=_api(calls, currency), token="t", cfg=CFG)
        budgets = [o["campaignBudgetOperation"]["create"]["amountMicros"] for o in calls[0][1]["mutateOperations"] if "campaignBudgetOperation" in o]
        assert budgets == [daily, daily]


def test_unknown_currency_launches_nothing(tmp_path):
    _setup(tmp_path)
    calls, sent = [], []
    assert adlaunch.run(tmp_path, NOW, {}, live=True, notify=sent.append, call=_api(calls, "EUR"), token="t", cfg=CFG) == 1
    assert calls == [] and "nothing launched" in sent[0]


def test_set_budgets_fixes_the_test_campaigns_and_never_resumes():
    calls, sent = [], []
    def call(method, url, tok, json_body=None, data=None, headers=None):
        if url.endswith(":search") and "currency_code" in json_body["query"]:
            return 200, {}, {"results": [{"customer": {"currencyCode": "USD"}}]}
        if url.endswith(":search"):
            return 200, {}, {"results": [{"campaign": {"name": "SG test A", "status": "PAUSED"}, "campaignBudget": {"resourceName": "customers/1/campaignBudgets/7"}}]}
        calls.append(json_body); return 200, {}, {}
    assert adlaunch.set_budgets(CFG, {}, notify=sent.append, call=call, token="t", live=True) == 0
    op = calls[0]["mutateOperations"][0]["campaignBudgetOperation"]
    assert op["update"]["amountMicros"] == "1500000" and op["updateMask"] == "amount_micros" and "status" not in op["update"]
    assert "$1.50 a day" in sent[0] and "stay paused" in sent[0]


def test_set_budgets_can_be_kept_to_one_channel():
    """Founder, 2 Dec 2026: 'Change budget to USD 10 for SGmyth till 31st Dec'; the ended Learning with SG campaign is not touched."""
    calls, sent = [], []
    def call(method, url, tok, json_body=None, data=None, headers=None):
        if url.endswith(":search") and "currency_code" in json_body["query"]:
            return 200, {}, {"results": [{"customer": {"currencyCode": "USD"}}]}
        if url.endswith(":search"):
            return 200, {}, {"results": [
                {"campaign": {"name": "SG test 2026-10-31 Learning with SG", "status": "ENABLED"}, "campaignBudget": {"resourceName": "customers/1/campaignBudgets/7"}},
                {"campaign": {"name": "SG test 2026-10-31 SG-MYTH-WORLD", "status": "ENABLED"}, "campaignBudget": {"resourceName": "customers/1/campaignBudgets/8"}}]}
        calls.append(json_body); return 200, {}, {}
    cfg = {"customer_id": "601-481-4549", "limits": {"USD": {"budget_per_channel": 140}}, "run_only": ["SG-MYTH-WORLD"]}
    assert adlaunch.set_budgets(cfg, {}, notify=sent.append, call=call, token="t", live=True) == 0
    ops = calls[0]["mutateOperations"]
    assert len(ops) == 1 and ops[0]["campaignBudgetOperation"]["update"] == {"resourceName": "customers/1/campaignBudgets/8", "amountMicros": "10000000"}
    assert "$10 a day" in sent[0] and "Learning with SG" not in sent[0]


def _resume_api(calls, budgets):
    def call(method, url, tok, json_body=None, data=None, headers=None):
        if url.endswith(":search") and "currency_code" in json_body["query"]:
            return 200, {}, {"results": [{"customer": {"currencyCode": "USD"}}]}
        if url.endswith(":search"):
            return 200, {}, {"results": [{"campaign": {"id": str(i), "name": f"SG test {i}", "status": "PAUSED"},
                                          "campaignBudget": {"amountMicros": str(m)}} for i, m in enumerate(budgets, 1)]}
        calls.append((url, json_body)); return 200, {}, {}
    return call


def test_resume_turns_on_only_campaigns_within_the_limit():
    calls, sent = [], []
    assert adlaunch.resume(CFG, {}, notify=sent.append, call=_resume_api(calls, [1_500_000, 143_000_000]), token="t") == 1
    url, body = calls[0]
    assert url.endswith("/campaigns:mutate") and body["operations"] == [
        {"update": {"resourceName": "customers/6014814549/campaigns/1", "status": "ENABLED"}, "updateMask": "status"}]
    assert "$1.50 a day" in sent[0] and "SG test 2" in sent[0]


def test_resume_never_turns_on_a_campaign_still_on_the_old_budget():
    calls, sent = [], []
    assert adlaunch.resume(CFG, {}, notify=sent.append, call=_resume_api(calls, [143_000_000, 143_000_000]), token="t") == 1
    assert calls == [] and "nothing resumed" in sent[0]


def test_youtube_only_limits_each_ad_group_and_touches_nothing_else():
    calls, sent = [], []
    def call(method, url, tok, json_body=None, data=None, headers=None):
        if url.endswith(":search"):
            return 200, {}, {"results": [{"adGroup": {"resourceName": "customers/1/adGroups/9"}, "campaign": {"name": "SG test A"}}]}
        calls.append(json_body); return 200, {}, {}
    assert adlaunch.youtube_only(CFG, {}, notify=sent.append, call=call, token="t") == 0
    body = calls[0]
    assert body["validateOnly"] is True
    op = body["mutateOperations"][0]["adGroupOperation"]
    ch = op["update"]["demandGenAdGroupSettings"]["channelControls"]["selectedChannels"]
    assert ch["youtubeInFeed"] and ch["youtubeShorts"] and ch["youtubeInStream"] and not (ch["gmail"] or ch["discover"] or ch["display"])
    assert "status" not in op["update"] and "status" not in op["updateMask"] and "budget" not in op["updateMask"]
    assert "check passed" in sent[0]


def test_new_launches_are_youtube_only(tmp_path):
    ops = adlaunch.operations("1", "sglearning", "vid", b"png", date(2026, 10, 31), 1, 70)
    group = next(o["adGroupOperation"]["create"] for o in ops if "adGroupOperation" in o)
    assert group["demandGenAdGroupSettings"] == adlaunch.YOUTUBE_ONLY


def test_extend_moves_only_the_end_date():
    calls, sent = [], []
    def call(method, url, tok, json_body=None, headers=None):
        if url.endswith(":search"):
            return 200, {}, {"results": [{"campaign": {"resourceName": "customers/1/campaigns/5", "name": "SG test A", "endDateTime": "2026-11-13 23:59:59"}}]}
        calls.append(json_body); return 200, {}, {}
    assert adlaunch.extend({**CFG, "run_until": "2027-01-31"}, {}, notify=sent.append, call=call, token="t") == 0
    op = calls[0]["mutateOperations"][0]["campaignOperation"]
    assert calls[0]["validateOnly"] is True and op["updateMask"] == "end_date_time"
    assert op["update"] == {"resourceName": "customers/1/campaigns/5", "endDateTime": "2027-01-31 23:59:59"}
    assert "was 2026-11-13" in sent[0] and "until 2027-01-31" in sent[0]


def test_extend_can_be_kept_to_one_channel():
    """Founder, 2 Dec 2026: December's ads for SG-MYTH-WORLD only; the Learning with SG campaign stays ended."""
    calls, sent = [], []
    def call(method, url, tok, json_body=None, headers=None):
        if url.endswith(":search"):
            return 200, {}, {"results": [
                {"campaign": {"resourceName": "customers/1/campaigns/5", "name": "SG test 2026-10-31 Learning with SG", "endDateTime": "2026-11-30 23:59:59"}},
                {"campaign": {"resourceName": "customers/1/campaigns/6", "name": "SG test 2026-10-31 SG-MYTH-WORLD", "endDateTime": "2026-11-30 23:59:59"}}]}
        calls.append(json_body); return 200, {}, {}
    cfg = {**CFG, "run_until": "2026-12-31", "run_only": ["SG-MYTH-WORLD"]}
    assert adlaunch.extend(cfg, {}, notify=sent.append, call=call, token="t") == 0
    ops = calls[0]["mutateOperations"]
    assert len(ops) == 1 and ops[0]["campaignOperation"]["update"] == {"resourceName": "customers/1/campaigns/6", "endDateTime": "2026-12-31 23:59:59"}
    assert "SG-MYTH-WORLD" in sent[0] and "Learning with SG" not in sent[0]
    assert adlaunch.extend({**cfg, "run_only": ["nothing like it"]}, {}, notify=sent.append, call=call, token="t") == 1 and len(calls) == 1


def test_no_cost_per_subscriber_pause_with_the_new_limits():
    from engine import ads
    cfg = {"limits": {"USD": {"monthly_cap": 330, "budget_per_channel": 70}}}
    assert ads.decide(cfg, 200, 150, 0, False, "USD") == ""
    assert "cap" in ads.decide(cfg, 400, 330, 0, False, "USD")


def test_conversion_is_created_once_and_its_public_ids_are_printed():
    calls, sent, exists = [], [], {"v": False}
    snippet = [{"type": "WEBPAGE", "globalSiteTag": "gtag('config', 'AW-123456789');", "eventSnippet": "gtag('event', 'conversion', {'send_to': 'AW-123456789/abcDEF-ghi'});"}]
    def call(method, url, tok, json_body=None, headers=None):
        if url.endswith(":search"):
            return 200, {}, {"results": [{"conversionAction": {"status": "ENABLED", "tagSnippets": snippet}}] if exists["v"] else []}
        calls.append(json_body); exists["v"] = bool(json_body and not json_body["validateOnly"]); return 200, {}, {}
    assert adlaunch.conversion(CFG, {}, notify=sent.append, call=call, token="t") == 0              # check only
    assert calls[0]["validateOnly"] is True and "check passed" in sent[0]
    assert adlaunch.conversion(CFG, {}, notify=sent.append, call=call, token="t", live=True) == 0
    op = calls[1]["mutateOperations"][0]["conversionActionOperation"]["create"]
    assert calls[1]["validateOnly"] is False and op["type"] == "WEBPAGE" and op["name"] == adlaunch.CONVERSION_NAME
    assert "AW-123456789" in sent[-1] and "AW-123456789/abcDEF-ghi" in sent[-1]
    n = len(calls)
    assert adlaunch.conversion(CFG, {}, notify=sent.append, call=call, token="t", live=True) == 0   # already there: nothing created twice
    assert len(calls) == n


def test_inspect_only_reads_and_a_refused_question_does_not_hide_the_rest():
    """Founder, 2 Dec 2026: a look at the account before the ads' goal is changed to subscribers and views."""
    asked, lines = [], []
    def call(method, url, tok, json_body=None, headers=None):
        assert url.endswith(":search"), "inspect must never change anything"
        asked.append(json_body["query"])
        if "product_link" in json_body["query"]:
            return 400, {}, {"error": {"message": "unknown resource"}}
        if "FROM conversion_action" in json_body["query"]:
            return 200, {}, {"results": [{"conversionAction": {"name": "YouTube channel subscriptions", "type": "YOUTUBE_HOSTED"}}]}
        return 200, {}, {"results": []}
    assert adlaunch.inspect(CFG, {}, call=call, token="t", out=lines.append) == 0
    assert len(asked) == len(adlaunch.INSPECT)
    text = "\n".join(lines)
    assert "YouTube channel subscriptions" in text and "refused:" in text and "(none)" in text


def _goal_api(calls, goals=None):
    goals = goals if goals is not None else [("DOWNLOAD", "APP"), ("SUBMIT_LEAD_FORM", "WEBSITE"), ("ENGAGEMENT", "YOUTUBE_HOSTED"), ("YOUTUBE_FOLLOW_ON_VIEWS", "YOUTUBE_HOSTED")]
    def call(method, url, tok, json_body=None, headers=None):
        if url.endswith(":search") and "FROM campaign_conversion_goal" in json_body["query"]:
            return 200, {}, {"results": [{"campaignConversionGoal": {"resourceName": f"customers/1/campaignConversionGoals/6~{c}~{o}", "category": c, "origin": o, "biddable": True}} for c, o in goals]}
        if url.endswith(":search"):
            return 200, {}, {"results": [
                {"campaign": {"resourceName": "customers/1/campaigns/5", "name": "SG test 2026-10-31 Learning with SG", "biddingStrategyType": "TARGET_CPA"}},
                {"campaign": {"resourceName": "customers/1/campaigns/6", "name": "SG test 2026-10-31 SG-MYTH-WORLD", "biddingStrategyType": "TARGET_SPEND"}}]}
        calls.append(json_body); return 200, {}, {}
    return call


def test_the_goal_becomes_subscribers_and_views_on_the_named_campaign_only():
    """Founder, 2 Dec 2026: 'Change goal to views and subscribers' (80 clicks had cost $0.16)."""
    calls, sent = [], []
    cfg = {**CFG, "run_only": ["SG-MYTH-WORLD"]}
    assert adlaunch.goal(cfg, {}, notify=sent.append, call=_goal_api(calls), token="t") == 0
    body = calls[0]
    assert body["validateOnly"] is True                                    # check-only unless live
    goals = {o["campaignConversionGoalOperation"]["update"]["resourceName"].split("~", 1)[1]: o["campaignConversionGoalOperation"]["update"]["biddable"]
             for o in body["mutateOperations"] if "campaignConversionGoalOperation" in o}
    assert goals == {"DOWNLOAD~APP": False, "SUBMIT_LEAD_FORM~WEBSITE": False, "ENGAGEMENT~YOUTUBE_HOSTED": False, "YOUTUBE_FOLLOW_ON_VIEWS~YOUTUBE_HOSTED": True}   # 31 Dec 2026: subscriptions stay off
    camp = [o["campaignOperation"] for o in body["mutateOperations"] if "campaignOperation" in o]
    assert len(camp) == 1 and camp[0]["update"]["resourceName"] == "customers/1/campaigns/6" and "maximizeConversions" in camp[0]["update"]
    assert set(camp[0]["update"]) == {"resourceName", "maximizeConversions"}            # budget, end date and status untouched
    assert "check passed" in sent[0] and "SG-MYTH-WORLD" in sent[0] and "Learning with SG" not in sent[0]
    assert adlaunch.goal(cfg, {}, notify=sent.append, call=_goal_api(calls), token="t", live=True) == 0 and calls[1]["validateOnly"] is False


def test_the_goal_is_not_changed_without_a_named_campaign_or_without_the_youtube_goals():
    calls, sent = [], []
    assert adlaunch.goal(CFG, {}, notify=sent.append, call=_goal_api(calls), token="t", live=True) == 1 and not calls
    cfg = {**CFG, "run_only": ["SG-MYTH-WORLD"]}
    assert adlaunch.goal(cfg, {}, notify=sent.append, call=_goal_api(calls, [("DOWNLOAD", "APP")]), token="t", live=True) == 1 and not calls
    assert "channel linked" in sent[-1]


def test_resume_keeps_to_run_only():
    """Founder, 10 Dec 2026: 'Resume SG-MYTH ads at $5 a day'; the ended Learning with SG campaign stays off."""
    calls, sent = [], []
    adlaunch.resume({**CFG, "run_only": ["test 2"]}, {}, notify=sent.append, call=_resume_api(calls, [1_000_000, 1_000_000]), token="t")
    assert [op["update"]["resourceName"][-1] for op in calls[0][1]["operations"]] == ["2"]
