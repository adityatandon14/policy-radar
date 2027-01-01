"""Stops a headline before it does damage. Of the first 39 leads the system produced, 13 were old news and 8 were about something else."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

MAX_AGE_DAYS = 7
NEEDS = {r"\bkavach\b": r"\brail|\btrain|\bloco|\bsignal|\btrack|\bstation|\bmetro\b"}   # Kavach is a train system and also a common name
NOT_NEW_MONEY = re.compile(r"\bno (?:firm|company|bidder|taker|bid)s?\b|\bunclaimed\b|\bno takers\b|\bfail(?:s|ed)? to\b|\blapses?\b", re.I)
# These use rupees and have cabinets too.
ABROAD = re.compile(r"\b(?:pakistan|nepal|sri lanka|mauritius|bangladesh)(?:i|ese|n|['’]s)?\s+(?:federal |interim )?(?:cabinet|government|govt)\b|\bfederal cabinet\b|\becnec\b", re.I)

AMOUNT = re.compile(r"(?:\brs\.?|₹|\binr)\s*\d", re.I)   # "- Rs 9,000 crore outlay" is the news, not the publisher


def clean(title: str) -> str:
    """Google News adds ' - Publisher'. 'indiagazette.com' once counted as an official gazette notice."""
    title = (title or "").strip()
    tail = re.search(r"\s+[-–|]\s+[^-–|]{2,45}$", title)
    return title if not tail or AMOUNT.search(tail[0]) else title[:tail.start()].strip()


def published(raw: str) -> datetime | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        d = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def problem(title: str, date: str, now: datetime | None = None) -> str | None:
    """None if the headline can be used, otherwise the reason in plain words."""
    now, when, t = now or datetime.now(timezone.utc), published(date), clean(title)
    if when is None:
        return "no publish date"
    if (when - now).total_seconds() > 86400:            # a day of slack for time zones
        return f"wrong date: {when:%d %b %Y} is in the future"
    if (now - when).days > MAX_AGE_DAYS:
        return f"old news: published {when:%d %b %Y}"
    for word, context in NEEDS.items():
        if re.search(word, t, re.I) and not re.search(context, t, re.I):
            return f"wrong subject: {re.search(word, t, re.I).group(0)}"
    if m := NOT_NEW_MONEY.search(t):
        return f"not an approval: {m.group(0)}"
    if m := ABROAD.search(t):
        return f"another country: {m.group(0)}"
    return None
