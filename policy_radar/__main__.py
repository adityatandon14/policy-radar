"""python -m policy_radar check "headline" | evaluate [--ai] | live"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from datetime import date

import requests

from . import evaluate, headline, rules

FEEDS = [
    "https://economictimes.indiatimes.com/news/economy/policy/rssfeeds/1286551815.cms",
    "https://www.livemint.com/rss/politics",
    "https://news.google.com/rss/search?q=%22cabinet+approves%22+crore&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=ministry+tender+crore+India&hl=en-IN&gl=IN&ceid=IN:en",
]


def show(e: dict | None) -> str:
    if e is None:
        return "Not about a sector on the map."
    size = f"Rs {e['size_crore']:,.0f} crore" if e["size_crore"] else "no amount given"
    names = ", ".join(c["name"] for c in e["companies"][:5]) or "none"
    return f"{e['headline']}\n  stage   {e['stage']}\n  sector  {e['sector']}\n  size    {size}\n  worth reading  {'yes' if rules.worth_reading(e) else 'no'}\n  could gain     {names}"


def live() -> int:
    kept, held, failed, today = [], 0, 0, date.today().isoformat()
    for url in FEEDS:
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "policy-radar"}); r.raise_for_status()
            items = list(ET.fromstring(r.content).iter("item"))
        except (requests.RequestException, ET.ParseError) as err:
            print(f"feed failed: {url.split('/')[2]}: {err}", file=sys.stderr); failed += 1; continue
        for it in items:
            title, when = it.findtext("title") or "", it.findtext("pubDate") or ""
            if headline.problem(title, when):
                held += 1; continue
            e = rules.event(headline.clean(title), day=today)
            if e and not e["bad_news"]:
                kept.append(e)
    events = sorted(rules.merge(kept), key=lambda e: (not rules.worth_reading(e), -rules.stage_rank(e["stage"]), -(e["size_crore"] or 0)))
    print(f"{len(events)} events, {held} headlines held back as old or off-topic\n")
    shown = max(10, sum(map(rules.worth_reading, events)))      # never cut one that is worth reading
    print("\n\n".join(show(e) for e in events[:shown]))
    if len(events) > shown:
        print(f"\n{len(events) - shown} more, none of them worth reading")
    return int(failed == len(FEEDS))                    # "0 events" with every feed down is not a quiet day


def main(a: list[str]) -> int:
    if a[:1] == ["check"] and len(a) == 2:
        why = headline.wrong_kind(a[1])
        print(f"{headline.clean(a[1])}\n  held back: {why}" if why else show(rules.event(headline.clean(a[1]))))
    elif a[:1] == ["evaluate"]: print(evaluate.report(evaluate.run(ai="--ai" in a)))
    elif a == ["live"]: return live()
    else: print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
