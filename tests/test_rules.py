"""Known answers. Most of these are headlines the system got wrong at least once."""
import json
from datetime import datetime, timezone
from email.utils import formatdate

import pytest
import requests

from policy_radar import __main__ as app
from policy_radar import evaluate, headline, reader, rules

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
TODAY = "Mon, 28 Dec 2026 06:00:00 GMT"


@pytest.mark.parametrize("text,want", [
    ("Union Cabinet approves new scheme", "APPROVED"),
    ("PM announces vision for AI leadership", "ANNOUNCED"),
    ("Ministry invites bids, tender issued for Kavach", "TENDERED"),
    ("Budget allocation of Rs 5,000 cr earmarked", "BUDGETED"),
    ("Analysts believe policy may come soon", "RUMOUR"),
    ("Floating solar loan download", "RUMOUR"),                       # "loa" used to match inside all three words
])
def test_stage(text, want): assert rules.stage(text) == want


@pytest.mark.parametrize("text,want", [
    ("outlay of Rs 24,000 crore approved", 24000), ("a ₹1.27 lakh crore mission", 127000), ("Rs 1.28 lakh-crore plan", 128000),
    ("worth Rs 65,000 cr and Rs 500 cr add-on", 65000), ("no numbers here", None),
])
def test_size(text, want): assert rules.size_crore(text) == want


def test_sector_ignores_page_menus():
    assert rules.event("Credit guarantee scheme for MFI extended", "Railways | Defence | Solar") is None


def test_companies_come_only_from_the_map():
    e = rules.event("Cabinet approves Rs 20,000 crore nuclear SMR mission under atomic energy plan")
    assert e["sector"] == "nuclear" and {c["ticker"] for c in e["companies"]} <= {c["ticker"] for c in rules.sectors()["nuclear"]["companies"]}


def test_scandal_is_never_worth_reading():
    e = rules.event("CBI probe into Rs 20,000 crore railway tender scam")
    assert e["bad_news"] and not rules.worth_reading(e)


def test_amount_must_be_in_the_headline():
    assert not rules.worth_reading(rules.event("Cabinet approves railway station", "nearby: Rs 1 lakh crore plan"))


def test_same_story_counts_once():
    a = rules.event("Cabinet approves Rs 9,000 crore rail freight corridor and wagons", day="2026-12-28")
    b = rules.event("Tender issued for Rs 9,100 crore wagons", day="2026-12-28")
    merged = rules.merge([a, b])
    assert len(merged) == 1 and merged[0]["sources"] == 2 and merged[0]["stage"] == "TENDERED"


@pytest.mark.parametrize("title,date,why", [
    ("Cabinet approves Rs 9,000 crore rail lines", "", "no publish date"),
    ("Cabinet approves Rs 9,000 crore rail lines", "Tue, 20 Jul 2021 12:00:00 GMT", "old news"),
    ("Kavach wins Rs 5,000 crore cricket deal", TODAY, "wrong subject"),
    ("No bidders for Rs 6,000 crore solar tender", TODAY, "not an approval"),
])
def test_bad_headlines_are_held(title, date, why): assert headline.problem(title, date, NOW).startswith(why)


def test_good_headline_passes(): assert headline.problem("Cabinet approves Rs 9,000 crore rail lines", TODAY, NOW) is None
def test_publisher_is_not_news(): assert headline.clean("Rs 5,180 crore investment - indiagazette.com") == "Rs 5,180 crore investment"


def test_score_does_not_get_worse():
    r = evaluate.run()
    assert r["headlines"] == 112 and r["caught"] >= 7 and r["false_alarms"] <= 8


@pytest.mark.parametrize("text,want", [
    ("Rs 1.27 lakh cr outlay", 127000), ("Rs 500 billion plan", 50000), ("₹2 trillion plan", 200000),
])
def test_other_ways_papers_write_rupees(text, want): assert rules.size_crore(text) == want


@pytest.mark.parametrize("text", [
    "Cabinet approved Rs 9,000 crore rail line", "Union Cabinet has approved Rs 9,000 crore rail line",
    "Cabinet gives nod to Rs 9,000 crore rail line", "Cabinet okays Rs 9,000 crore rail plan",
    "Cabinet approves Rs 9,000 crore rail line, to be operational by 2030",      # a plan to open isn't an opening
])
def test_other_ways_papers_say_approved(text): assert rules.stage(text) == "APPROVED"


def test_a_cabinet_that_has_not_decided_is_not_an_approval():
    assert rules.stage("Cabinet may approve Rs 9,000 crore rail line") == "RUMOUR"


def test_an_amount_after_a_dash_is_kept():
    assert headline.clean("Cabinet clears rail corridor - Rs 9,000 crore outlay").endswith("Rs 9,000 crore outlay")


@pytest.mark.parametrize("a,b,events", [("8,400", "8,450", 1), ("9,000", "9,100", 1), ("6,000", "90,000", 2)])
def test_close_amounts_merge_and_distant_ones_do_not(a, b, events):
    made = [rules.event(f"Cabinet approves Rs {x} crore rail wagons", day="2026-12-28") for x in (a, b)]
    assert len(rules.merge(made)) == events


@pytest.mark.parametrize("text,want", [
    ("BEL bags Rs 5,500 crore defence order", "TENDERED"), ("NPCIL awards Rs 12,800 crore nuclear contract", "TENDERED"),
    ("HAL signs Rs 62,000 crore contract for helicopters", "TENDERED"),
    ("Firm wins court order on Rs 6,000 crore land", "RUMOUR"),
    ("Rs 9,000 crore rail line gets Union Cabinet approval", "APPROVED"),
    ("Rs 9,000 crore rail line awaits cabinet nod", "RUMOUR"), ("Cabinet approval likely for Rs 9,000 crore rail line", "RUMOUR"),
])
def test_orders_won_and_approvals_still_pending(text, want): assert rules.stage(text) == want


@pytest.mark.parametrize("text", ["Railways invites bids for Rs 6,000 crore tracks", "Cabinet approves Rs 9,000 crore rail line", "Navy seeks six submarines"])
def test_plurals_and_rail_lines_are_on_the_map(text): assert rules.sector(text)


def test_a_lightning_arrester_is_not_an_arrest():
    assert not rules.event("Rs 12,000 crore plan for arresters and transformers")["bad_news"]
    assert rules.event("Cabinet rejects Rs 9,000 crore railway plan")["bad_news"]


def test_a_date_in_the_future_is_held():
    assert headline.problem("Cabinet approves Rs 9,000 crore rail lines", "2031-01-01", NOW).startswith("wrong date")


def test_live_fails_when_every_feed_is_down(monkeypatch, capsys):
    from policy_radar import __main__ as cli
    def down(*a, **k): raise cli.requests.ConnectionError("down")
    monkeypatch.setattr(cli.requests, "get", down)
    assert cli.main(["live"]) == 1


@pytest.mark.parametrize("text,want", [
    ("CCEA to consider Rs 9,000 crore railway plan", "RUMOUR"),
    ("Navy to issue Rs 50,000 crore submarine tender", "RUMOUR"),
    ("Cabinet approves Rs 9,000 crore railway plan, tender likely in March", "APPROVED"),     # the approval is real, the tender isn't yet
    ("After Cabinet nod, Rs 9,000 crore railway tender to be floated soon", "APPROVED"),
])
def test_a_step_still_to_come_does_not_count(text, want): assert rules.stage(text) == want


@pytest.mark.parametrize("text,want", [
    ("Cabinet approval expected to boost railway jobs", "APPROVED"),
    ("Ministry to open railway tender on Friday", "TENDERED"),
    ("Cabinet approves tender for 60 aircraft", "TENDERED"),
])
def test_a_step_already_taken_still_counts(text, want): assert rules.stage(text) == want


@pytest.mark.parametrize("text", ["Railways invites bids for Rs 9,000 crore Kavach work", "Bids invited for Rs 9,000 crore solar park"])
def test_inviting_bids_is_a_tender(text): assert rules.stage(text) == "TENDERED"


@pytest.mark.parametrize("text", [
    "Cabinet scraps Rs 9,000 crore railway tender", "Govt cancels Rs 9,000 crore solar tender",
    "Ministry withdraws Rs 9,000 crore solar tender", "Navy defers Rs 9,000 crore submarine tender",
])
def test_a_cancelled_tender_is_bad_news(text): assert not rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("text", ["Rs , crore railway plan", "solar pumps for farmers 9 crore"])   # the first crashed the whole run
def test_what_is_not_a_rupee_amount(text): assert rules.size_crore(text) is None


def test_ai_can_remove_but_never_add(monkeypatch):
    def reply(stage, keep):
        r = requests.Response()
        r.status_code, r._content = 200, json.dumps({"content": [{"text": json.dumps([{"i": 0, "stage": stage, "keep": keep, "why": ""}])}]}).encode()
        return lambda *a, **k: r
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    rumour, approved = rules.event("Minister hints at Rs 9,000 crore railway plan"), rules.event("Cabinet approves Rs 9,000 crore railway plan")
    monkeypatch.setattr(requests, "post", reply("APPROVED", True)); reader.review([rumour])
    monkeypatch.setattr(requests, "post", reply("ANNOUNCED", True)); reader.review([approved])
    assert not rules.worth_reading(rumour) and not rules.worth_reading(approved)


def test_rupee_sign_survives_a_feed_that_does_not_name_its_encoding(monkeypatch, capsys):
    r = requests.Response()
    r.status_code, r.encoding = 200, "ISO-8859-1"      # what requests assumes for text/xml with no charset
    r._content = f"<rss><item><title>Cabinet approves ₹9,000 crore railway line</title><pubDate>{formatdate()}</pubDate></item></rss>".encode()
    monkeypatch.setattr(requests, "get", lambda *a, **k: r)
    monkeypatch.setattr(app, "FEEDS", ["https://example.com/rss"])
    app.live()
    assert "Rs 9,000 crore" in capsys.readouterr().out


@pytest.mark.parametrize("text,want", [
    ("Cabinet approves Rs 20,000-25,000 crore railway plan", 20000), ("Cabinet approves ₹20,000 crore to ₹25,000 crore railway plan", 20000),
    ("Outlay of Rs 4,000 to 6,000 crore", 4000), ("Rs 1-1.5 lakh crore plan", 100000), ("Rs 1.2–1.5 lakh crore plan", 120000),
    ("Cost up from Rs 500 crore to Rs 9,000 crore", 9000), ("Rs 2026-27 budget", None),
])
def test_a_range_counts_as_its_lower_end(text, want): assert rules.size_crore(text) == want


