"""Known answers. Most of these are headlines the system got wrong at least once."""
from datetime import datetime, timezone

import pytest

from policy_radar import evaluate, headline, rules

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
    assert r["headlines"] == 112 and r["caught"] >= 7 and r["false_alarms"] <= 9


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
