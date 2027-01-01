"""The part that runs without any AI: how real is this news, how big is it, and which sector is it about?

Every odd-looking rule here fixes a mistake the system made on live news. tests/test_rules.py keeps each one fixed.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent.parent / "data"

# A minister talking and a cabinet approving money are different things. Order matters.
STAGES = ["RUMOUR", "ANNOUNCED", "APPROVED", "BUDGETED", "TENDERED", "IMPLEMENTED"]
# Whole words only: "loa" once matched "floating", "loan" and "download".
STAGE_PATTERNS = [
    ("IMPLEMENTED", r"commissioned|inaugurat|operational|disbursed"),
    ("TENDERED", r"\btender|bid invited|\brfp\b|awarded|contract signed|order won|\bloas?\b"),
    ("BUDGETED", r"budget allocat|outlay of|earmarked|sanctioned"),
    ("APPROVED", r"cabinet approves|cabinet nod|cabinet clears|approved by cabinet|\bccea\b|dac approves|notified|\bgazette\b"),
    ("ANNOUNCED", r"announce|unveil|launches|proposes|plans to|scheme for|mission"),
]
SIZE = re.compile(r"(?:rs\.?|₹|inr)\s*([\d,]+(?:\.\d+)?)[-\s]*(lakh[-\s]+crore|trillion|crore|cr\b|bn|billion)", re.I)
# A corruption story about a scheme is not good news for the scheme.
BAD_NEWS = re.compile(
    r"on hold|cancell|scrapped|deferred|stalled|withdrawn|shelved|delays?\b|put off|rejected|struck down|opposes|"
    r"briber|scam|\bprobe\b|arrest|chargesheet|\bcbi\b|\bed\b raid|net worth", re.I)


@lru_cache(maxsize=1)
def sectors() -> dict:
    return yaml.safe_load((DATA / "sectors.yaml").read_text(encoding="utf-8"))


def stage(text: str) -> str:
    low = text.lower()
    return next((s for s, pattern in STAGE_PATTERNS if re.search(pattern, low)), "RUMOUR")


def stage_rank(s: str) -> int:
    return STAGES.index(s) if s in STAGES else 0


def size_crore(text: str) -> float | None:
    """Largest rupee amount in the text, in crore (1 crore = 10 million)."""
    found = []
    for m in SIZE.finditer(text):
        value, unit = float(m.group(1).replace(",", "")), m.group(2).lower()
        if unit.startswith("lakh") or unit == "trillion":   # 1 trillion = 1 lakh crore
            value *= 100_000
        elif unit in ("bn", "billion"):
            value *= 90                                     # dollars, rounded down
        found.append(value)
    return max(found, default=None)


def sector(headline: str) -> tuple[str, list[str]] | None:
    """Best sector for a headline. Word boundaries stop 'chip' matching inside other words."""
    low, best = headline.lower(), None
    for name, spec in sectors().items():
        hits = [k for k in spec["keywords"] if re.search(r"\b" + re.escape(k) + r"\b", low)]
        if hits and (best is None or len(hits) > len(best[1])):
            best = (name, hits)
    return best


def event(headline: str, body: str = "", day: str = "") -> dict | None:
    """One structured event, or None if the headline isn't about a sector we follow.

    The sector comes from the headline only. Article pages are full of menu links ("Railways", "Defence"),
    and those once turned a small-loans scheme into railway news.
    """
    found = sector(headline)
    if not found:
        return None
    name, hits = found
    bad = bool(BAD_NEWS.search(headline))
    return {
        "day": day, "headline": headline, "sector": name, "matched": hits, "bad_news": bad,
        "stage": "RUMOUR" if bad else stage(f"{headline} {body}"),
        "size_crore": size_crore(headline) or size_crore(body),
        "companies": sorted(sectors()[name]["companies"], key=lambda c: (c["link"] != 2, c["link"])),
        "ai": None,
    }


def merge(events: list[dict]) -> list[dict]:
    """Ten outlets covering one approval is one event. Keep the most advanced version and count the sources."""
    kept: dict[tuple, dict] = {}
    for e in events:
        size = e["size_crore"]
        key = (e["sector"], round(math.log(size, 1.25)) if size else None, e["day"])   # sizes within about 25% match
        if key not in kept:
            kept[key] = {**e, "sources": 1}
            continue
        k = kept[key]
        k["sources"] += 1
        if stage_rank(e["stage"]) > stage_rank(k["stage"]):
            k.update({f: e[f] for f in ("headline", "stage", "ai")})
        k["size_crore"] = max(k["size_crore"] or 0, size or 0) or None
    return list(kept.values())


def worth_reading(e: dict | None, min_crore: float = 5000) -> bool:
    """Approved or later, big enough, and the amount is in the headline itself."""
    return bool(e and not e["bad_news"] and e["companies"] and stage_rank(e["stage"]) >= stage_rank("APPROVED")
                and (size_crore(e["headline"]) or 0) >= min_crore and (e["ai"] is None or e["ai"].get("keep")))