@pytest.mark.parametrize("text", [
    "Cabinet Committee on Economic Affairs approves Rs 9,000 crore railway line", "DAC clears Rs 50,000 crore defence deals", "DAC nod for Rs 50,000 crore missile buy",
    "Defence Acquisition Council approves Rs 79,000 crore defence proposals", "Cabinet gives green light to Rs 9,000 crore railway project",
    "Rs 9,000 crore railway line approved by Union Cabinet", "Rs 9,000 crore railway line approved by the Cabinet",
])
def test_the_bodies_that_approve_go_by_several_names(text): assert rules.stage(text) == "APPROVED"


@pytest.mark.parametrize("text", [
    "DAC to clear Rs 50,000 crore defence deals", "Defence Acquisition Council may approve Rs 79,000 crore defence proposals", "Awaiting DAC nod for Rs 50,000 crore missile buy",
    "PM to inaugurate Rs 9,000 crore railway project tomorrow", "Rs 9,000 crore railway line to be inaugurated in March", "PM will inaugurate Rs 9,000 crore solar park",
])
def test_an_opening_or_approval_still_to_come_does_not_count(text): assert not rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("text", ["High Court stays Rs 9,000 crore railway tender", "HC stays award of Rs 9,000 crore solar tender", "Supreme Court has stayed Rs 9,000 crore railway tender"])
def test_a_tender_stopped_by_a_court_is_bad_news(text): assert rules.event(text)["bad_news"]


def test_says_when_the_ai_skipped_a_headline(monkeypatch):
    monkeypatch.setattr(evaluate.reader, "review", lambda events: len(events) - 2)
    assert "the AI check skipped 2 headlines" in evaluate.report(evaluate.run(ai=True))
    assert "AI check" not in evaluate.report(evaluate.run())


@pytest.mark.parametrize("text", [
    "Union Cabinet on Wednesday approved Rs 9,000 crore rail corridor", "Cabinet today approves Rs 9,000 crore rail corridor", "Cabinet, chaired by PM Modi, approves Rs 9,000 crore rail corridor",
    "Cabinet panel approves Rs 9,000 crore rail corridor", "CCS clears Rs 9,000 crore missile deal", "Cabinet greenlights Rs 9,000 crore submarine project",
    "Cabinet gives go-ahead to Rs 9,000 crore submarine project", "DAC accords AoN for Rs 79,000 crore defence buys",
])
def test_more_ways_to_write_an_approval(text):
    assert rules.stage(text) == "APPROVED"


@pytest.mark.parametrize("text", ["Railways seeks CCEA approval for Rs 9,000 crore rail corridor", "Railway ministry awaits CCEA nod", "No Cabinet approval for Rs 9,000 crore railway project",
                                  "Rs 9,000 crore solar work began without Cabinet approval, says CAG", "Cabinet on Wednesday discussed Rs 9,000 crore rail corridor"])
def test_an_approval_that_is_missing_is_not_an_approval(text):
    assert rules.stage(text) != "APPROVED"


@pytest.mark.parametrize("text, crore", [("Rs 1.27 lakh crores", 127000), ("Rs 1.27 lac crore", 127000), ("₹1.27 trn", 127000), ("₹1.27 tn", 127000), ("Rs 1.27L crore", 127000),
                                         ("Rs 9K crore", 9000), ("Rupees 9,000 crore", 9000), ("a project worth 9,000 crore", 9000), ("11.4 lakh workers, 9 crore farmers", None)])
def test_more_ways_to_write_an_amount(text, crore):
    assert rules.size_crore(text) == crore


@pytest.mark.parametrize("text", ["HAL gets Rs 62,000 crore order for fighter jets", "Defence ministry signs Rs 9,000 crore deal for missiles", "Ministry places Rs 9,000 crore order with BDL",
                                  "NHPC invites EPC bids for Rs 9,000 crore solar project"])
def test_more_ways_to_write_an_order(text):
    assert rules.stage(text) == "TENDERED"


def test_a_tax_order_is_not_an_order():
    assert rules.stage("RVNL gets Rs 9,000 crore tax demand order") == "RUMOUR" and rules.stage("RVNL gets Rs 900 crore GST penalty order") == "RUMOUR"


@pytest.mark.parametrize("text", ["Supreme Court quashes Rs 9,000 crore railway tender", "Railways annuls Rs 9,000 crore wagons tender", "Railways terminates Rs 9,000 crore contract",
                                  "CAG flags irregularities in Rs 9,000 crore railway tender", "Cabinet revokes approval for Rs 9,000 crore railway project"])
def test_more_ways_a_deal_goes_wrong(text):
    e = rules.event(text + " railway"); assert e["bad_news"] and not rules.worth_reading(e)


@pytest.mark.parametrize("text, held", [("Pakistan cabinet approves Rs 900 billion railway project", True), ("Nepal Cabinet approves Rs 90 billion transmission line", True), ("Federal cabinet approves Rs 900 billion solar plan", True),
                                        ("Cabinet approves Rs 9,000 crore Nepal transmission line", False), ("Union Cabinet approves Rs 9,000 crore rail corridor", False)])
def test_another_country_that_uses_rupees(text, held):
    now = datetime(2027, 1, 1, tzinfo=timezone.utc); assert bool(headline.problem(text, "2027-01-01", now)) is held


@pytest.mark.parametrize("text, crore", [
    ("Cabinet approves Rs 500 crore railway line; rail budget is Rs 2.65 lakh crore", 500),
    ("Rs 2.65 lakh crore rail budget: Cabinet approves Rs 500 crore railway line", 500),
    ("Cabinet approves Rs 9,000 crore railway line, while Rs 20,000 crore plan waits", 9000),
    ("Rs 9,000 crore railway line: Cabinet gives nod", 9000),                       # the amount and the approval are in different parts
    ("Cabinet approves two railway projects worth Rs 65,000 cr and Rs 500 cr", 65000)])
def test_background_amounts_are_not_what_was_approved(text, crore):
    e = rules.event(text); assert e["size_crore"] == crore and rules.worth_reading(e) is (crore >= 5000)


@pytest.mark.parametrize("headline", [
    "BEL hopes to bag Rs 30,000 crore missile order",
    "BEL expects to win Rs 30,000 crore defence order",
    "BEL likely to bag Rs 30,000 crore missile order",
    "MoD to sign Rs 9,000 crore missile contract",
    "Railways plans Rs 9,000 crore Vande Bharat tender",
    "Railways demands Rs 3 lakh crore budget allocation",
    "Railways likely to get Rs 3 lakh crore budget allocation",
    "Once operational, Rs 9,000 crore rail line will cut travel time",
    "Rs 9,000 crore rail line not yet operational",
    "Rs 9,000 crore solar plant non-operational for two years",
    "One year after Cabinet approval, Rs 9,000 crore solar scheme yet to take off",
    "Rs 9,000 crore solar scheme yet to be cleared by Cabinet",
    "Ministry seeks approval from Cabinet for Rs 9,000 crore solar scheme",
    "CAG flags Rs 9,000 crore loss in solar scheme approved by Cabinet",
])
def test_hopes_plans_and_old_approvals_are_not_steps_taken(headline): assert not rules.worth_reading(rules.event(headline))


@pytest.mark.parametrize("headline, stage", [
    ("Cabinet's nod to Rs 9,000 crore solar scheme", "APPROVED"),
    ("Rs 9,000 crore solar scheme gets Cabinet's approval", "APPROVED"),
    ("Rs 9,000 crore solar scheme receives approval from Cabinet", "APPROVED"),
    ("Rs 9,000 crore solar scheme cleared by Union Cabinet", "APPROVED"),
    ("Union Cabinet has given its approval to Rs 9,000 crore solar scheme", "APPROVED"),
    ("Cabinet decisions: Rs 9,000 crore solar scheme approved", "APPROVED"),
    ("Cabinet approves 9,000 crore solar scheme", "APPROVED"),
    ("Cabinet approves Rs 90,000 million solar scheme", "APPROVED"),
    ("BEL shares jump after winning Rs 9,000 crore defence order", "TENDERED"),
    ("Defence Ministry inks Rs 9,000 crore pact for missiles", "TENDERED"),
    ("Govt earmarks Rs 9,000 crore for green hydrogen", "BUDGETED"),
    ("Govt sanctions Rs 9,000 crore for green hydrogen", "BUDGETED"),
    ("NTPC commissions Rs 9,000 crore solar plant", "IMPLEMENTED"),
])
def test_more_ways_of_writing_a_step_taken(headline, stage):
    e = rules.event(headline); assert (e["stage"], e["size_crore"]) == (stage, 9000) and rules.worth_reading(e)


@pytest.mark.parametrize("headline", [
    "Cabinet approves Rs 500 crore solar scheme to attract Rs 50,000 crore investment",
    "Cabinet approves solar scheme with Rs 500 crore outlay, to draw Rs 50,000 crore investment",
    "Cabinet approves Rs 500 crore solar scheme, will save Rs 30,000 crore in imports",
])
def test_money_a_scheme_hopes_to_bring_in_is_not_its_size(headline): assert rules.event(headline)["size_crore"] == 500


@pytest.mark.parametrize("headline, size", [
    ("Cabinet approves solar scheme to attract Rs 50,000 crore investment", 50000),      # the only amount there is
    ("Cabinet approves 11.4 crore gas connections", 11.4),
    ("Solar scheme reaches 9 crore farmers", None),
])
def test_other_amounts_are_read_as_before(headline, size): assert rules.size_crore(headline) == size or rules.headline_size(headline) == size


def test_the_word_plan_before_a_tender_does_not_cancel_it():
    assert rules.stage("Solar plan: SECI issues Rs 9,000 crore tender") == "TENDERED"


@pytest.mark.parametrize("text", [
    "Cabinet gives green signal to Rs 9,000 crore rail corridor", "Cabinet gives go ahead to Rs 9,000 crore rail corridor", "Cabinet gives thumbs up to Rs 9,000 crore rail corridor",
    "Cabinet passes Rs 9,000 crore rail corridor proposal", "Rs 9,000 crore rail corridor gets green light from Cabinet", "Cabinet clearance for Rs 9,000 crore rail corridor"])
def test_six_more_words_for_an_approval(text): assert rules.stage(text) == "APPROVED"


@pytest.mark.parametrize("text", [
    "Cabinet approval not needed for Rs 9,000 crore rail corridor: minister", "Cabinet clearance awaited for Rs 9,000 crore rail corridor", "Seeks Cabinet clearance for Rs 9,000 crore rail corridor",
    "Operational efficiency: Railways saves Rs 9,000 crore on locomotive fuel", "Railway operational losses at Rs 9,000 crore", "SBI notified of Rs 9,000 crore solar loan default",
    "Railways awarded best PSU; Rs 9,000 crore capex planned", "Scientist awarded for missile work; Rs 9,000 crore programme"])
