# india-policy-radar

[![tests](https://github.com/adityatandon14/india-policy-radar/actions/workflows/test.yml/badge.svg)](https://github.com/adityatandon14/india-policy-radar/actions/workflows/test.yml)

Reads Indian policy news, separates approved money from rumours, and lists the companies that could gain.

![A headline about a Rs 20,000 crore nuclear plan goes in. Out come the stage, approved, and five companies that could gain](docs/example.png)

When the government approves a big plan, the news is about the minister. Much of the money goes to suppliers the article never names. And most policy headlines aren't real money yet: "awaits Cabinet nod" and "Cabinet approves" look almost the same.

I started doing this by hand for my own savings. It led me to Diamond Power, which more than doubled between May and December 2026, and to Bhagyanagar India. Other picks lost money. So the tool does the reading, and a person makes the last call.

## Results

On 112 real headlines from October to December 2026:

| What I checked | Result |
|---|---|
| Real approvals caught | **7 of 8** |
| Headlines left to read | **24 of 112** |
| False alarms among those | **8** |

The other 16 are 15 reports of the 7 real approvals, since several papers cover each one, and one that was too close to call. All eight false alarms are old approvals that a news site ran again as new. Every label is in [data/headlines.csv](data/headlines.csv) with its reason.

## Try it

```
git clone https://github.com/adityatandon14/india-policy-radar && cd india-policy-radar
pip install -r requirements.txt
```

```
$ python -m policy_radar check "Cabinet approves Rs 20,000 crore nuclear SMR mission under atomic energy plan"
  stage   APPROVED
  sector  nuclear
  size    Rs 20,000 crore
  worth reading  yes
  could gain     MTAR Technologies, Walchandnagar Industries, HCC, KSB (pumps), Kirloskar Brothers
```

`python -m policy_radar live` reads today's news. `python -m policy_radar evaluate` repeats the results above.

## How it works

```mermaid
flowchart LR
  A["Headline"] --> B{"New, and<br/>about India?"}
  B -- no --> X["Held back,<br/>with the reason"]
  B -- yes --> C{"Is the money<br/>approved?"}
  C -- "not yet" --> Y["Still a rumour"]
  C -- yes --> D["Look up the sector in<br/>a fixed map"]
  D --> E["Companies that<br/>could gain"]
```

**The AI never names a company.** Language models invent plausible tickers. Companies come only from a fixed map, [data/sectors.yaml](data/sectors.yaml), so one I haven't added can't appear.

**Rules first, AI second.** The rules run free, offline and the same way every time. Claude can act as a second reader (`evaluate --ai`, needs an API key), but it can only remove what the rules found.

## What broke, and what I changed

**Old news looked new.** Of the first 39 leads the system gave me, 13 came from announcements between four months and five years old. The feed had publish dates all along. Nothing read them. Now a headline without a recent date is held back, with the reason.

**Web page menus changed the meaning.** A small-loans scheme was filed under railways because the article page had a "Railways" link in its menu. Now the sector comes from the headline only.

**Short words matched inside long ones.** "loa" (letter of award) matched *floating*, *loan* and *download*. Every keyword now matches whole words.

**A plan looked like a decision.** "Awaits Cabinet nod" counted as approved, and "set to issue a tender" counted as issued. A step still to come no longer counts.

**A scandal looked like an opportunity.** A bribery story about a scheme counted as good news for it. Those are now set aside before anything else runs.

Each of these has a test, so it can't come back.

## Limits

It doesn't predict prices, and nothing here is investment advice. Two stocks that worked are a story, not a track record. It only reads headlines in English. 112 headlines are enough to catch a bad change and too few to prove a good one.

Problems I haven't solved are in the [issues](https://github.com/adityatandon14/india-policy-radar/issues).

MIT licence.
