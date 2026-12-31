"""Launches the founder's Rs 6,000 YouTube promotion test through the Google Ads API (founder, 31 Oct 2026: "I want to automise step 3").

One Demand Gen campaign per channel (YouTube feed, Shorts and watch pages; the API cannot create classic video campaigns): the channel's
newest public long video, India, Hindi and English, Maximize clicks, Rs 3,000 over 14 days (a daily budget of Rs 215 with an end date),
the channel logo and plain Hinglish lines (budget: content/ads.json budget_per_channel_inr, Rs 2,000 for the USD 50 cap), and a link that opens the channel's Subscribe prompt. Every request goes to Google first in
check-only mode (validateOnly), which spends nothing; only `--live` creates campaigns, once per channel (logs/ads-launch.json). The ads
watch (engine/ads.py) then reports daily and pauses on the founder's rules.

python -m engine.adlaunch            check only: Google validates everything, nothing is created or spent
python -m engine.adlaunch --live     create the campaigns (each channel once)
"""
import base64
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ads, pieces, secrets, slots, telegram
from .config import CHANNELS, ROOT, YOUTUBE_URLS

TEST_DAYS = 14
BUDGET_PER_CHANNEL_INR = 2000                 # founder, 31 Oct 2026: postpaid, at most USD 50 a month with GST; content/ads.json overrides
INDIA, HINDI, ENGLISH = "geoTargetConstants/2356", "languageConstants/1023", "languageConstants/1000"
LINES = {
    "sglearning": {"headlines": ["Paise ki seedhi baat", "Learning with SG", "Aapke paise ki khabar"],
                   "long": ["Paise, naukri aur AI ki badi khabrein, aam bolchaal mein samjho"],
                   "descriptions": ["Har din ek kaam ki baat: EMI, SIP, naukri, AI. Subscribe karo, free hai."]},
    "arthvan": {"headlines": ["Sabut ke saath itihaas", "SG-MYTH-WORLD", "Purani kahaniyan, naye sabut"],
                "long": ["Mahabharat, Dwarka aur Harappa: kahani aur archaeology ke sabut saath saath"],
                "descriptions": ["Kahani bhi, sabut bhi. Har hafte nayi khoj. Subscribe karo, free hai."]},
}
LAUNCHED = "ads-launch.json"
# YouTube feed, Shorts and in-stream only, never Gmail, Discover or partner websites (founder, 31 Oct 2026: "switch both to YouTube only")
YOUTUBE_ONLY = {"channelControls": {"channelConfig": "SELECTED_CHANNELS", "selectedChannels": {
    "youtubeInFeed": True, "youtubeInStream": True, "youtubeShorts": True, "discover": False, "gmail": False, "display": False}}}
YOUTUBE_ONLY_MASK = ",".join(["demand_gen_ad_group_settings.channel_controls.channel_config"] + [
    f"demand_gen_ad_group_settings.channel_controls.selected_channels.{f}"
    for f in ("youtube_in_feed", "youtube_in_stream", "youtube_shorts", "discover", "gmail", "display")])


def best_long(channel: str, root: Path, now_utc: datetime):
    """The channel's newest long video that is already public."""
    longs = [p for p in pieces.list_all(root) if p.channel == channel and p.kind == "long" and p.ids.get("yt_id")
             and not p.ids.get("unlisted") and slots.publish_at(channel, "long", p.publish_day) <= now_utc]
    return max(longs, key=lambda p: p.publish_day) if longs else None


def daily_micros(budget: float) -> str:
    """The test's per-channel budget spread over its days, in micros of the account currency, rounded to cents."""
    return str(int(round(budget / TEST_DAYS, 2) * 1_000_000))


