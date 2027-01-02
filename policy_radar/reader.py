"""Optional second opinion from Claude. It can only judge events the rules already found, and it can never name a company."""
from __future__ import annotations

import json
import os
from datetime import date

import requests

from . import rules

MODEL = os.environ.get("POLICY_RADAR_MODEL", "claude-sonnet-5-6")
PROMPT = """You check Indian policy news for a research tool. Be strict: a person will spend an hour on everything you keep.
Today is {today}. News sites often re-run old approvals as if they were new.

For each headline return:
- stage: RUMOUR (talk) < ANNOUNCED (a minister said it) < APPROVED (cabinet or regulator cleared it) < BUDGETED < TENDERED < IMPLEMENTED
- keep: true only if it is approved or later, worth at least Rs {floor:,.0f} crore, could change revenue for listed companies, and was FIRST announced in the last 7 days
- why: one short sentence

Examples:
- "PM says India will lead in AI" -> ANNOUNCED, keep false (no money attached)
- "Cabinet approves PM E-Drive scheme, outlay Rs 10,900 cr" -> APPROVED, keep false (first approved in September 2024)
- "Centre seeks Rs 1.1 lakh crore additional spend" -> ANNOUNCED, keep false (a request, not an approval)
- "Railways invites bids for 10,000 Kavach km" -> TENDERED, keep true

Headlines: {items}

Reply with a JSON array only: [{{"i": 0, "stage": "...", "keep": true, "why": "..."}}]"""


def review(events: list[dict], floor: float = 5000) -> int:
    """Adds an 'ai' verdict to each event in place. Returns how many were judged. Raises if the call fails: no silent fallback."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("Set ANTHROPIC_API_KEY to use the AI reader. Everything else works without it.")
    done = 0
    for at in range(0, len(events), 25):
        batch = events[at:at + 25]
        items = json.dumps([{"i": i, "headline": e["headline"], "seen": e["day"]} for i, e in enumerate(batch)], ensure_ascii=False)
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json={"model": MODEL, "max_tokens": 4000, "messages": [{"role": "user", "content": PROMPT.format(
                              today=batch[-1]["day"] or date.today().isoformat(), floor=floor, items=items)}]})
        r.raise_for_status()
        text = r.json()["content"][0]["text"]
        for row in json.loads(text[text.index("["):text.rindex("]") + 1]):
            i = row.get("i")
            if isinstance(i, int) and 0 <= i < len(batch):
                batch[i]["ai"] = {"keep": row.get("keep") is True, "why": str(row.get("why", ""))[:200]}
                if row.get("stage") in rules.STAGES and rules.stage_rank(row["stage"]) < rules.stage_rank(batch[i]["stage"]):   # it can lower a stage, never raise it
                    batch[i]["stage"] = row["stage"]
                done += 1
    return done
