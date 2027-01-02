# policy-radar

[![tests](https://github.com/adityatandon14/policy-radar/actions/workflows/test.yml/badge.svg)](https://github.com/adityatandon14/policy-radar/actions/workflows/test.yml)

**India approves a big policy. Who actually gets paid?**

**The problem.** The headline goes to the minister, and much of the money goes to suppliers nobody mentions. Most policy headlines aren't even real money yet: "awaits Cabinet nod" and "Cabinet approves" look almost the same.

**What this does.** It reads policy news every day, works out whether the money is real yet, and lists the companies in that supply chain.

**How well it works.** On 112 real headlines it caught 7 of the 8 real events, with 8 false alarms.

[Example](#one-headline-start-to-finish) · [The score](#how-well-it-works) · [What broke](#what-broke-and-what-i-changed) · [Limits](#what-it-doesnt-do)

## One headline, start to finish

```mermaid
flowchart LR
  A["Headline"] --> B{"New, and<br/>about India?"}
  B -- no --> X["Held back,<br/>with the reason"]
  B -- yes --> C{"Is the money<br/>approved?"}
  C -- "not yet" --> Y["Still a rumour"]
  C -- yes --> D["Look up the sector in<br/>a map made by hand"]
  D --> E["Companies that<br/>could gain"]
```

```
$ python -m policy_radar check "Cabinet approves Rs 20,000 crore nuclear SMR mission under atomic energy plan"
  stage   APPROVED
  sector  nuclear
  size    Rs 20,000 crore
  worth reading  yes
  could gain     MTAR Technologies, Walchandnagar Industries, HCC, KSB (pumps), Kirloskar Brothers
```

I built it for one demanding user: me, investing my own savings. It is the public part of a larger private system that has run every day since July 2026.

## How well it works

Scored on 112 real headlines from October to December 2026. Claude drafted the labels; each one is in [data/headlines.csv](data/headlines.csv) with its reason, so you can disagree with it.

| | Real events caught | False alarms |
|---|---|---|
| Rules only | **7 of 8** | 8 |

All eight false alarms are the same mistake: news sites re-running an old approval as if it were new. The live version also checks the publish date, which this test set doesn't have, so treat eight as the worst case. Run it yourself:

```
pip install -r requirements.txt
python -m policy_radar evaluate
```

## What broke, and what I changed

**Old news looked new.** Of the first 39 leads the system gave me, 13 came from announcements between four months and five years old. The feed had publish dates all along. Nothing read them. Now a headline without a recent date is held back, with the reason.

**Web page menus changed the meaning.** A small-loans scheme was filed under railways because the article page had a "Railways" link in its menu. Now the sector comes from the headline only.

**Short words matched inside long ones.** "loa" (letter of award) matched *floating*, *loan* and *download*. Every keyword now matches whole words.

**A plan looked like a decision.** "Awaits Cabinet nod" counted as approved, and "set to issue a tender" counted as issued. A step still to come no longer counts.

**A scandal looked like an opportunity.** A bribery story about a scheme counted as good news for it. Those are now set aside before anything else runs.

Each of these has a test, so it can't come back.

## Two decisions worth arguing about

**The AI never names a company.** Language models invent plausible tickers. Companies come only from a map I wrote by hand, [data/sectors.yaml](data/sectors.yaml): 10 sectors, 77 entries. The cost is that a company I haven't added can't appear.

**Rules first, AI second.** The rules run free, offline and the same way every time. Claude can then act as a second reader (`evaluate --ai`, needs an API key), but it can only remove what the rules found. It stays only if it beats the table above.

## What it doesn't do

It doesn't predict prices, and nothing here is investment advice. It only reads headlines in English. The labels are one reading of 112 headlines, which is enough to catch a bad change and too few to prove a good one.

## Files

| | |
|---|---|
| `policy_radar/rules.py` | stage, size, sector, merging duplicates |
| `policy_radar/headline.py` | holds back old and off-topic news |
| `policy_radar/reader.py` | optional Claude check |
| `policy_radar/evaluate.py` | the scorecard above |
| `data/headlines.csv` | the 112 labelled headlines |
| `tests/` | known answers, mostly past mistakes |

`python -m policy_radar live` reads today's news.

Built with Claude Code. MIT licence.