def test_the_same_words_in_another_sense(text): assert rules.stage_rank(rules.stage(text)) < rules.stage_rank("APPROVED")


@pytest.mark.parametrize("text, stage", [("Solar park now operational", "IMPLEMENTED"), ("Metro rail contract awarded to L&T", "TENDERED"), ("New solar rules notified", "APPROVED")])
def test_the_usual_sense_still_counts(text, stage): assert rules.stage(text) == stage


def test_a_tender_nobody_bid_for_is_held():
    assert headline.problem("Tender for Rs 9,000 crore transmission line gets no bids", "2027-01-01", datetime(2027, 1, 1, tzinfo=timezone.utc)).startswith("not an approval")


def kept(title):
    e = rules.event(headline.clean(title)); return not headline.problem(title, TODAY, NOW) and rules.worth_reading(e)


@pytest.mark.parametrize("title", [
    "Cabinet has approved Rs 6 lakh crore of rail projects in 5 years: Vaishnaw", "In 10 years, Cabinet approved Rs 9 lakh crore rail projects: Vaishnaw",
    "Railways has awarded contracts worth Rs 90,000 crore since 2014", "Cabinet approved Rs 20,000 crore nuclear mission last year but not a rupee spent",
    "One year of Rs 20,000 crore nuclear mission approved by Cabinet: what has changed", "Solar PLI: Only Rs 24 crore of Rs 24,000 crore disbursed",
    "Cabinet approves closure of Rs 9,000 crore solar scheme", "Cabinet approves cut in solar subsidy outlay to Rs 9,000 crore", "Cabinet approves sale of stake in railway PSU for Rs 9,000 crore",
    "Railway bonus: Cabinet approves Rs 9,000 crore", "Siemens loses Rs 9,000 crore railway tender",
    "China's cabinet approves Rs 2 lakh crore nuclear reactors", "Israel cabinet approves Rs 9,000 crore defence deal with India", "UK MoD awards Rs 9,000 crore contract to BAE",
    "Cabinet approval for Rs 9,000 crore solar scheme expected next week", "Cabinet nod for Rs 9,000 crore solar scheme soon", "Why hasn't the Cabinet approved the Rs 9,000 crore solar scheme?",
    "Investors gain Rs 9 lakh crore as Cabinet approves railway project", "HAL order book swells to Rs 1.9 lakh crore as defence contracts awarded", "RVNL wins Rs 200 crore railway order, order book at Rs 90,000 crore"])
def test_looking_back_cuts_other_countries_and_market_numbers_are_not_new_money(title): assert not kept(title)


@pytest.mark.parametrize("title", [
    "DAC clears Rs 67,000 crore proposals, including MALE drones", "MoD signs Rs 62,370 crore deal with HAL for 97 Tejas Mk1A jets", "HAL gets Rs 62,370 crore contract for 97 Tejas fighters",
    "Karnataka Cabinet clears Rs 15,000 crore metro line", "FM allocates Rs 2.52 lakh crore for railways", "Budget 2027: Railways gets Rs 2.65 lakh crore capex",
    "Adani wins Rs 9,000 crore green hydrogen bid", "RVNL shares jump 5% after Rs 9,000 crore order win from railways", "Cabinet approves Rs 9 thousand crore rail line"])
def test_more_real_steps_are_kept(title): assert kept(title)


@pytest.mark.parametrize("title", [
    "Cabinet nod to Rs 9,000 crore solar scheme expected to create 5 lakh jobs", "Cabinet approves Rs 9,000 crore solar scheme announced last year", "Cabinet nod for Rs 9,000 crore rail line, work to begin soon",
    "Cabinet approves Rs 9,000 crore railway line to be built in 5 years", "Cabinet approves Rs 9,000 crore solar scheme, biggest since 2019", "Cabinet clears Rs 9,000 crore submarine deal with German firm",
    "India signs Rs 63,000 crore Rafale Marine fighter deal with France", "Cabinet approves Rs 9,000 crore rail line to cut travel time", "HAL wins Rs 62,000 crore fighter order, order book crosses Rs 2 lakh crore"])
def test_the_new_filters_leave_real_news_alone(title): assert kept(title)


def test_check_says_why_a_headline_is_held_back(capsys):
    app.main(["check", "Pakistan cabinet approves Rs 9,000 crore solar scheme"]); out = capsys.readouterr().out
    assert "another country" in out and "worth reading" not in out


@pytest.mark.parametrize("how", [lambda t: t.replace(" ", "\u00a0"), lambda t: t.replace(" ", "  "), lambda t: t.replace(" ", " \u200b"), lambda t: t.replace("₹", "&#8377;").replace(" ", "&nbsp;"),
                                 lambda t: t.replace("₹", "&amp;#8377;"), lambda t: t.replace("-", "\u2011"), lambda t: t.replace("Cabinet", "\u2018Cabinet\u2019")])
def test_invisible_characters_from_a_feed_change_nothing(how):
    for title in ("Cabinet approves ₹23,437-crore railway multitracking projects", "Union Cabinet clears ₹9,000 crore green hydrogen plan - Mint"):
        assert kept(title) and kept(how(title)), ascii(how(title))


@pytest.mark.parametrize("title", [
    "Budget 2027: Railways gets record Rs 2.9 lakh crore capex", "Railways gets Rs 2.9 lakh crore in Budget 2027", "Railways allocated Rs 2.9 lakh crore in Union Budget", "Budget 2027: Rs 2.9 lakh crore for railways, focus on Kavach",
    "Defence budget hiked 15% to Rs 7.8 lakh crore", "Defence allocation raised to Rs 7.8 lakh crore in Budget", "FM sets aside Rs 20,000 crore for nuclear mission", "Cabinet raises outlay for solar PLI to Rs 24,000 crore",
    "Cabinet OKs Rs 9,000 crore railway project", "Cabinet nods to Rs 9,000 crore railway project", "Union Cabinet has on Friday approved Rs 9,000 crore railway line", "Cabinet led by PM Modi approves Rs 9,000 crore railway project",
    "Cabinet meeting: Rs 9,000 crore railway project approved", "Cabinet approves two multi-tracking projects worth Rs 24,634 cr", "Cabinet approves Rs 9,000 crore viability gap funding for battery energy storage"])
def test_budget_day_and_more_ways_to_say_approved(title): assert kept(title)


@pytest.mark.parametrize("title", [
    "Cabinet approval not given for Rs 9,000 crore railway project", "Cabinet nod sought to Rs 9,000 crore railway project", "Fact check: Cabinet approved Rs 9,000 crore railway project? No",
    "Tender for Rs 9,000 crore submarine deal likely by March", "Rs 9,000 crore solar tender undersubscribed", "Solar tender worth Rs 9,000 crore gets poor response", "Cabinet may double outlay of green hydrogen mission to Rs 40,000 crore",
    "Cabinet meeting: Rs 9,000 crore railway project likely to be approved", "Budget 2027: Rs 2.9 lakh crore for railways expected", "Budget 2027: Railways may get Rs 2.9 lakh crore", "Defence budget likely to be raised to Rs 7.8 lakh crore",
    "Railways to be allocated Rs 2.9 lakh crore in Budget", "Pakistan hikes defence budget to Rs 2.5 trillion", "Pakistan defence budget hiked to Rs 2.5 trillion"])
def test_hopes_before_the_budget_and_unwanted_tenders_are_not_money(title): assert not kept(title)


def test_a_row_of_growing_amounts_is_not_one_event():
    lines = [("Koderma", 6400), ("Ballari", 7900), ("Ratlam", 9800), ("Wardha", 12200)]
    merged = rules.merge([rules.event(f"Cabinet approves Rs {n:,} crore {place} rail line", day="d") for place, n in lines])
    assert [(e["sources"], e["size_crore"]) for e in merged] == [(2, 7900), (2, 12200)]


@pytest.mark.parametrize("title", [
    "Adani bags Rs 25,000 crore transmission project", "PowerGrid wins transmission project worth Rs 9,000 crore", "BHEL receives letter of award worth Rs 9,000 crore from NPCIL", "Cabinet gives final nod for Rs 9,000 crore solar plan",
    "Cabinet extends PM E-Drive electric vehicle scheme, hikes outlay to Rs 15,000 crore", "Capex for railways raised to Rs 3.1 lakh crore in Budget", "Cabinet approves railway line at cost of 9,000 crore rupees", "Cabinet approves railway line costing 9,000 crore"])
def test_project_wins_and_other_real_steps_are_kept(title): assert kept(title)


@pytest.mark.parametrize("title", [
    "EFC clears Rs 9,000 crore solar scheme, Cabinet approval next", "Ahead of Cabinet approval, Rs 9,000 crore solar scheme faces hurdles", "Solar stocks jump on hopes of Cabinet nod for Rs 9,000 crore scheme",
    "Tender for Rs 9,000 crore railway line to be floated next month", "Railways extends bid deadline for Rs 9,000 crore tender", "CCI probes Rs 9,000 crore railway tender", "Parliament panel questions Rs 9,000 crore tender for railway wagons",
    "Rs 9,000 crore railway tender: Bidders raise concerns", "Cabinet approves railway scheme, Rs 9,000 crore fraud unearthed elsewhere", "Railways saves Rs 9,000 crore as Cabinet approves new policy",
    "Railways revenue up as Cabinet approves Rs 200 crore line, earns Rs 9,000 crore", "A year of the Rs 9,000 crore solar scheme approved by Cabinet", "Throwback: when Cabinet approved Rs 9,000 crore solar scheme",
    "Developer wins approval for Rs 9,000 crore solar project", "Firm secures loan for Rs 9,000 crore solar project"])
def test_steps_still_to_come_and_trouble_are_not_money(title): assert not kept(title)


@pytest.mark.parametrize("title, held", [
    ("Cabinet approved Rs 9,000 crore railway line in 2023, work yet to begin", True), ("Railway line approved by Cabinet in 2019 now costs Rs 9,000 crore", True), ("Railways awarded contracts worth Rs 9,000 crore in FY26", True),
    ("Cabinet approves Rs 9,000 crore railway line, to open in 2030", False), ("Cabinet approved Rs 9,000 crore solar scheme in 2026", False), ("Railways awarded contracts worth Rs 9,000 crore in FY27", False),
    ("Cabinet approves Rs 9,000 crore solar scheme launched in 2019", False), ("Cabinet approved Rs 9,000 crore in 2025-26 for railway line", True)])
