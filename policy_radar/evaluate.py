"""Scores the system on 112 real headlines it met between 15 October and 28 December 2026.

Labels are in data/headlines.csv: real (a new policy of Rs 5,000 crore or more), no, or unsure.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone

from . import headline, reader, rules


def run(ai: bool = False) -> dict:
    with open(rules.DATA / "headlines.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    live = []
    for r in rows:
        now = datetime.fromisoformat(r["first_seen"]).replace(tzinfo=timezone.utc)
        if headline.problem(r["title"], r["first_seen"], now):
            continue
        e = rules.event(r["title"], day=r["first_seen"])
        if e:
            live.append((e, r))
    if ai:
        reader.review([e for e, _ in live])
    passed = [r for e, r in live if rules.worth_reading(e)]
    real = {r["event"] for r in rows if r["label"] == "real"}
    caught = {r["event"] for r in passed if r["label"] == "real"}
    wrong = [r for r in passed if r["label"] == "no"]
    return {"headlines": len(rows), "real": len(real), "caught": len(caught), "missed": sorted(real - caught),
            "passed": len(passed), "false_alarms": len(wrong), "wrong": [(r["title"], r["why"]) for r in wrong]}


def report(r: dict) -> str:
    lines = [f"{r['headlines']} headlines, {r['real']} real events",
             f"caught {r['caught']} of {r['real']}, {r['false_alarms']} false alarms, {r['passed']} headlines kept for a person to read"]
    lines += [f"  missed       {m}" for m in r["missed"]]
    lines += [f"  false alarm  {t[:88]}  ({why})" for t, why in r["wrong"]]
    return "\n".join(lines)