def operations(cid: str, channel: str, video_id: str, logo: bytes, today, n: int, budget: float = BUDGET_PER_CHANNEL_INR) -> list:
    """The mutate operations for one channel's campaign, with temporary ids -n*10-1 ... so channels never collide."""
    rn = lambda kind, k: f"customers/{cid}/{kind}/-{n * 10 + k}"
    name = CHANNELS[channel].display_name
    tag = f"SG test {today.isoformat()} {name}"
    lines = LINES[channel]
    text = lambda xs: [{"text": x} for x in xs]
    end = today + timedelta(days=TEST_DAYS - 1)
    return [
        {"assetOperation": {"create": {"resourceName": rn("assets", 1), "name": f"{tag} logo", "type": "IMAGE",
                                       "imageAsset": {"data": base64.b64encode(logo).decode()}}}},
        {"assetOperation": {"create": {"resourceName": rn("assets", 2), "name": f"{tag} video", "type": "YOUTUBE_VIDEO",
                                       "youtubeVideoAsset": {"youtubeVideoId": video_id}}}},
        {"campaignBudgetOperation": {"create": {"resourceName": rn("campaignBudgets", 3), "name": f"{tag} budget",
                                                "amountMicros": daily_micros(budget),
                                                "deliveryMethod": "STANDARD", "explicitlyShared": False}}},
        {"campaignOperation": {"create": {"resourceName": rn("campaigns", 4), "name": tag, "status": "ENABLED",
                                          "advertisingChannelType": "DEMAND_GEN", "campaignBudget": rn("campaignBudgets", 3),
                                          "targetSpend": {},
                                          "containsEuPoliticalAdvertising": "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING",
                                          "startDateTime": f"{today.isoformat()} 00:00:00", "endDateTime": f"{end.isoformat()} 23:59:59"}}},
        {"adGroupOperation": {"create": {"resourceName": rn("adGroups", 5), "name": f"{tag} group", "campaign": rn("campaigns", 4),
                                         "status": "ENABLED", "demandGenAdGroupSettings": YOUTUBE_ONLY}}},
        # Demand Gen takes location and language on the ad group (31 Oct 2026: Google refused them on the campaign)
        {"adGroupCriterionOperation": {"create": {"adGroup": rn("adGroups", 5), "location": {"geoTargetConstant": INDIA}}}},
        {"adGroupCriterionOperation": {"create": {"adGroup": rn("adGroups", 5), "language": {"languageConstant": HINDI}}}},
        {"adGroupCriterionOperation": {"create": {"adGroup": rn("adGroups", 5), "language": {"languageConstant": ENGLISH}}}},
        {"adGroupAdOperation": {"create": {"adGroup": rn("adGroups", 5), "status": "ENABLED", "ad": {
            "name": f"{tag} ad", "finalUrls": [YOUTUBE_URLS[channel]],
            "demandGenVideoResponsiveAd": {"headlines": text(lines["headlines"]), "longHeadlines": text(lines["long"]),
                                           "descriptions": text(lines["descriptions"]), "videos": [{"asset": rn("assets", 2)}],
                                           "logoImages": [{"asset": rn("assets", 1)}], "businessName": {"text": name[:25]}}}}}},
    ]


def run(root: Path = ROOT, now_utc: datetime | None = None, env=None, live: bool = False, notify=telegram.send, call=ads.call_full,
        token=None, cfg: dict | None = None) -> int:
    now_utc = now_utc or datetime.now(timezone.utc)
    sent = notify

    def notify(text):                                         # also in the run log, so Google's exact answer can be read there
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    if not cid:
        notify("📣 Ads launch: no Google Ads customer ID in content/ads.json yet.")
        return 1
    state_path = Path(root) / "logs" / LAUNCHED
    try:
        launched = json.loads(state_path.read_text())
    except (OSError, ValueError):
        launched = {}
    today = slots.ist(now_utc).date()
    tok = token or ads.access_token(env)
    cur = ads.currency(cid, tok, cfg, call)
    budget = ads.limits(cfg, cur).get("budget_per_channel")
    if not budget:                                     # 31 Oct 2026: a rupee number sent to a USD account became $143 a day
        notify(f"📣 Ads launch: the account is in {cur or 'an unknown currency'} and content/ads.json has no budget for it; nothing launched.")
        return 1
    ops, plan = [], []
    for n, channel in enumerate(("sglearning", "arthvan"), 1):
        if channel in launched:
            continue
        video = best_long(channel, root, now_utc)
        if video is None:
            plan.append(f"{CHANNELS[channel].display_name}: no public long video yet, skipped")
            continue
        logo = (Path(root) / "assets" / "logo" / f"{channel}-320.png").read_bytes()
        ops += operations(cid, channel, video.ids["yt_id"], logo, today, n, budget)
        plan.append(f"{CHANNELS[channel].display_name}: {video.id} (youtu.be/{video.ids['yt_id']})")
    if not ops:
        notify("📣 Ads launch: nothing to launch (" + "; ".join(plan or ["both channels already launched"]) + ").")
        return 0
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                            json_body={"mutateOperations": ops, "validateOnly": not live}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads launch {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:3000]}")
        return 1
    if not live:
        notify(f"📣 Ads launch check passed ✅ (nothing created, nothing spent). Ready to launch {ads.money(cur, budget)} per channel over 14 days ({ads.money(cur, int(daily_micros(budget)) / 1e6)} a day): "
               + "; ".join(plan))
        return 0
    for line in plan:
        for channel in ("sglearning", "arthvan"):
            if line.startswith(CHANNELS[channel].display_name) and "skipped" not in line:
                launched[channel] = {"day": today.isoformat(), "video": line}
    state_path.parent.mkdir(exist_ok=True)
    state_path.write_text(json.dumps(launched, indent=1))
    notify(f"🚀 Ads launched: {ads.money(cur, budget)} per channel over 14 days ({ads.money(cur, int(daily_micros(budget)) / 1e6)} a day), India, Hindi and English; clicks open the Subscribe prompt. "
           + "; ".join(plan) + ". The watch pauses them on your rules and reports daily at 20:30 WAT.")
    return 0