def test_an_approval_dated_in_an_earlier_year_is_old(title, held):
    now = datetime(2026, 12, 20, tzinfo=timezone.utc); assert bool(headline.problem(title, "2026-12-19", now)) is held


def test_transmission_is_not_a_mission():
    assert rules.stage("Power transmission losses fall") == "RUMOUR" and rules.stage("Green hydrogen mission") == "ANNOUNCED"


# Real headlines from 2025 and 2026, found with a web search, that were misread or dropped
@pytest.mark.parametrize("text,stage,size", [
    ("Union Cabinet of India Approves ₹23,437 Crore Railway Projects to Boost Capacity", "APPROVED", 23437),
    ("Cabinet approves ₹24,000-crore rail expansion projects in four states", "APPROVED", 24000),
    ("Cabinet shows greenlight to expand Delhi-Ambala rail corridor at Rs 5,983 crore", "APPROVED", 5983),
    ("Cabinet approves Rs 5,801-cr Lucknow Metro expansion", "APPROVED", 5801),
    ("Defence Panel Clears Rs 2.12 Lakh Cr Arms Proposals", "APPROVED", 212000),
    ("Defence Ministry clears ₹1.1 lakh crore military acquisitions, 98% sourcing from India", "APPROVED", 110000),
    ("Def Ministry clears Rs 1.10L cr proposals for armed forces", "APPROVED", 110000),
    ("Rs 4,666 crore defence push: MoD inks contracts for new torpedoes for Navy, CQB carbines for forces", "TENDERED", 4666),
    ("RVNL Invites Rs. 2.97 bn Bid for Kolkata Metro Purple Line", "TENDERED", 297),
    ("MMRDA seeks bids for Mumbai Metro Line 2B works", "TENDERED", None),
    ("POWERGRID wins INR 430.67 crore transmission project under tariff-based competitive bidding", "TENDERED", 430.67),
    ("India signs 19.9 billion rupees defence deal with Mazagon Dock Shipbuilders", "TENDERED", 1990),
    ("Defence Budget Soars to ₹7.85 Lakh Crore; Big Bets on Electronics & Railways", "BUDGETED", 785000),
    ("Indian Railways receives Rs 2.81L crore in Union Budget 2026", "BUDGETED", 281000),
    ("Cabinet Approves Ambitious IndiaAI Mission to Strengthen the AI Innovation Ecosystem", "APPROVED", None),
])
def test_real_headlines_that_were_misread(text, stage, size):
    e = rules.event(text)
    assert e and e["stage"] == stage and e["size_crore"] == (pytest.approx(size) if size else None)


@pytest.mark.parametrize("text", [
    "MoD awaits Cabinet nod for Rs 62,000 crore Tejas deal", "Defence Ministry approval awaited for Rs 30,000 crore missile order",
    "MoD to clear Rs 70,000 crore submarine deal next week", "Defence Ministry yet to approve Rs 30,000 crore drone and missile plan",
    "Defence Ministry clears dues of Rs 6,000 crore to HAL", "Defence Ministry clears air on Rs 9,000 crore missile row",
    "Finance Ministry Clears 70,000 Crore Project-75I Submarine Deal for Indian Navy", "India nears Rs 80,000 crore submarine deal",
])
def test_defence_steps_that_are_not_approvals(text): assert not rules.worth_reading(rules.event(text))


# More real headlines from a web search on 2 January 2027
@pytest.mark.parametrize("text,sector,stage,size", [
    ("Cabinet approves Rs 14,500 crore Viability Gap Funding scheme for development of 92 GWh Grid-Scale Energy Storage Systems", "renewables", "APPROVED", 14500),
    ("Indian Railways: 3 multitracking projects worth Rs 10,783 cr okayed", "railways", "APPROVED", 10783),
    ("Rs 20,804-crore rail expansion approved", "railways", "APPROVED", 20804),
    ("Capital acquisition proposals worth Rs 1.10 lakh crore for defence forces cleared", "defense", "APPROVED", 110000),
    ("NCT clears Rs 9,980 crore transmission schemes in Eastern and Western regions", "power_grid", "APPROVED", 9980),
    ("POWERGRID gets Rs 31,427 crore Leh transmission scheme to evacuate 7.5 GW renewable power", "power_grid", "TENDERED", 31427),
    ("Cabinet extends Jal Jeevan Mission, boosts outlay to Rs 8.69 lakh crore", "water_infra", "BUDGETED", 869000),
])
def test_more_real_headlines_that_were_misread(text, sector, stage, size):
    e = rules.event(text)
    assert e and (e["sector"], e["stage"]) == (sector, stage) and e["size_crore"] == pytest.approx(size) and rules.worth_reading(e)


@pytest.mark.parametrize("text", [
    "Rs 9,000 crore solar project yet to be approved", "Rs 9,000 crore rail project not approved", "Rs 9,000 crore metro project may be cleared", "Rs 9,000 crore solar dues cleared",
    "Rs 9,000 crore loan for Chennai Metro approved", "Why the Rs 9,000 crore rail project was never approved", "Rs 9,000 crore solar project to get approved", "How was the Rs 9,000 crore solar project cleared",
    "Ladakh gets Rs 9,000 crore transmission scheme proposal", "NCT to clear Rs 9,980 crore transmission schemes", "Rs 9,000 crore solar project awaits nod, land cleared", "Rs 9,000 crore railway line: half of land cleared",
])
def test_an_approval_with_nobody_named_has_to_be_plain(text): assert not rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("text,sector,stage,size", [
    ("Cabinet Approves INR 22,919 Cr PLI Scheme For Electronics Components", "electronics_semis", "APPROVED", 22919),
    ("PLI booster: Cabinet approves Rs 22,919 cr Electronics Component Manufacturing Scheme", "electronics_semis", "APPROVED", 22919),
    ("Government signs mega deal for 97 Tejas Mark 1A jets worth Rs 62,370 crore", "defense", "TENDERED", 62370),
    ("Govt seals Rs 62,000-cr contract with HAL to procure 97 Tejas jets for IAF", "defense", "TENDERED", 62000),
    ("Govt inks deal with HAL for procurement of 97 Tejas Mark 1A jets worth Rs 62,370 crore for IAF", "defense", "TENDERED", 62370),
    ("Rs 24,000 crore order: Multibagger railways wagon company and Bharat Heavy Electricals Limited inks contract with Indian Railways", "railways", "TENDERED", 24000),
    ("BHEL, Titagarh Wagons shares in demand on receiving Rs 9,600 crore Vande Bharat trains order from Railways", "railways", "TENDERED", 9600),
])
def test_contracts_and_component_schemes_from_real_headlines(text, sector, stage, size):
    e = rules.event(text)
    assert e and (e["sector"], e["stage"], e["size_crore"]) == (sector, stage, size) and rules.worth_reading(e)


@pytest.mark.parametrize("text", [
    "Govt to sign deal for 97 Tejas jets worth Rs 62,370 crore", "Government yet to ink deal for Tejas jets worth Rs 62,370 crore", "India signs loan deal for Chennai Metro worth Rs 9,000 crore",
    "Govt may seal Rs 62,000 crore contract with HAL for Tejas jets", "HAL hopes of receiving Rs 62,000 crore Tejas order", "Govt signs deal to end Rs 9,000 crore metro row",
])
def test_deals_that_are_not_contracts_yet(text): assert not rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("title, stage, crore", [
    ("Union Budget: Defence soars to Rs 7.85 lakh crore, big bets on electronics, biopharma and railways", "BUDGETED", 785000), ("Budget 2026: Defence gets all-time high of Rs 7.85 lakh crore after 15% jump - where the money goes", "BUDGETED", 785000),
    ("Union Budget 2026-27: Defence allocation set at ₹7.85 lakh crore, up from ₹6.81 lakh crore last year", "BUDGETED", 785000), ("Budget 2026: Defence spending gets massive ₹7.84 lakh crore boost after Operation Sindoor", "BUDGETED", 784000),
    ("Ministry of Defence approves Rs 9,500 crore missile purchase", "APPROVED", 9500), ("Cabinet clears Rs 13,040 crore rail, highway projects across four states", "APPROVED", 13040),
    ("Cabinet approves major rail and highway projects worth over ₹48,000 crore to boost connectivity, growth", "APPROVED", 48000), ("BHEL Wins Rs 51,456 mn Power Grid Transformer Contract", "TENDERED", 5145.6)])
def test_real_headlines_from_2026_that_were_dropped_or_misread(title, stage, crore):
    assert headline.wrong_kind(title) is None; e = rules.event(headline.clean(title)); assert (e["stage"], e["size_crore"]) == (stage, pytest.approx(crore)) and rules.worth_reading(e)


@pytest.mark.parametrize("title", [
    "Budget 2027: Defence likely to get Rs 8.5 lakh crore", "Budget 2027: Defence allocation expected to be set at Rs 8.5 lakh crore", "Budget 2027: Railways seeks Rs 3 lakh crore boost", "Budget 2027: Will defence get Rs 8.5 lakh crore?", "Budget wish list: defence spending must get Rs 9 lakh crore boost",
    "Defence exports soar to Rs 30,000 crore ahead of Budget", "Ministry of Defence denies approving Rs 9,500 crore missile purchase", "Proposal for Rs 9,500 crore missiles sent to Ministry of Defence", "Ministry of Defence clears dues of Rs 9,500 crore to missile makers", "Awaits Ministry of Defence approval: Rs 9,500 crore missile plan",
    "Budget 2027: Railway stocks gain as sector may get Rs 3 lakh crore", "Budget expectations: defence allocation set to cross Rs 8 lakh crore", "Budget 2027: Defence firm HAL gets Rs 9,000 crore in market value"])
def test_hopes_before_a_budget_are_not_money(title): assert not rules.worth_reading(rules.event(headline.clean(title)))


NEW_YEAR, JAN_2 = "Fri, 01 Jan 2027 06:00:00 GMT", datetime(2027, 1, 2, tzinfo=timezone.utc)
@pytest.mark.parametrize("title", [
    "Defence Ministry gets record Rs 7.85 lakh crore budget in 2026", "Defence Ministry's 2026 review highlights record production, exports, Rs 7.85 lakh crore budget", "YEAR END REVIEW 2026: MINISTRY OF DEFENCE", "Year-End Review 2026: DAC cleared Rs 9.72 lakh crore of defence buys",
    "2026 year-ender: Cabinet approved Rs 90,000 crore rail projects", "Year in review: DAC cleared Rs 3 lakh crore defence deals", "Railways in 2026: Rs 2 lakh crore projects approved", "Flashback 2026: Cabinet approves Rs 9,000 crore solar scheme",
    "Top 10 defence deals of 2026: MoD signs Rs 62,370 crore contract with HAL", "Looking back at 2026: Cabinet approves Rs 1.27 lakh crore Semicon 2.0"])
