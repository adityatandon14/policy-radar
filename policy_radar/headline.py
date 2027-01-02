"""Stops a headline before it does damage. Of the first 39 leads the system produced, 13 were old news and 8 were about something else."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .rules import tidy

MAX_AGE_DAYS = 7
NEEDS = {r"\bkavach\b": r"\brail|\btrain|\bloco|\bsignal|\btrack|\bstation|\bmetro\b"}   # Kavach is a train system and also a common name
NOT_NEW_MONEY = re.compile(r"^(?:opinion|editorial|op-ed|column)\b ?[:|]|\b(?:pulls? up|raps?|flays?|criticis\w+|lambasts?) [^;:]{0,40}\bover\b|\barbitra(?:l|tion)\b|(?<!curb )(?<!fight )(?<!against )(?<!detect )(?<!stop )\bfake\b|\bonly (?:half|a (?:third|quarter|fifth|fraction)) (?:of it |was |is |has been )*(?:spent|used|utili[sz]ed)\b|"      # comment, blame, a court award, a hoax, money left unspent
                           r"\bapprov(?:es|ed|al (?:of|for)) (?:the )?(?:(?:rs\.?|₹) ?[\d.,]+[ -](?:lakh )?(?:crores?|cr) )?(?:selling|ipo|offer for sale|stake sale)\b|\b(?:awarded|approved|sanctioned)\b[^;:]{0,60}\bha(?:s|ve) (?:already |so far )?(?:created|generated|added)\b|"
                           r"\bextends? [^;]{0,30}\b(?:bids?|bidding|tender) (?:submission )?(?:deadline|date)|\bextends? [^;]{0,40}\btenders? (?:till|until|to|by)\b|\b(?:deadline|(?:submission|closing|opening|due) date)s? (?:for|of) [^;]{0,60}\b(?:tender|bids?|auction)\b[^;]{0,20}\bextended\b|\b(?:bids?|bidding|tender) (?:submission |closing |opening |due )?(?:deadline|date)s? (?:for|of) [^;]{0,80}\bextended\b|\bextends? (?:the )?(?:last date|deadline)s? for [^;:]{0,60}\b(?:tender|bids?)\b|(?<!to )\bpostpones? [^;]{0,60}\b(?:tenders?|bids?|auctions?)\b|\bonly (?:one|two|three|\d) (?:bids?|bidders?)\b|\b(?:objects? to|flags? (?:\w+ )?risks?|protests?(?: (?:against|over))?|rall(?:y|ies) against|up in arms over) [^;:]{0,80}\b(?:approved|cleared) by\b|\bhits? (?:an? )?(?:roadblock|hurdle|snag|wall)\b|\b(?:may|might|could|likely to|set to|to) (?:scrap|cancel|withdraw|annul|shelve) [^;]{0,40}\btenders?\b|\bno (?:firm|company|bidder|taker|bid)s?\b|\bfact[- ]?check\b|\bunder-?subscribed\b|\b(?:poor|tepid|lukewarm|muted) response\b|\bunclaimed\b|\bno takers\b|\b(?:zero|single) bids?\b|\border(?:s|ed) [^;]{0,40}\bto pay\b|\b(?:approve[sd]?|clear(?:s|ed)) (?:changes|amendments?|tweaks) (?:to|in) (?:the )?(?:rs\.?|₹)|\bfail(?:s|ed)? to\b|\blapses?\b|\bbonus\b|\bdearness allowance\b|"
                           r"\bapprov(?:es|ed|al (?:of|for)) (?:the )?(?:\w+ )?(?:closure|scrapping|winding[- ]up|withdrawal|cut|reduction(?! in (?:carbon|emission|pollution))|sale|disinvestment|divestment|privati[sz]ation) |"      # money going the other way
                           r"\b(?:approv|clear)\w* (?:the )?(?:raising|hiking|increasing|hike in|increase in) (?:of )?(?:the )?fdi\b|\bfund[- ]?rais(?:e|ing)\b|\butili[sz]e[sd]? [\d.]+ ?(?:%|per ?cent|pc)|\bin limbo\b|\bto re-?tender\b|\bawarded [^;]{0,30}\b(?:penalty|damages|compensation)\b|"
                           r"\b(?:approve[sd]?|clear(?:s|ed))\b(?:(?!\b(?:which|what|who|whom|how|why|when|where|will|can|is|are|stocks?)\b)[^?:;|])*\?|"      # "Cabinet approves Rs 20,000 crore mission? Here's the truth"
                           r"\bnot a (?:single )?rupee\b|\bonly (?:rs\.?|₹) ?[\d.,]+ [\w ]{2,12} of (?:the )?(?:rs\b|₹)|\b(?:slow|under-?)[- ]?spending\b|\bunspent\b|\bloses (?!out)[^;]{0,40}\b(?:tender|contract|order|bid)\b|"
                           r"\b(?:pending|overdue) (?:payments?|dues|bills)\b|\bwrit(?:e|es|ing|ten)[- ]?offs?\b|\b(?:went|goes|lying|lies|remains?|left) unused\b|"
                           r"\bre-?(?:issues|floats|tenders|invites) [^;]{0,60}(?:\brs\b|₹)|"
                           r"\b(?:approve[sd]?|clear(?:s|ed)|sanction(?:s|ed)) (?:rs\.?|₹) ?[\d.,]+[ -](?:lakh )?(?:crores?|cr)\b (?:\w+ ){0,2}?(?:compensation|arrears|dues|loan waivers?)\b|\b(?:bags?|gets?|secures?|raises?|receives?|wins?|signs?) (?:an? )?(?:rs\.?|₹) ?[\d.,]+[ -](?:lakh )?(?:crores?|cr) (?:\w+ )?(?:loans?|debt|refinancing)\b|\b(?:scheme|project|mission|plan|corridor|funds?) (?:\w+ )?(?:lies|lying|sits|sitting) idle\b|\b(?:approval|nod|clearance|tender|contract)\b[^;]{0,60}\bchallenged in\b|\b(?:petition|plea|pil) (?:challenges|against|seeks)\b|^(?:rec|pfc|ireda|hudco|irfc|nabfid|iifcl|sbi|world bank|adb|aiib)(?: ltd| limited)? (?:has )?sanction(?:s|ed)\b|\bsanctions [^;]{0,40}\bloans?\b(?! (?:scheme|fund|guarantee))|"
                           r"\bda hike\b|\byet to come\b|\border (?:inflows?|intake)\b|\b(?:awarded|signed|approved|sanctioned|cleared)\b[^;]{0,60}\b(?:so far|this (?:fiscal|financial year|year so far))\b|\bbail-?out\b|\basks? why\b|\battach(?:es|ed) (?:assets|property|properties)\b|(?:\brs\.?|₹) ?[\d.,]+[ -](?:lakh )?(?:crores?|cr) valuation\b|\b(?:pay|wage|salary) (?:hike|revision)\b|\b(?:pension|provident fund|gratuity) (?:scheme|hike|plan)?\b|\b(?:draws?|attracts?|gets?|receives?|sees?) (?:one|two|three|four|five|six|seven|eight|nine|ten|\d+) (?:bids?|bidders?)\b|\btenders?\b[^;]{0,30}\b(?:explained|flaws?|lapses|oversubscribed|re-?bid|lowest (?:tariff|bid) (?:at|of))\b|^how (?:the )?[^;]{0,80}\b(?:approved|cleared|sanctioned) by [^;]{0,20}\bchanged\b|^cost (?:overrun|escalation)\b|\bcosts? of [^;]{0,80}\b(?:approved|cleared|sanctioned)\b[^;]{0,20}\b(?:doubles?|triples?|rises?|jumps?|soars?|balloons?|escalates?)\b|\bnow (?:to )?costs? (?:rs\.?|₹)|\b(?:work|construction) (?:begins|starts|under ?way|progresses|resumes) (?:on|for) |\b(?:approved|cleared|sanctioned) by [^;]{0,20}\bpushed to\b|(?<!to )(?<!will )(?<!may )\b(?:lays?|laid) (?:the )?foundation(?: stones?)? |\breviews? (?:the |progress |status )?(?:of )?(?:the )?(?:rs\.?|₹)|\b(?:barred|banned|debarred|disqualified|allowed to bid|eligible)\b[^;]{0,60}\b(?:tenders?|bids?|contracts?)\b|\bapproves? [^;:]{0,40}\b(?:equity sale|stake sale|listing of|share sale)\b|\b(?:still|only|remains?|stays?) (?:only )?on paper\b|\b(?:court|hc|sc|tribunal|cci) (?:upholds|backs|clears|restores|refuses|dismisses)\b|\bmoves? (?:the )?(?:\w+ )?(?:high court|supreme court|court|hc|sc|tribunal)\b|\bin (?:the )?(?:fray|race)(?= (?:for|to (?:win|bag|build|supply))\b|$)|\b(?:poll|election) (?:gimmick|stunt|sop)\b|\b(?:approved|cleared|sanctioned)\b[^;]{0,60}(?:\bwithout (?:\w+ )?(?:study|survey|approval|clearance|tender|land)\b|,? but (?:no|work|still|not)\b)|\b(?:faces?|runs? into|mired in) (?:\w+ ){0,2}(?:hurdles?|hitch(?:es)?|opposition|protests?|resistance|trouble)\b|^[^;:]{0,40}\bcompletes [^;]{0,60}\b(?:sanctioned|approved|cleared)\b|\b(?:bidders?|firms?|companies) [^;]{0,80}\b(?:seek|want|ask for) more time\b|\bdenies\b[^;]{0,40}\b(?:approv|clear|nod|tender)|\bapproves? (?:an? |the )?mous?\b|\bapprov(?:es|ed) (?:an? )?(?:rs\.?|₹) ?[\d.,]+[ -](?:lakh )?(?:crores?|cr) (?:cut|reduction)\b|\b(?:cuts|trims|slashes|shrinks) [^;]{0,40}\btenders?\b|\bhike in (?:\w+ )?(?:fares?|tariffs?|freight rates?)\b|\b(?:surrender(?:s|ed)?|hand(?:s|ed) back) (?:rs\.?|₹)|\bspen[dt]s? (?:only|just)\b|\b(?:capex|budget|funds?) utili[sz]ation\b|"
                           r"\b(?:line|project|scheme|mission|plan|corridor)s? (?:is |are |still |remains? |sanctioned (?:in|for) \w+ )*stuck\b|\bmiss(?:es|ed) (?:\w+ )?deadlines?\b|\bshadow cabinet\b|\bto dedicate (?:projects worth )?(?:rs\.?|₹)|\btax refunds?\b|\brigged\b|\b(?:approval|nod|tender|contract)\b[^;]{0,60}\b(?:illegal|unlawful|invalid)\b|\bdischarges [^;]{0,60}\btenders?\b|\bspen(?:t|ds) (?:rs\.?|₹) ?[\d.,]+ [\w ]{2,12} of\b|\b(?:allocat\w+|outlay|budget)\b[^;]{0,60}\b[\d.]+ ?(?:%|per ?cent|pc) (?:used|spent|utili[sz]ed)\b|\bto lay (?:the )?foundation stones? (?:of|for) [^;]{0,80}\b(?:approved|cleared|sanctioned)\b|\bslams?\b[^;]{0,60}\b(?:approv\w+|nod|tender|contract)\b", re.I)
# A total for past years, or an old approval looked back on.
LOOKING_BACK = re.compile(r"\b(?:approved|awarded|sanctioned|cleared|signed)\b[^;]{0,80}?(?:(?<!announced )(?<!proposed )\blast (?:year|month)\b|\bsince (?:19|20)\d\d\b|\bin (?:the )?(?:last|past) \w+ (?:years|months)\b)|"
                          r"\bha(?:s|ve) (?:approved|awarded|sanctioned|cleared|signed)\b[^;]{0,80}?\bin \w+ years\b|^in (?:the )?(?:last |past )?\w+ years,|^(?:a|one|two|three|five|\d+) years? (?:of|on)\b|^throwback\b|"
                          r"^(?:\w+|\d+) (?:years?|months?) (?:after|since) [^;,]{0,60}\b(?:approved|approval|nod|cleared|sanctioned|awarded|signed)\b(?![^;]*\b(?:approves|clears|okays|signs|wins|bags|awards|issues|floats|invites|tenders?|bids?|contracts?|orders?)\b)|"
                          r"\byear[- ]?ender\b|\byear[- ]end (?:review|round-?up|wrap|recap|special)\b|\byear in review\b|\b20\d\d (?:in )?review\b|^(?:flashback|rewind|recap|looking back)\b|\b(?:deals|decisions|approvals|projects|orders|schemes|stories|highlights|milestones) of 20\d\d\b", re.I)
# "Railways in 2026: ..." and "gets record budget in 2026" are about a year that's over, if they come out in 2027.
YEAR_OVER = re.compile(r"(?<!launched )(?<!started )(?<!announced )(?<!proposed )(?<!conceived )(?<!opened )\bin (20\d\d)(?=:|$)", re.I)
# "Approved in 2019" and "awarded in FY26" are old once that year is over.
DATED = re.compile(r"\b(?:approved|awarded|sanctioned|cleared|signed)\b[^;]{0,80}?(?<!launched )(?<!started )(?<!announced )(?<!proposed )(?<!conceived )(?<!opened )\bin (?:(?:(?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)\w*,? )?(?P<year>(?:19|20)\d\d)(?![-\d])|(?:fy ?(?:20)?|20\d\d-(?:20)?)(?P<fy>\d\d)\b)", re.I)
# These use rupees and have cabinets too.
_OTHERS = (r"(?:china|chinese|japan|japanese|israel|israeli|german|germany|british|uk|us|australian?|russian?|french|south korean?|taiwan|thai|thailand|malaysian?|indonesian?|singapore|vietnam|bhutan|saudi|uae|"
           r"trump|iranian?|iraqi?|turkish|turkey|dutch|italian|spanish|polish|poland|ukraine|kenyan?|egyptian?|pakistani?|nepali?|nepalese|bangladeshi?|sri lankan?)(?:['’]s)?")
ABROAD = re.compile(r"\b(?:pakistan|nepal|sri lanka|mauritius|bangladesh)(?:i|ese|n|['’]s)?\s+(?:federal |interim )?(?:cabinet|government|govt|parliament)\b|\bfederal cabinet\b|\becnec\b|\bpentagon\b|"
                    rf"\b{_OTHERS}\s+(?:cabinet|air force|army|navy|military|mod|defen[cs]e (?:ministry|budget))\b|^{_OTHERS} (?:signs?|awards?|orders|buys|hikes|raises)\b|"
                    r"\b(?:bags?|wins?|secures?) [^;]{0,60}\b(?:orders?|contracts?|projects?)(?: (?:of|worth) (?:rs\.?|₹) ?[\d.,–-]+ [\w ]{2,12}?)? (?:in|from) (?:the )?(?:saudi(?: arabia)?|uae|oman|qatar|kuwait|bangladesh|nepal|sri lanka|bhutan|africa|kenya|tanzania|egypt|us|usa|uk|europe|australia|indonesia|malaysia|vietnam|thailand|middle east)\b", re.I)

AMOUNT = re.compile(r"(?:\brs\.?|₹|\binr)\s*\d", re.I)   # "- Rs 9,000 crore outlay" is the news, not the publisher


def clean(title: str) -> str:
    """Google News adds ' - Publisher'. 'indiagazette.com' once counted as an official gazette notice."""
    title = tidy(title)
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
    return wrong_kind(t, when)


def wrong_kind(title: str, when: datetime | None = None) -> str | None:
    """The checks that need only the words. `when` is the day it was published, or today."""
    t, when = clean(title), when or datetime.now(timezone.utc)
    for word, context in NEEDS.items():
        if re.search(word, t, re.I) and not re.search(context, t, re.I):
            return f"wrong subject: {re.search(word, t, re.I).group(0)}"
    if m := NOT_NEW_MONEY.search(t):
        return f"not an approval: {m.group(0)}"
    if m := LOOKING_BACK.search(t):
        return f"looks back: {m.group(0)}"
    if (m := DATED.search(t)) and (int(m["year"]) < when.year if m["year"] else 2000 + int(m["fy"]) < when.year + (when.month > 3)):      # India's financial year ends in March
        return f"looks back: {m.group(0)}"
    if (m := YEAR_OVER.search(t)) and int(m[1]) < when.year:
        return f"looks back: {m.group(0)}"
    if m := ABROAD.search(t):
        return f"another country: {m.group(0)}"
    return None