def set_budgets(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None, live: bool = False) -> int:
    """Sets every test campaign's daily budget to the founder's limit in the account currency (31 Oct 2026: they were created at
    $143 a day). Check-only unless live; never resumes a campaign."""
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    cur = ads.currency(cid, tok, cfg, call)
    budget = ads.limits(cfg, cur).get("budget_per_channel")
    if not budget:
        notify(f"📣 Ads budgets: no limit for {cur}; nothing changed.")
        return 1
    rows = ads.search(cid, "SELECT campaign.name, campaign.status, campaign_budget.resource_name, campaign_budget.amount_micros FROM campaign "
                           "WHERE campaign.name LIKE 'SG test %' AND campaign.status != 'REMOVED'", tok, cfg, call)
    only = [str(x).lower() for x in (cfg.get("run_only") or [])]         # founder, 2 Dec 2026: December's ads for SG-MYTH-WORLD only
    if only:
        rows = [r for r in rows if any(x in r["campaign"]["name"].lower() for x in only)]
    ops = [{"campaignBudgetOperation": {"update": {"resourceName": r["campaignBudget"]["resourceName"], "amountMicros": daily_micros(budget)},
                                        "updateMask": "amount_micros"}} for r in rows]
    if not ops:
        notify("📣 Ads budgets: no test campaigns found.")
        return 0
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                            json_body={"mutateOperations": ops, "validateOnly": not live}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads budgets {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
        return 1
    names = ", ".join(f"{r['campaign']['name']} ({r['campaign']['status'].lower()})" for r in rows)
    notify(f"📣 Ads budgets {'set' if live else 'check passed'}: {ads.money(cur, int(daily_micros(budget)) / 1e6)} a day each for {names}. "
           "Campaigns stay paused until the founder says resume.")
    return 0


def resume(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None) -> int:
    """Turns the paused test campaigns back on (founder, 31 Oct 2026: "resume both campaigns with revised limits"), but only a campaign whose
    daily budget is already at or under the founder's limit in the account currency; a campaign still on a bigger budget stays paused."""
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    cur = ads.currency(cid, tok, cfg, call)
    budget = ads.limits(cfg, cur).get("budget_per_channel")
    if not budget:
        notify(f"📣 Ads resume: no limit for {cur}; nothing resumed.")
        return 1
    cap = int(daily_micros(budget))
    rows = ads.search(cid, "SELECT campaign.id, campaign.name, campaign.status, campaign_budget.amount_micros FROM campaign "
                           "WHERE campaign.name LIKE 'SG test %' AND campaign.status = 'PAUSED'", tok, cfg, call)
    only = [str(x).lower() for x in (cfg.get("run_only") or [])]         # founder, 10 Dec 2026: resume SG-MYTH-WORLD only, never the ended Learning campaign
    if only:
        rows = [r for r in rows if any(x in r["campaign"]["name"].lower() for x in only)]
    ok = [r for r in rows if int(r.get("campaignBudget", {}).get("amountMicros", 0)) <= cap]
    held = [r["campaign"]["name"] for r in rows if r not in ok]
    if not ok:
        notify("📣 Ads resume: nothing resumed (" + ("still over the limit: " + ", ".join(held) if held else "no paused test campaigns") + ").")
        return 1 if held else 0
    ops = [{"update": {"resourceName": f"customers/{cid}/campaigns/{r['campaign']['id']}", "status": "ENABLED"}, "updateMask": "status"} for r in ok]
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/campaigns:mutate", tok, json_body={"operations": ops}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads resume FAILED ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
        return 1
    notify(f"▶️ Ads resumed at {ads.money(cur, cap / 1e6)} a day each: " + ", ".join(r["campaign"]["name"] for r in ok)
           + (f". Still paused (budget over the limit): {', '.join(held)}" if held else "")
           + ". The watch pauses them on your rules and reports daily at 20:30 WAT.")
    return 1 if held else 0


def youtube_only(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None, live: bool = False) -> int:
    """Limits every test ad group to YouTube (feed, Shorts, in-stream). Check-only unless live; never changes status or budget."""
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    rows = ads.search(cid, "SELECT ad_group.resource_name, campaign.name FROM ad_group "
                           "WHERE campaign.name LIKE 'SG test %' AND campaign.status != 'REMOVED' AND ad_group.status != 'REMOVED'", tok, cfg, call)
    ops = [{"adGroupOperation": {"update": {"resourceName": r["adGroup"]["resourceName"], "demandGenAdGroupSettings": YOUTUBE_ONLY},
                                 "updateMask": YOUTUBE_ONLY_MASK}} for r in rows]
    if not ops:
        notify("📣 Ads YouTube-only: no test ad groups found.")
        return 1
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                            json_body={"mutateOperations": ops, "validateOnly": not live}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads YouTube-only {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
        return 1
    names = ", ".join(sorted({r["campaign"]["name"] for r in rows}))
    notify(f"📣 Ads YouTube-only {'set' if live else 'check passed'}: {names} now show only on YouTube (feed, Shorts, before videos); "
           "no Gmail, Discover or partner websites.")
    return 0


def extend(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None, live: bool = False) -> int:
    """Moves the test campaigns' end date to content/ads.json run_until (founder, 1 Nov 2026: "continue with ads, don't pause for
    next 3 months"); with run_only (a list of words), only the campaigns whose name holds one of them. Check-only unless live; never
    changes budget or status."""
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    until = cfg.get("run_until")
    if not until:
        notify("📣 Ads end date: no run_until in content/ads.json; nothing changed.")
        return 1
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    rows = ads.search(cid, "SELECT campaign.resource_name, campaign.name, campaign.end_date_time FROM campaign "
                           "WHERE campaign.name LIKE 'SG test %' AND campaign.status != 'REMOVED'", tok, cfg, call)
    only = [str(x).lower() for x in (cfg.get("run_only") or [])]         # founder, 2 Dec 2026: December's ads for SG-MYTH-WORLD only
    if only:
        rows = [r for r in rows if any(x in r["campaign"]["name"].lower() for x in only)]
    ops = [{"campaignOperation": {"update": {"resourceName": r["campaign"]["resourceName"], "endDateTime": f"{until} 23:59:59"},
                                  "updateMask": "end_date_time"}} for r in rows]
    if not ops:
        notify("📣 Ads end date: no test campaigns found.")
        return 1
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                            json_body={"mutateOperations": ops, "validateOnly": not live}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads end date {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
        return 1
    notify(f"📣 Ads end date {'set' if live else 'check passed'}: " + ", ".join(f"{r['campaign']['name']} (was {r['campaign'].get('endDateTime', '?')[:10]})" for r in rows)
           + f" now run until {until}.")
    return 0


CONVERSION_NAME = "ScoreMyBiz free score completed"


def conversion(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None, live: bool = False) -> int:
    """The website conversion the founder's $200 Google Ads credit asks for (founder, 28 Nov 2026: 'yes create the conversion action'):
    one WEBPAGE conversion, 'free score completed' on the ScoreMyBiz home page. Check-only unless live; when it exists, prints the tag ID
    and the event snippet's send_to (public identifiers that go into the site's page, not secrets). Touches no campaign."""
    import re
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    q = ("SELECT conversion_action.resource_name, conversion_action.id, conversion_action.status, conversion_action.tag_snippets "
         f"FROM conversion_action WHERE conversion_action.name = '{CONVERSION_NAME}' AND conversion_action.status != 'REMOVED'")
    rows = ads.search(cid, q, tok, cfg, call)
    if not rows:
        create = {"name": CONVERSION_NAME, "type": "WEBPAGE", "category": "SUBMIT_LEAD_FORM", "status": "ENABLED",
                  "countingType": "ONE_PER_CLICK", "primaryForGoal": True}
        status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                                json_body={"mutateOperations": [{"conversionActionOperation": {"create": create}}], "validateOnly": not live},
                                headers=ads._headers(cfg))
        if status != 200:
            notify(f"📣 Conversion action {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
            return 1
        if not live:
            notify(f"📣 Conversion action check passed: '{CONVERSION_NAME}' (website, lead form, one per click) can be created.")
            return 0
        rows = ads.search(cid, q, tok, cfg, call)
    if not rows:
        notify("📣 Conversion action: not found after creating it; look in Google Ads → Goals → Conversions.")
        return 1
    ca = rows[0].get("conversionAction", {})
    text = json.dumps(ca.get("tagSnippets") or [])
    tag = sorted(set(re.findall(r"AW-\d+", text)))
    send_to = sorted(set(re.findall(r"AW-\d+/[\w-]+", text)))
    notify(f"📣 Conversion action '{CONVERSION_NAME}' ({ca.get('status', '?')}): tag ID {', '.join(tag) or '(not shown yet)'}; "
           f"send_to {', '.join(send_to) or '(not shown yet)'}.")
    return 0 if tag and send_to else 1


GOAL_KEEP = {("YOUTUBE_FOLLOW_ON_VIEWS", "YOUTUBE_HOSTED")}     # follow-on views only (founder, 31 Dec 2026); channel subscriptions stay off


def goal(cfg: dict | None = None, env=None, notify=telegram.send, call=ads.call_full, token=None, live: bool = False) -> int:
    """Turns the run_only test campaign from 'Maximize clicks' to 'Maximize conversions' that counts ONLY YouTube channel
    follow-on views (founder, 31 Dec 2026: subscriptions switched off by hand in Google Ads; earlier, 2 Dec 2026: 'Change goal to views and subscribers', after 80 clicks cost $0.16:
    a fifth of a cent a click buys accidental taps, and in November 41,000 clicks gave 1,500 views). The campaign's other goals
    (app installs, the ScoreMyBiz form) stop being bid for on this campaign only. Check-only unless live; budget, end date,
    status and ads are untouched."""
    sent = notify

    def notify(text):                                         # also in the run log
        print(text, flush=True)
        sent(text)
    cfg = ads.settings() if cfg is None else cfg
    only = [str(x).lower() for x in (cfg.get("run_only") or [])]
    if not only:
        notify("📣 Ads goal: no run_only campaign named in content/ads.json; nothing changed.")
        return 1
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    camps = [r["campaign"] for r in ads.search(cid, "SELECT campaign.resource_name, campaign.name, campaign.bidding_strategy_type FROM campaign "
                                                    "WHERE campaign.name LIKE 'SG test %' AND campaign.status != 'REMOVED'", tok, cfg, call)
             if any(x in r["campaign"]["name"].lower() for x in only)]
    if len(camps) != 1:
        notify(f"📣 Ads goal: expected one campaign for {', '.join(only)}, found {len(camps)}; nothing changed.")
        return 1
    camp = camps[0]
    goals = [r["campaignConversionGoal"] for r in ads.search(
        cid, "SELECT campaign.resource_name, campaign_conversion_goal.resource_name, campaign_conversion_goal.category, campaign_conversion_goal.origin, "
             f"campaign_conversion_goal.biddable FROM campaign_conversion_goal WHERE campaign.resource_name = '{camp['resourceName']}'", tok, cfg, call)]
    have = {(g.get("category"), g.get("origin")) for g in goals}
    if not GOAL_KEEP <= have:
        notify("📣 Ads goal: the account has no YouTube follow-on view goal for this campaign (is the channel linked to "
               "Google Ads?); nothing changed.")
        return 1
    ops = [{"campaignConversionGoalOperation": {"update": {"resourceName": g["resourceName"], "biddable": (g.get("category"), g.get("origin")) in GOAL_KEEP},
                                                "updateMask": "biddable"}} for g in goals]
    ops.append({"campaignOperation": {"update": {"resourceName": camp["resourceName"], "maximizeConversions": {"targetCpaMicros": "0"}},
                                      "updateMask": "maximize_conversions.target_cpa_micros"}})
    status, _h, body = call("POST", f"{ads.API}/customers/{cid}/googleAds:mutate", tok,
                            json_body={"mutateOperations": ops, "validateOnly": not live}, headers=ads._headers(cfg))
    if status != 200:
        notify(f"📣 Ads goal {'FAILED' if live else 'check found problems'} ({status}):\n{secrets.scrub(ads.errors_text(body))[:2000]}")
        return 1
    off = ", ".join(sorted(f"{c} ({o})".lower() for c, o in have - GOAL_KEEP)) or "none"
    notify(f"📣 Ads goal {'set' if live else 'check passed'}: {camp['name']} goes from {camp.get('biddingStrategyType', '?')} to Maximize conversions, "
           f"counting only YouTube follow-on views (no longer bid for on this campaign: {off}). Budget and end date unchanged.")
    return 0


INSPECT = [
    ("campaigns: how each bids and what it is told to count",
     "SELECT campaign.name, campaign.status, campaign.advertising_channel_type, campaign.bidding_strategy_type, campaign.end_date_time, "
     "campaign.primary_status FROM campaign WHERE campaign.name LIKE 'SG test %' AND campaign.status != 'REMOVED'"),
    ("conversion actions in the account (a linked YouTube channel adds subscription and follow-on view actions)",
     "SELECT conversion_action.name, conversion_action.type, conversion_action.category, conversion_action.status, "
     "conversion_action.primary_for_goal, conversion_action.origin FROM conversion_action WHERE conversion_action.status != 'REMOVED'"),
    ("the goals each test campaign may bid for",
     "SELECT campaign.name, campaign_conversion_goal.category, campaign_conversion_goal.origin, campaign_conversion_goal.biddable "
     "FROM campaign_conversion_goal WHERE campaign.name LIKE 'SG test %'"),
    ("the account's default goals",
     "SELECT customer_conversion_goal.category, customer_conversion_goal.origin, customer_conversion_goal.biddable FROM customer_conversion_goal"),
    ("links to other Google products (a YouTube channel link shows here)",
     "SELECT product_link.resource_name, product_link.type FROM product_link"),
    ("data links (YouTube videos or channels)",
     "SELECT data_link.resource_name, data_link.type, data_link.status FROM data_link"),
    ("the ads: where a click goes and which videos they show",
     "SELECT campaign.name, ad_group_ad.ad.type, ad_group_ad.ad.final_urls, ad_group_ad.ad.name FROM ad_group_ad "
     "WHERE campaign.name LIKE 'SG test %' AND ad_group_ad.status != 'REMOVED'"),
]


def inspect(cfg: dict | None = None, env=None, call=ads.call_full, token=None, out=print) -> int:
    """Read-only (founder, 2 Dec 2026: 'Change goal to views and subscribers', then 'yes push' for this look first): what the account
    holds that a subscribers-and-views goal needs. Each question is asked on its own, so one that Google refuses does not hide the
    rest. Changes nothing; nothing is sent to Telegram."""
    cfg = ads.settings() if cfg is None else cfg
    cid = str(cfg.get("customer_id", "")).replace("-", "")
    tok = token or ads.access_token(env)
    for title, query in INSPECT:
        out(f"== {title}")
        try:
            rows = ads.search(cid, query, tok, cfg, call)
        except Exception as e:                                # noqa: BLE001  a refused question is itself an answer
            out(f"   refused: {secrets.scrub(str(e))[:400]}")
            continue
        if not rows:
            out("   (none)")
        for r in rows[:60]:
            out("   " + json.dumps(r, ensure_ascii=False, sort_keys=True)[:600])
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if "--inspect" in argv:
            return inspect()
        if "--goal" in argv:
            return goal(live="--live" in argv)
        if "--conversion" in argv:
            return conversion(live="--live" in argv)
        if "--extend" in argv:
            return extend(live="--live" in argv)
        if "--youtube-only" in argv:
            return youtube_only(live="--live" in argv)
        if "--resume" in argv:
            return resume()
        if "--set-budgets" in argv:
            return set_budgets(live="--live" in argv)
        return run(live="--live" in argv)
    except Exception as e:
        print(f"crashed: {secrets.scrub(str(e))[:2000]}", flush=True)
        telegram.send(f"📣 Ads launch crashed: {secrets.scrub(str(e))[:200]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