def test_reviews_of_the_year_are_not_new_approvals(title): assert (headline.problem(title, NEW_YEAR, JAN_2) or "").startswith("looks back")


@pytest.mark.parametrize("title", [
    "Cabinet approves Rs 9,000 crore rail line, to be ready by year-end", "Cabinet approves Rs 9,000 crore solar scheme launched in 2026", "Cabinet approves Rs 9,000 crore solar scheme after review", "Budget 2027: Railways gets record Rs 3 lakh crore", "Cabinet approves Rs 9,000 crore metro line for completion in 2030",
    "First Cabinet meeting of 2027: Rs 9,000 crore rail line approved"])
def test_new_approvals_in_january_still_get_through(title): assert headline.problem(title, NEW_YEAR, JAN_2) is None


@pytest.mark.parametrize("title, stage, crore", [      # the first six are real
    ("Union Budget 2026: Defence budget pegs at Rs 7.85 lakh crore, capital expenditure allocation up by 24%", "BUDGETED", 785000), ("Union Budget 2026: Defence expenditure to increase by 15% at Rs 7.84 lakh crore post Op Sindoor", "BUDGETED", 784000),
    ("Govt gives nod for buying military hardware worth Rs 79,000 crore to beef up armed forces", "APPROVED", 79000), ("Govt clears massive Rs 79,000 crore defence buys to boost Army, Navy and Air Force capabilities", "APPROVED", 79000),
    ("India clears record Rs 2.38 lakh crore defence purchases, boosts Army, Air Force and Coast Guard", "APPROVED", 238000), ("Big Defence Push: Rajnath Singh-led council clears Rs 79,000 crore for armed forces", "APPROVED", 79000),
    ("Defence budget crosses Rs 8 lakh crore for first time", "BUDGETED", 800000), ("Defence outlay up 15% to Rs 8.2 lakh crore in Budget", "BUDGETED", 820000), ("Budget 2027-28 provides Rs 2.9 lakh crore for railways", "BUDGETED", 290000),
    ("Capex of Rs 2.9 lakh crore for railways in Budget 2027", "BUDGETED", 290000), ("Cabinet decision: Rs 9,000 crore railway line gets nod", "APPROVED", 9000), ("Cabinet ratifies Rs 9,000 crore solar scheme", "APPROVED", 9000),
    ("Cabinet extends PM-KUSUM solar scheme with Rs 35,000 crore outlay", "APPROVED", 35000), ("Government notifies Rs 22,919 crore electronics component scheme", "APPROVED", 22919)])
def test_more_ways_to_report_a_budget_and_a_defence_buy(title, stage, crore):
    assert headline.wrong_kind(title) is None; e = rules.event(headline.clean(title)); assert (e["stage"], e["size_crore"]) == (stage, pytest.approx(crore)) and rules.worth_reading(e)


@pytest.mark.parametrize("title", [
    "If Cabinet approves, Rs 9,000 crore rail line will start in March", "Rs 9,000 crore rail project stuck despite Cabinet approval", "Budget 2027 wishlist: Industry wants Rs 50,000 crore allocated for solar", "Trump cabinet approves Rs 9,000 crore missile sale",
    "Defence budget pegged at Rs 9 lakh crore by analysts ahead of Budget", "Budget 2027: Defence budget could be pegged at Rs 9 lakh crore", "Budget 2027: Experts call for Rs 50,000 crore for railways in Budget", "Railway spending crosses Rs 2 lakh crore, 80% of budget used",
    "Govt clears Rs 9,000 crore defence export deal", "India clears Rs 9,000 crore defence dues", "Cabinet adopts resolution on railway, recalls Rs 9,000 crore project", "MNRE notifies guidelines for Rs 17,000 crore solar scheme"])
def test_steps_short_of_those_are_not_money(title): assert headline.wrong_kind(title) or not rules.worth_reading(rules.event(headline.clean(title)))


def test_the_ai_check_keeps_only_a_plain_yes(monkeypatch):
    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"content": [{"text": '[{"i": 0, "stage": "APPROVED", "keep": "false", "why": "old"}]'}]}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.setattr(requests, "post", lambda *a, **k: Reply())
    e = rules.event("Cabinet approves Rs 9,000 crore rail line"); reader.review([e]); assert not rules.worth_reading(e)


@pytest.mark.parametrize("title, sector", [      # each was dropped as "not on the map", though the sector was already there
    ("Cabinet approves Rs 9,000 crore VGF scheme for wind energy", "renewables"), ("Cabinet approves Rs 9,000 crore offshore wind scheme", "renewables"), ("Cabinet approves Rs 14,105 crore hydro electric project in Arunachal", "renewables"),
    ("Cabinet clears Rs 9,000 crore hydropower project", "renewables"), ("Cabinet approves Rs 9,000 crore electric bus scheme", "ev_mobility"), ("Cabinet approves Rs 9,000 crore e-bus scheme", "ev_mobility"),
    ("Cabinet approves Rs 36,000 crore Rafale deal", "defense"), ("CCS clears Rs 36,000 crore purchase of 31 Predator drones", "defense"), ("Cabinet approves Rs 9,000 crore bullet train extension", "railways"), ("Cabinet approves Rs 9,000 crore Chennai suburban rail project", "railways"),
    ("Cabinet approves Rs 9,000 crore underground metro in Thane", "railways"), ("Cabinet approves railway line at 9,000 crore cost", "railways")])
def test_more_words_for_a_sector_already_on_the_map(title, sector): e = rules.event(title); assert e and e["sector"] == sector and rules.worth_reading(e)


@pytest.mark.parametrize("title", [
    "Cabinet approves Rs 9,000 crore scheme for winding roads", "Cabinet approves Rs 9,000 crore relief for wind and hail damage", "Cabinet approves Rs 9,000 crore bus terminal scheme"])
def test_words_that_only_look_like_those_sectors(title): assert rules.event(title) is None


@pytest.mark.parametrize("title, reason", [
    ("L&T bags Rs 9,000 crore railway order in Saudi Arabia", "another country"), ("Adani wins Rs 9,000 crore smart meter contract from Bangladesh", "another country"), ("L&T bags mega order of Rs 10,000-15,000 crore from Middle East for solar", "another country"), ("KEC secures Rs 9,000 crore transmission orders in UAE, Oman", "another country"),
    ("Cabinet approved Rs 9,000 crore rail line last month, work begins", "looks back"), ("Rs 9,000 crore rail line, approved by Cabinet last week, to boost Bihar", None), ("Cabinet approves Rs 9,000 crore rail line to Nepal", None),
    ("HAL bags Rs 9,000 crore Tejas order, in talks with UAE", None), ("Cabinet approves Rs 9,000 crore rail line announced last month", None)])
def test_orders_abroad_and_last_months_approvals_are_held_back(title, reason): assert (headline.wrong_kind(title) or "").startswith(reason) if reason else headline.wrong_kind(title) is None


def test_a_rise_counts_as_the_new_amount():
    assert rules.headline_size("Cabinet approves raising rail line cost from Rs 4,000 crore to Rs 7,000 crore") == 7000
    assert rules.headline_size("Cabinet approves Rs 4,000 crore to Rs 7,000 crore rail plan") == 4000      # a range
    assert rules.headline_size("Cabinet approves cutting rail outlay from Rs 9,000 crore to Rs 7,000 crore") == 7000


def test_small_tenders_do_not_push_a_big_approval_off_the_list(monkeypatch, capsys):
    """`live` prints ten. It sorted by stage alone, so ten small orders hid a Rs 20,000 crore approval."""
    now = formatdate(usegmt=True)
    titles = [f"RVNL wins Rs {n * 100} crore railway order" for n in (1, 2, 3, 4, 6, 8, 11, 15, 20, 27, 36)] + ["Cabinet approves Rs 20,000 crore nuclear mission"]
    feed = "<rss>" + "".join(f"<item><title>{t}</title><pubDate>{now}</pubDate></item>" for t in titles) + "</rss>"

    class Reply:
        content = feed.encode()
        def raise_for_status(self): pass
    monkeypatch.setattr(app, "FEEDS", ["https://a.example/feed"])
    monkeypatch.setattr(app.requests, "get", lambda *a, **k: Reply())
    assert app.main(["live"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("12 events") and out.index("nuclear mission") < out.index("RVNL") and "2 more" in out


@pytest.mark.parametrize("text", [
    "Three years after Cabinet approved Rs 76,000 crore semiconductor scheme, where are the chips?",
    "Five years since Union Cabinet cleared Rs 19,500 crore solar scheme",
    "Defence Ministry clears Rs 20,000 crore pending payments to HAL",
    "Cabinet approves Rs 6,000 crore write-off of solar dues",
    "Parliament panel asks why Rs 10,000 crore allocated for railway safety went unused",
    "SECI re-issues Rs 6,000 crore battery storage tender for third time",
    "Railways re-tenders Rs 6,000 crore rail line project",
])
def test_old_or_returned_money_is_held_back(text):
    assert headline.problem(text, TODAY, NOW) or not rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("text", [
    "MoD seals Rs 63,000 crore deal for 26 Rafale Marine jets",
    "Days after Cabinet approved solar scheme, SECI issues Rs 9,000 crore solar tender",
    "Cabinet approves Rs 9,000 crore solar mission two years after pilot",
    "After re-tender, L&T wins Rs 7,000 crore railway order",
    "Three months after Cabinet approval, tender out for Rs 9,000 crore rail line",
    "Cabinet approves Rs 9,000 crore plan to put unused railway land to work on rail corridor",
])
def test_new_money_still_passes(text):
    assert headline.problem(text, TODAY, NOW) is None and rules.worth_reading(rules.event(text))


@pytest.mark.parametrize("text, crore", [      # two amounts in one clause: the one that was approved counts
    ("Cabinet approves Rs 500 crore more for Rs 24,000 crore solar PLI", 500),
    ("Cabinet approves Rs 500 crore solar plan as part of Rs 24,000 crore scheme", 500),
    ("Cabinet approves Rs 9,000 crore solar plan to replace Rs 24,000 crore scheme", 9000),
    ("Cabinet approves Rs 2,000 crore chip plant in the Rs 76,000 crore semiconductor mission", 2000),
    ("Cabinet approves Rs 2,000 crore solar scheme with expected investment of Rs 50,000 crore", 2000),
    ("Cabinet approves Rs 2,000 crore solar scheme, eyes Rs 50,000 crore investment", 2000),
    ("Cabinet approves solar scheme with Rs 9,000 crore outlay and Rs 50,000 crore investment target", 9000),
    ("Cabinet approves Rs 500 crore canal and nod for Rs 9,000 crore rail scheme", 9000),      # two approvals: the larger still counts
    ("Cabinet nod for Rs 9,000 crore solar scheme", 9000),
    ("Cabinet approves 4 semiconductor units, total investment of Rs 9,600 crore", 9600),
    ("Cabinet raises solar PLI outlay from Rs 4,500 crore to Rs 24,000 crore", 24000),
])
def test_the_bigger_scheme_around_it_is_not_the_amount(text, crore): assert rules.headline_size(text) == crore


JANUARY = datetime(2027, 1, 2, tzinfo=timezone.utc)


def kept_in_january(title): return headline.wrong_kind(title, JANUARY) is None and rules.worth_reading(rules.event(headline.clean(title)))


@pytest.mark.parametrize("title", [
    "Cabinet Committee on Security (CCS) approves Rs 9,000 crore submarine plan",
    "Defence Acquisition Council (DAC) clears Rs 79,000 crore proposals for warships",
    "Cabinet today gave its approval to Rs 9,000 crore India AI mission",
    "Cabinet gave nod to Rs 9,000 crore metro line",
    "Cabinet grants ex-post facto approval to Rs 9,000 crore smart meter plan",
    "Sitharaman hikes defence budget to Rs 7.85 lakh crore",
    "Centre clears Rs 63,000 crore deal to buy 26 Rafale Marine fighter jets from France",
    "Big push to rail infra as Cabinet clears Rs 18,658 crore projects",
    "Cabinet approves Rs 9,000 crore nuclear plan: Which stocks will gain?",
])
def test_more_ways_an_approval_is_written(title): assert kept_in_january(title)


@pytest.mark.parametrize("title", [
    "One year since Cabinet approved Rs 20,000 crore nuclear mission",
    "A year after Cabinet approved Rs 20,000 crore nuclear mission, nothing on ground",
    "Rs 20,000 crore nuclear mission approved by Cabinet in February 2025, says govt",
    "Cabinet approves Rs 20,000 crore nuclear mission? Here's the truth",
    "Railways utilises 76% of Rs 2.52 lakh crore budget allocation",
    "Railways to re-tender Rs 30,000 crore Vande Bharat contract",
    "Rs 30,000 crore Vande Bharat tender in limbo",
    "Delhi Metro awarded Rs 8,000 crore penalty",
    "Cabinet approves raising FDI in defence to Rs 10,000 crore",
    "Cabinet approves Rs 10,000 crore fund raise by nuclear PSU NPCIL",
    "FM may hike defence budget to Rs 7.85 lakh crore",
    "Centre clears Rs 63,000 crore dues to buy peace with defence suppliers",
])
def test_old_approvals_questions_and_money_going_elsewhere(title): assert not kept_in_january(title)


@pytest.mark.parametrize("title", [
    "Railway Board approves Rs 9,000 crore Kavach rollout",
    "Railway Ministry approves Rs 7,000 crore rail line doubling in Odisha",
    "Ministry of Railways approves Rs 7,000 crore rail line doubling in Odisha",
    "Railways approves Rs 9,000 crore Kavach project",
    "Power Ministry approves Rs 6,000 crore transmission scheme for Rajasthan renewable zone",
    "Ministry of Power clears Rs 9,000 crore transmission scheme",
    "Adani Energy gets LoI for Rs 25,000 crore HVDC transmission project",
    "Power Grid receives letter of intent for Rs 9,000 crore transmission project",
])
def test_the_railway_board_the_power_ministry_and_letters_of_intent(title): assert kept_in_january(title)


@pytest.mark.parametrize("title", [
    "Railway Ministry approval awaited for Rs 9,000 crore metro line",
    "Railway Board to approve Rs 9,000 crore Kavach rollout",
    "Awaiting Railway Board nod for Rs 9,000 crore Kavach rollout",
    "Power Ministry clears air on Rs 9,000 crore transmission plan",
    "Railways clears Rs 9,000 crore dues of Vande Bharat suppliers",
    "Adani signs LoI to invest Rs 25,000 crore in solar at Gujarat summit",
    "Cabinet approves Rs 9,000 crore compensation for railway land losers",
    "Cabinet approves Rs 9,000 crore solar subsidy arrears",
    "Cabinet approves Rs 9,000 crore loan waiver for solar farmers",
    "IREDA sanctions Rs 9,000 crore loans for solar projects",
    "Cabinet approves 3% DA hike, Rs 9,448 crore burden; railways staff benefit",
    "Cabinet approves hike in railway fares, to earn Rs 9,000 crore",
    "Defence ministry surrenders Rs 9,000 crore of budget allocation",
    "Railways hands back Rs 9,000 crore of budget allocation",
    "Railways spent only 40% of Rs 2.52 lakh crore capex sanctioned",
    "Railways' capex utilisation hits Rs 1.9 lakh crore of budget allocation",
    "Cabinet approved Rs 9,000 crore metro line stuck for want of land",
    "Metro line approved by Cabinet misses deadline, cost up by Rs 9,000 crore",
    "Opposition slams Cabinet approval of Rs 9,000 crore nuclear mission",
    "Cabinet clears Bill to let private firms build nuclear plants; market worth Rs 9 lakh crore",
])
def test_more_money_that_is_not_a_new_approval(title): assert not kept_in_january(title)


@pytest.mark.parametrize("title", [
    "Cabinet approves Rs 9,000 crore to revive stuck metro projects",
    "Cabinet approves Rs 9,000 crore metro line; Congress slams timing",
    "Cabinet approves Rs 9,000 crore solar plan, arrears to be settled separately",
    "Cabinet approves Rs 9,000 crore interest-free loan scheme for chip plants",
    "Cabinet sanctions Rs 9,000 crore for railway line",
])
def test_similar_words_in_a_real_approval(title): assert kept_in_january(title)


@pytest.mark.parametrize("title", [
    "Solar tender worth Rs 9,000 crore gets zero bids",
    "Court orders Delhi Metro to pay Rs 8,000 crore awarded to DAMEPL",
    "Cabinet approves changes to Rs 24,000 crore solar PLI rules",
    "Cabinet clears amendments in Rs 24,000 crore solar PLI scheme",
    "Vaishnaw says Rs 1 lakh crore rail projects sanctioned in Bengal stuck",
])
def test_no_bids_court_payments_and_changed_rules(title): assert not kept_in_january(title)


@pytest.mark.parametrize("title", [
    "MoD inks pacts worth Rs 9,000 crore for anti-tank missile systems",
    "Govt clears Rs 10,000 crore missile purchase for S-400",
    "Cabinet approves changes to solar PLI, adds Rs 9,000 crore",
])
def test_pacts_and_missile_purchases(title): assert kept_in_january(title)


@pytest.mark.parametrize("title,expected", [
    ("Parliament approves Rs 55,000 crore extra spending on railways", "APPROVED"),
    ("Parliament nod for Rs 41,000 crore extra defence spending", "APPROVED"),
    ("Lok Sabha passes Rs 41,000 crore extra defence spending", "RUMOUR"),            # the Rajya Sabha is still to come
    ("Govt seeks Parliament nod for Rs 41,000 crore extra defence spending", "RUMOUR"),
    ("Centre to seek Parliament approval for Rs 41,000 crore extra defence spending", "RUMOUR"),
    ("Parliament panel approves of Rs 9,000 crore railway plan", "RUMOUR"),
    ("Budget 2027: FM allocates record Rs 2.93 lakh crore to railways", "BUDGETED"),
    ("Govt doubles electronics component scheme outlay to Rs 40,000 crore", "BUDGETED"),
    ("Govt may double electronics component scheme outlay to Rs 40,000 crore", "RUMOUR"),
    ("Power Grid emerges as successful bidder for Rs 7,500 crore transmission project", "TENDERED"),
    ("Adani Energy Solutions declared L1 for Rs 25,000 crore HVDC transmission project", "TENDERED"),
    ("Adani Energy may emerge as successful bidder for Rs 7,500 crore transmission project", "RUMOUR"),
    ("EFC clears Rs 10,000 crore electric bus scheme, Cabinet approval to follow", "RUMOUR"),
    ("Solar stocks rally as Cabinet approval hopes for Rs 24,000 crore PLI rise", "RUMOUR"),
    ("BEL hopeful of bagging Rs 30,000 crore QRSAM order from MoD", "RUMOUR"),
    ("BEL hopes to bag Rs 30,000 crore QRSAM order from MoD", "RUMOUR"),
])
def test_parliament_winning_bidders_and_hopes(title, expected):
    assert rules.stage(title) == expected


@pytest.mark.parametrize("title", [
    "Cabinet approval for Rs 15,000 crore semiconductor fab hits roadblock",
    "Govt may scrap Rs 9,000 crore railway tender",
    "Railways likely to cancel Rs 9,000 crore Kavach tender",
    "Railways extends Rs 9,000 crore Kavach tender till March",
])
def test_a_blocked_or_extended_project_is_not_new_money(title):
    e = rules.event(title)
    assert headline.wrong_kind(title) or not rules.worth_reading(e)


def test_ending_an_old_scheme_or_adding_time_to_it_can_still_be_an_approval():
    for title in ("Cabinet approves Rs 20,000 crore solar scheme to scrap old diesel pumps", "Cabinet extends PM E-Drive electric bus scheme till 2028 with outlay of Rs 10,900 crore"):
        assert headline.wrong_kind(title) is None and rules.worth_reading(rules.event(title)), title


@pytest.mark.parametrize("title,expected", [
    ("BEL receives orders worth Rs 5,900 crore for missile systems", "TENDERED"),
    ("GRSE gets contract for five warships at Rs 25,000 crore from Indian Navy", "TENDERED"),
    ("MDL wins Rs 99,000 crore submarine deal", "TENDERED"),
    ("RVNL emerges L1 for Rs 7,120 crore railway project", "TENDERED"),
    ("Mazagon Dock lowest bidder for Rs 70,000 crore submarine project", "TENDERED"),
    ("Cabinet doubles solar PLI outlay to Rs 48,000 crore", "BUDGETED"),
    ("PM Modi chairs Cabinet meet; Rs 20,000 crore nuclear project approved", "APPROVED"),
    ("BEL may receive orders worth Rs 5,900 crore for missile systems", "RUMOUR"),
    ("BEL expects to receive orders worth Rs 30,000 crore for missile systems", "RUMOUR"),
    ("RVNL gets order to pay tax dues worth Rs 9,000 crore", "RUMOUR"),
    ("RVNL gets tax demand order worth Rs 9,000 crore", "RUMOUR"),
    ("RVNL gets court order on metro land worth Rs 9,000 crore", "RUMOUR"),
    ("RVNL could emerge L1 for Rs 7,120 crore railway project", "RUMOUR"),
    ("RVNL not lowest bidder for Rs 7,120 crore railway project", "RUMOUR"),
    ("Cabinet may double solar PLI outlay to Rs 48,000 crore", "RUMOUR"),
    ("PM Modi chairs Cabinet meet; Rs 20,000 crore nuclear project not approved", "RUMOUR"),
    ("PM Modi chairs Cabinet meet; Rs 20,000 crore nuclear project to be approved", "RUMOUR"),
])
def test_orders_won_and_outlays_raised(title, expected):
    assert rules.stage(title) == expected


@pytest.mark.parametrize("title", [
    "Congress alleges Rs 8,000 crore metro tender rigged",
    "Cabinet approval for Rs 8,000 crore metro project illegal: HC",
    "Railways spent Rs 1.5 lakh crore of budget allocation till November",
    "Railway budget allocation Rs 2.65 lakh crore, 80% used till December",
    "PM to lay foundation stone of Rs 8,000 crore metro rail projects approved by Cabinet",
    "Railways discharges Rs 30,000 crore Vande Bharat tender",
    "Shadow cabinet approves Rs 8,000 crore rail line",
    "PM Modi to dedicate Rs 40,000 crore rail projects, tenders",
    "BHEL awarded Rs 9,000 crore tax refund, nuclear plans on",
])
def test_disputed_spent_and_dropped_money(title):
    e = rules.event(title)
    assert headline.wrong_kind(title) or not rules.worth_reading(e)


@pytest.mark.parametrize("title", [
    "Cabinet approves Rs 9,000 crore plan to curb illegal mining with solar drones",
    "Cabinet approves Rs 9,000 crore metro line; PM to lay foundation stone in March",
    "Cabinet approves Rs 9,000 crore solar scheme, 80% of power to be used by farms",
])
def test_similar_words_about_a_new_approval(title): assert kept_in_january(title)


@pytest.mark.parametrize("title", [
    "Titagarh Rail receives Letter of Acceptance for Rs 9,000 crore Vande Bharat order",
    "RVNL receives letter of acceptance for Rs 9,000 crore metro project",
    "Cabinet signs off on Rs 9,000 crore nuclear mission",
    "Cabinet backs Rs 9,000 crore plan for wind energy",
    "Union Cabinet endorses Rs 9,000 crore nuclear mission",
    "Cabinet accords sanction to Rs 9,000 crore nuclear mission",
    "Cabinet expands solar PLI with Rs 48,000 crore outlay",
    "Cabinet expands PM Surya Ghar outlay to Rs 75,021 crore",
    "Alstom bags Rs 9,000 crore metro contract",
])
def test_more_ways_papers_say_a_decision_was_made(title):
    assert headline.wrong_kind(title) is None and rules.worth_reading(rules.event(title))


@pytest.mark.parametrize("title", [
    "RVNL may get letter of acceptance for Rs 9,000 crore metro project",
    "RVNL awaits letter of acceptance for Rs 9,000 crore metro project",
    "RVNL expects letter of award for Rs 9,000 crore metro project",
    "Cabinet to sign off on Rs 9,000 crore nuclear mission",
    "Cabinet yet to sign off on Rs 9,000 crore nuclear mission",
    "Cabinet may expand PM Surya Ghar outlay to Rs 75,021 crore",
    "Cabinet minister backs Rs 9,000 crore plan for wind energy",
    "Ministry of Power panel backs Rs 9,000 crore plan for wind energy",
    "Power Ministry backs Rs 9,000 crore plan for wind energy",
    "Railway Ministry endorses Rs 9,000 crore plan for bullet train",
    "Cabinet backs off Rs 9,000 crore plan for wind energy",
    "REC sanctions Rs 9,000 crore for solar project",
    "IREDA has sanctioned Rs 9,000 crore for wind power this year",
    "PFC sanctions Rs 9,000 crore to Adani Green for solar park",
])
def test_hopes_opinions_and_lenders_are_not_decisions(title):
    assert headline.wrong_kind(title) or not rules.worth_reading(rules.event(title))


@pytest.mark.parametrize("title", [
    "Adani Green bags Rs 9,000 crore loan for solar project",
    "Tata Power secures Rs 9,000 crore green loan for solar project",
    "Cabinet approved Rs 9,000 crore solar scheme lies idle: report",
    "Cabinet approval of Rs 9,000 crore nuclear mission challenged in court",
    "Petition challenges Cabinet nod to Rs 9,000 crore metro project in HC",
])
def test_loans_idle_schemes_and_court_cases_are_not_new_money(title):
    assert headline.wrong_kind(title) or not rules.worth_reading(rules.event(title))


@pytest.mark.parametrize("title", [
    "Cabinet approves Rs 9,000 crore loan guarantee scheme for solar projects",
    "Cabinet approves Rs 9,000 crore solar scheme for land lying idle along railway lines",
    "Cabinet approves Rs 9,000 crore grid upgrade for a challenging terrain in Ladakh, transmission lines",
    "L&T bags Rs 9,000 crore metro contract funded by JICA loan",
])
def test_similar_words_about_real_money(title):
    assert headline.wrong_kind(title) is None and rules.worth_reading(rules.event(title))


@pytest.mark.parametrize("headline", [
    "Navy to get 3 more Scorpene submarines as CCS clears Rs 36,000 crore deal", "Navy to get submarines: CCS clears Rs 36,000 crore deal",
    "Navy to get submarines as the Union Cabinet clears Rs 36,000 crore deal", "India to sign Rafale deal as Cabinet approves Rs 63,000 crore plan for 26 fighter jets",
])
def test_what_someone_is_to_get_does_not_hide_the_approval_after_it(headline):
    e = rules.event(headline); assert e["stage"] == "APPROVED" and rules.worth_reading(e)


@pytest.mark.parametrize("headline", [
    "L&T to get Rs 70,000 crore submarine deal as Cabinet weighs bids", "HAL to get Rs 62,000 crore fighter jet order as MoD nears decision",
    "Navy to get submarines as CCS set to clear Rs 36,000 crore deal", "Navy to sign Rs 36,000 crore submarine deal: sources", "Mazagon Dock to sign Rs 70,000 crore submarine deal, CCS approval next month",
])
def test_a_deal_still_to_come_is_not_an_approval(headline): assert rules.stage(headline) in ("RUMOUR", "ANNOUNCED")


@pytest.mark.parametrize("headline, sector", [
    ("CCS clears Rs 45,000 crore Prachand helicopter deal", "defense"), ("Cabinet clears Rs 6,900 crore artillery gun deal", "defense"), ("CCS clears Rs 15,000 crore AMCA stealth jet project", "defense"),
    ("CCS approves Rs 26,000 crore next-generation corvettes", "defense"), ("Cabinet approves Rs 31,000 crore MQ-9B drone deal", "defense"), ("Cabinet approves Rs 6,000 crore rail link to Bhutan", "railways"),
    ("Cabinet clears Rs 9,500 crore rail bridge over Ganga", "railways"), ("Cabinet okays Rs 9,000 crore rail network expansion", "railways"), ("Cabinet approves Rs 36,000 crore rail plan", "railways"),
    ("Cabinet approves Rs 76,000 crore chipmaking plan", "electronics_semis"), ("Cabinet approves Rs 20,000 crore atomic power plants", "nuclear"), ("Cabinet approves Rs 24,000 crore electrolyzer plan", "renewables"),
    ("Cabinet approves Rs 67,000 crore tap water scheme", "water_infra"), ("Cabinet approves Rs 18,100 crore plan for advanced chemistry cells", "ev_mobility"), ("Cabinet approves Rs 10,300 crore artificial intelligence mission", "data_centers_ai"),
])
def test_other_names_for_the_same_sectors(headline, sector):
    e = rules.event(headline); assert e and e["sector"] == sector and rules.worth_reading(e)


@pytest.mark.parametrize("headline", ["Cabinet approves Rs 9,000 crore water tank repair scheme", "Cabinet approves Rs 9,000 crore plan for guard rails on highways", "Cabinet approves Rs 9,000 crore film fund"])
def test_words_that_only_look_like_a_sector(headline): assert rules.event(headline) is None


@pytest.mark.parametrize("text", [
    "Opinion: The Rs 20,000 crore nuclear mission Cabinet approved is too small", "Parliament panel pulls up ministry over Rs 20,000 crore nuclear mission approved by Cabinet",
    "Solar PLI: Rs 24,000 crore scheme awarded to 11 firms has created 18.5 GW, says minister", "Cabinet approves selling 5% stake in RVNL for Rs 6,000 crore, railways", "Cabinet approves Rs 7,000 crore IPO of railway PSU",
    "Budget 2026 allocated Rs 2.78 lakh crore to railways, only half spent", "Cabinet approves Rs 8,000 crore payout after arbitral award, metro project to go on", "Two held for duping firm with fake Rs 9,000 crore railway tender",
    "Fake letter claims Cabinet approved Rs 9,000 crore solar scheme: PIB", "Nvidia wins Rs 9,000 crore chip order from Saudi",
])
def test_comment_hoaxes_sales_and_court_awards_are_held_back(text): assert headline.wrong_kind(text)


@pytest.mark.parametrize("text", [
    "Cabinet approves Rs 9,000 crore chip plan to curb fake electronics", "Cabinet approves Rs 9,000 crore solar scheme for only half the cost", "Cabinet approves Rs 9,000 crore rail line, half of it in Bihar",
    "Cabinet approves Rs 9,000 crore solar scheme that will have created 2 lakh jobs by 2030", "Public opinion aside, Cabinet approves Rs 9,000 crore nuclear plant", "Cabinet approves raising rail safety outlay to Rs 9,000 crore",
])
def test_approvals_that_share_a_word_with_those_are_kept(text): assert not headline.wrong_kind(text) and rules.worth_reading(rules.event(headline.clean(text)))


@pytest.mark.parametrize("text, size", [
    ("FM provides Rs 2.5 lakh crore for railway capex in Budget", 250000), ("FM Sitharaman announces Rs 50,000 crore nuclear energy mission in Budget 2027", 50000), ("Budget 2027 LIVE: Rs 50,000 crore for nuclear mission, says FM", 50000),
    ("Budget proposes Rs 50,000 crore outlay for semiconductor mission", 50000), ("Budget 2027: FM announces new Rs 9,000 crore chip fund", 9000), ("Budget 2027: Rs 9,000 crore chip fund announced", 9000),
    ("Rs 9,000 crore chip fund announced in Union Budget 2027", 9000), ("Budget 2027 highlights: Rs 9,000 crore for nuclear, Rs 2.9 lakh crore for railways", 290000), ("Govt to spend Rs 9,000 crore on semiconductors: FM in Budget speech", 9000),
    ("Budget 2027: Capex for railways at Rs 2.9 lakh crore", 290000), ("Budget 2027: Railways capex at record Rs 2.9 lakh crore", 290000), ("Budget 2027-28: Rs 2.9 lakh crore allocation for Indian Railways", 290000),
    ("FM gives Rs 2.9 lakh crore to Railways in Budget", 290000), ("Union Budget: Defence outlay at Rs 7.9 lakh crore", 790000),
])
def test_more_ways_papers_write_budget_day(text, size):
    e = rules.event(headline.clean(text)); assert (e["stage"], e["size_crore"]) == ("BUDGETED", size) and not headline.wrong_kind(text) and rules.worth_reading(e)


@pytest.mark.parametrize("text", [
    "FM may announce Rs 9,000 crore solar scheme in Budget 2027", "FM to announce Rs 9,000 crore nuclear package in Budget", "Ahead of Budget, FM announces Rs 9,000 crore solar review", "CII's budget memorandum proposes Rs 9,000 crore solar fund",
    "Budget 2027: Jal Jeevan Mission allocation slashed to Rs 17,000 crore", "Budget 2027: Railways' revised estimate at Rs 2.5 lakh crore", "Rs 9,000 crore chip fund announced in Budget not yet launched",
    "Rs 9,000 crore solar fund announced in last year's Budget remains on paper", "Rs 9,000 crore data centre announced by Reliance days after Budget", "Budget 2027: Tata Power outlay on solar at Rs 9,000 crore",
    "Adani announces Rs 9,000 crore solar plant after Budget", "Budget 2027: Rs 9,000 crore chip fund to be announced", "Budget 2027: Railway stocks rally as Rs 2.5 lakh crore capex expected",
])
def test_wishes_cuts_and_company_plans_round_the_budget_are_not_money(text): assert headline.wrong_kind(text) or not rules.worth_reading(rules.event(headline.clean(text)))


@pytest.mark.parametrize("text", [
    "Deadline for Rs 7,000 crore nuclear tender extended to March", "Bid submission date for Rs 7,000 crore railway tender extended", "NTPC extends deadline for Rs 7,000 crore nuclear tender", "SECI postpones Rs 7,000 crore battery storage tender",
    "Only two bids for Rs 7,000 crore railway tender", "Finance Ministry objects to Rs 24,000 crore solar scheme approved by Cabinet", "RBI flags risks in Rs 24,000 crore solar scheme approved by Cabinet",
    "Farmers protest Rs 24,000 crore railway line approved by Cabinet",
])
def test_late_tenders_and_objections_are_held_back(text): assert headline.wrong_kind(text)


@pytest.mark.parametrize("text", [
    "Farmers end protest as Cabinet approves Rs 9,000 crore railway line", "Cabinet approves Rs 9,000 crore solar scheme amid farmer protests", "Cabinet approves Rs 9,000 crore railway line, deadline extended to 2030",
    "Cabinet approves solar mission worth 9,000 crore", "Cabinet approves nuclear mission of 9,000 crore", "Railways awards Rs 9,000 crore project to L&T",
])
def test_approvals_near_a_protest_or_a_deadline_and_amounts_without_rs(text): assert not headline.wrong_kind(text) and rules.event(headline.clean(text))["size_crore"] == 9000 and rules.worth_reading(rules.event(headline.clean(text)))


@pytest.mark.parametrize("text", ["Railways may award Rs 9,000 crore project to L&T", "Railways to award Rs 9,000 crore project next month"])
def test_an_award_still_to_come_is_not_one(text): assert not rules.worth_reading(rules.event(headline.clean(text)))


@pytest.mark.parametrize("text, size", [
    ("Govt approves Rs 22,919 crore electronics component scheme, says Vaishnaw after cabinet meet", 22919), ("Union Budget 2027: Railways allocated record Rs 2.78 lakh crore", 278000),
    ("Budget 2027: Rs 2.9 lakh crore capex for Railways", 290000), ("FM Sitharaman raises defence allocation to Rs 8.2 lakh crore", 820000), ("Cabinet gives its stamp of approval to Rs 9,000 crore railway plan", 9000),
    ("Cabinet gives Rs 11,000-crore go-ahead for railway freight corridor", 11000), ("Budget 2027: Record Rs 2.78 lakh crore for Railways", 278000),
    ("Cabinet approves Rs 9,000 crore railway project, opposition questions timing", 9000),
])
def test_more_approvals_and_budget_lines_are_read(text, size):
    e = rules.event(headline.clean(text)); assert round(e["size_crore"]) == size and not headline.wrong_kind(text) and rules.worth_reading(e)


@pytest.mark.parametrize("text", [
    "Congress questions Cabinet approval of Rs 9,000 crore railway project", "Cabinet approval for Rs 8,000 crore rail line yet to come", "Court upholds Rs 9,000 crore railway tender award",
    "Approved by Cabinet, Rs 9,000 crore railway line still on paper", "Cabinet approves MoU with Japan on semiconductor; Rs 10,000 crore investment seen", "Rs 9,000 crore railway tender: Siemens, Alstom in fray",
    "Bidders for Rs 9,000 crore railway tender seek more time", "Govt denies Cabinet approved Rs 9,000 crore solar scheme", "Rs 9,000 crore railway tender: Alstom moves court after losing",
    "Cabinet approves Rs 9,000 crore cut in railway capex", "Railways cuts Rs 9,000 crore tender to size", "Semiconductor mission 2.0 worth Rs 1 lakh crore awaits Cabinet go-ahead",
    "Railways' Rs 9,000 crore tender draws three bidders", "L&T lowest bidder? Rs 9,000 crore railway tender explained", "How the Rs 76,000 crore semiconductor scheme approved by Cabinet changed India",
    "Cost of Rs 9,000 crore railway project approved by Cabinet doubles", "Cost overrun: railway line sanctioned at Rs 9,000 crore now to cost Rs 18,000 crore", "RTI reveals Rs 9,000 crore railway tender flaws",
    "Work begins on Rs 9,000 crore railway line approved by Cabinet", "Deadline for Rs 9,000 crore railway line approved by Cabinet pushed to 2030", "PM lays foundation stone of Rs 9,000 crore railway project approved by Cabinet",
    "PM reviews Rs 9,000 crore railway project sanctioned under Gati Shakti", "Rs 9,000 crore solar tender: lowest tariff at Rs 2.5 per unit", "SJVN's Rs 9,000 crore solar tender oversubscribed",
    "Chinese firms barred from Rs 9,000 crore railway tender", "Chinese firm allowed to bid in Rs 9,000 crore railway tender", "Cabinet approves Rs 9,000 crore equity sale in railway PSU",
    "Cabinet approves listing of railway PSU, govt eyes Rs 9,000 crore", "Ministry prepares Rs 9,000 crore solar tender", "Draft Rs 9,000 crore railway tender out for comments",
    "Cabinet nod to Rs 9,000 crore railway line a poll gimmick: Congress", "Cabinet approved Rs 9,000 crore railway line without study: report", "Cabinet approved Rs 9,000 crore railway line, but no work in two years",
    "After Cabinet nod, Rs 9,000 crore railway line faces green hurdles", "Railways completes Rs 9,000 crore line sanctioned by Cabinet",
])
def test_bids_in_progress_reviews_and_reactions_are_not_new_money(text): assert headline.wrong_kind(text) or not rules.worth_reading(rules.event(headline.clean(text)))


@pytest.mark.parametrize("text, size", [
    ("Cabinet approves Rs 9,000 crore railway line, construction to start in April", 9000), ("Cabinet clears Rs 9,000 crore semiconductor unit, third fab in Gujarat", 9000),
    ("Cabinet approves Rs 9,000 crore railway line; work on survey begins", 9000), ("L&T wins Rs 9,000 crore railway contract, beats three bidders", 9000),
    ("Cabinet approves Rs 9,000 crore solar scheme, now open to eligible farmers", 9000), ("Cabinet okays Rs 9,000 crore cost escalation for metro project", 9000),
    ("Cabinet approves revised cost of Rs 9,000 crore for railway line", 9000), ("MoD signs Rs 9,000 crore missile contract with BDL", 9000),
    ("Cabinet approves Rs 12,000 crore railway project in Andhra, will help farmers in race to market", 12000), ("DAC clears Rs 9,000 crore missile buy for Navy", 9000),
    ("Power Ministry approves Rs 9,000 crore transmission schemes", 9000), ("Cabinet approves Rs 9,000 crore green hydrogen hub; experts welcome move", 9000),
    ("Cabinet clears Rs 9,000 crore line from Indore to Manmad railway station", 9000), ("Cabinet approves Rs 8,000 crore hydro project, allays court concerns", 8000), ("NTPC awards Rs 9,000 crore nuclear contract to BHEL", 9000),
])
def test_approvals_that_share_words_with_those_still_pass(text, size):
    e = rules.event(headline.clean(text)); assert round(e["size_crore"]) == size and not headline.wrong_kind(text) and rules.worth_reading(e)


@pytest.mark.parametrize("text", [
    "Order inflow of Rs 9,000 crore: BHEL wins thermal and nuclear contracts in Q3", "Railways awarded Rs 2 lakh crore contracts so far this year", "Cabinet approves Rs 9,000 crore bailout for metro rail firm", "Parliament panel asks why Rs 9,000 crore railway contract was awarded",
    "ED attaches assets in Rs 9,000 crore solar tender case", "Startup gets Rs 9,000 crore valuation after winning defence contract", "Cabinet approves pay hike for railway staff, Rs 9,000 crore burden", "Cabinet approves Rs 9,000 crore pension scheme for railway staff",
])
def test_totals_rescues_and_staff_costs_are_not_new_projects(text): assert headline.wrong_kind(text)


@pytest.mark.parametrize("text, size", [
    ("Budget 2027-28: Sitharaman allots Rs 20,000 crore to nuclear mission", 20000), ("Cabinet approves Rs 9,000 crore railway line, work to start this fiscal", 9000), ("MoD signs Rs 62,370 crore contract for 97 Tejas jets, largest this fiscal", 62370), ("L&T bags Rs 7,000 crore railway order", 7000),
])
def test_new_money_close_to_those_is_kept(text, size):
    e = rules.event(headline.clean(text)); assert e["size_crore"] == size and not headline.wrong_kind(text) and rules.worth_reading(e)
