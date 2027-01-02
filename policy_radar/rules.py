"""The part that runs without any AI: how real is this news, how big is it, and which sector is it about?

Every odd-looking rule here fixes a mistake the system made on live news. tests/test_rules.py keeps each one fixed.
"""
from __future__ import annotations

import html
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent.parent / "data"

# A minister talking and a cabinet approving money are different things. Order matters.
STAGES = ["RUMOUR", "ANNOUNCED", "APPROVED", "BUDGETED", "TENDERED", "IMPLEMENTED"]
BODY = r"(?:\bparliament|cabinet(?: committee on (?:economic affairs|security)| panel)?(?: of india)?|\bccea|\bccs|\bdac|defen[cs]e acquisition council|\b(?:defen[cs]e|def) (?:ministry|panel)|\bministry of defen[cs]e|\bmod|\bnct(?! of\b)|\brailway board|\b(?:railways?|rail|power) ministry|\bministry of (?:railways|power)|\brailways(?= (?:approves|clears|sanctions) (?:rs|₹)))"      # all of these can approve money
# Whole words only: "loa" once matched "floating", "loan" and "download".
WHEN = r"(?:today|yesterday|finally|formally|on \w+day|, [^,]{3,60},)"      # "Cabinet on Wednesday approved", "Cabinet, chaired by the PM, approves"
# "Rs 20,804-crore rail expansion approved", with nobody named. Only at the end of a headline, and only if nothing in it says "not yet".
PLAIN = r"(?:^|: )(?!(?:how|why|when|was|is|did)\b)(?!.*\b(?:dues|arrears|loans?|land|bills?)\b)(?:[^:;,]|,(?=\d))*(?:\brs\b|₹)(?:[^:;,]|,(?=\d))*(?<! be)(?<! get)(?<! not)(?<! yet)(?<! never)(?<! being) (?:approved|okayed|cleared)\s*$"
BY_BODY = r"(?:(?:approved|cleared|okayed|ratified) by|(?:approval|nod|clearance|go[- ]ahead|green light|green signal) (?:from|of|by)) (?:the |union )*" + BODY
# The other ways Budget day is written: "Defence budget pegged at Rs 7.85 lakh crore", "Budget 2026: Defence spending gets massive Rs 7.84 lakh crore boost". A wish before the Budget isn't one.
BUDGET_IS = (r"^(?=.*\bbudget\b)(?!.*\b(?:likely|expect\w*|may|might|could|should|must|sought|seeks?|demand(?:s|ed)|wants?|wish ?list|hopes?|urges?|needs?|calls? for|market value|pre-?budget|ahead of|analysts?|economists?|experts?|estimate[sd]?|revised|spent|slashed|trimmed|cut to|pakistan\w*|china\w*)\b)(?:"
             r".*\b(?:budget|outlay|capex|spending|expenditure|allocation) (?:is |was )?(?:pegged at|pegs at|(?<!spending )(?<!expenditure )crosses|fixed at|set at|up (?:by )?[\d.]+(?:%| per ?cent| pc) (?:to|at)|to (?:rise|increase) (?:by )?[\d.]+(?:%| per ?cent| pc)? ?(?:to|at)) (?:rs|₹)"
             r"|.*\b(?:fm|sitharaman|finance minister|budget(?: 20\d\d(?:-\d\d)?)?) (?:provides|announces|proposes|unveils|gives) (?:an? )?(?:new )?(?:rs|₹)|.*(?:\brs\b|₹)[^;:]{0,60}(?:, (?:says|announces) (?:fm|sitharaman|finance minister)\b| announced in (?:the )?(?:union )?budget(?: 20\d\d(?:-\d\d)?)?\s*$|: (?:fm|sitharaman|finance minister)(?: \w+)? in (?:the )?(?:union )?budget speech\b)"
             r"|(?:union )?budget[^:]{0,12}: [^:]*(?:\brs\b|₹)[^;:]{0,60} (?<!to be )announced\s*$|.*(?:\b(?:defen[cs]e|railways?|rail|capital)(?:['’]s?)? (?:capital )?(?:outlay|capex|allocation)|\b(?:outlay|capex|allocation) for [\w ]{3,30}) at (?:an? )?(?:record |all-time high )?(?:rs|₹)|.*(?:\brs\b|₹)[^;:]{0,25}\bcrore allocation for\b|.*\bbudget(?: 20\d\d(?:-\d\d)?)? (?:highlights|live(?: updates)?|key (?:announcements|takeaways)): (?:rs|₹)[^;:]{0,25}\bcrore for\b"
             r"|.*\bspending gets (?:an? )?(?:massive |record |big )?(?:rs|₹)|.*\bbudget(?: 20\d\d(?:-\d\d)?)? (?:provides|earmarks|allots) (?:rs|₹)|.*(?:\brs\b|₹)[^;:]{0,60}\bfor (?:the )?(?:defen[cs]e|railways?|indian railways)(?: (?:ministry|sector))? in (?:the )?(?:union )?budget\b)")
# The Defence Acquisition Council, when the headline calls it "Govt" or "India": "Govt clears massive Rs 79,000 crore defence buys".
DEFENCE_BUY = r"\b(?:govt|government|centre|india|rajnath(?: singh)?[- ]led council) (?:clears|approves|okays|greenlights|gives nod (?:for|to)) (?!.*\b(?:dues|arrears|exports?)\b)(?=.*(?:\brs\b|₹)).{0,60}\b(?:(?:defen[cs]e|military|missile) (?:buys?|purchases?|acquisitions?|procurement|hardware|deals?)|for (?:the )?armed forces|deals? (?:to buy|for) [^;:,]{0,40}\b(?:jets?|aircraft|submarines?|missiles?|helicopters?|warships?|frigates?|tanks?|howitzers?|radars?|drones?))\b"
STAGE_PATTERNS = [
    ("IMPLEMENTED", r"(?<!to be )(?<!will be )(?<!be fully )(?<!to become )(?:commissioned|inaugurat|operational(?! (?:efficienc|loss|cost|expense|performance|revenue|profit|ratio|surplus|guideline|issue))|disbursed)|\bcommissions (?:rs|₹)"),
    ("TENDERED", r"\btender|\bbids? (?:are )?invited|\binvit(?:es?|ed|ing)\b.{0,25}\bbids?\b|\brfp\b|awarded(?! (?:for|as|(?:the )?(?:best|top))\b)|contract signed|order won|\border wins?\b(?! hopes?\b)|\bwins\b.{0,15}(?:\brs\b|₹).{0,60}\b(?:bids?|auctions?)\b|\bloas?\b|"
                 r"\b(?:bags?|wins?|secures?|bagging|winning|securing)\b.{0,60}(?<!court )\b(?:orders?|contracts?)\b|(?<!to )(?<!may )(?<!will )(?<!could )\b(?:awards?|signs?|inks?|seals?)\b.{0,60}\bcontracts?\b|(?<!to )(?<!may )(?<!will )(?<!could )\bawards (?:an? )?(?:rs|₹)[^;:]{0,60}\b(?:projects?|works|packages?)\b|\b(?:mod|ministry|govt|government|india) (?:signs|inks|seals) (?:\w+ )?(?<!loan )deals? (?:with|for)\b.{0,90}\bworth (?:rs|₹)|\bmod (?:signs|inks|seals) (?:deals|pacts) worth (?:rs|₹)|\b(?:mod|ministry|govt|government|india) seals (?:an? )?(?:rs|₹).{0,60}(?<!loan )\bdeals?\b|"
                 r"\b(?<!hopes of )(?:gets?|receives?|receiving|places?|signs?|inks?)\b.{0,15}(?:\brs\b|₹).{0,60}(?<!court )(?<!demand )(?<!tax )(?<!penalty )\b(?:orders?|contracts?|deals?|pacts?)\b|\bletters? of (?:award|acceptance)\b|\b(?:gets?|receives?|bags?|wins?|secures?)\b.{0,15}\b(?:lois?|letters? of intent)\b|(?:\brs\b|₹).{0,60}\b(?:mod|ministry|govt|government|india) (?:signs|inks) (?:contracts?|deals?|pacts?)\b|\bseeks bids\b|(?<!may )(?<!to )(?<!could )\bemerge[sd]? as (?:the |an? )?(?:successful|lowest|l-?1|winning) bidder\b|\bdeclared (?:as )?(?:the )?(?:l-?1\b|(?:successful|lowest|winning) bidder\b)|(?<!may )(?<!to )(?<!could )(?<!will )\bemerge[sd]? (?:as )?l-?1\b|(?<!not )(?<!not the )\blowest bidder for (?:rs|₹)|"
                 r"(?<!to )(?<!may )(?<!will )(?<!could )(?<!hopes of )\b(?:gets?|receives?|wins?|bags?|secures?)\b (?:\w+ )?(?<!court )(?<!demand )(?<!tax )(?<!penalty )(?<!stay )(?:(?:orders?|contracts?) worth|contracts? for\b[^;:]{0,60}\b(?:at|worth)) (?:rs|₹)|(?<!to )(?<!may )(?<!will )(?<!could )\b(?:wins|bags|secures) (?:an? )?(?:rs|₹)[^;:]{0,60}(?<!loan )(?<!funding )\bdeals?\b|"
                 r"\b(?:bags|wins|secures) (?!(?:\w+ )?(?:approvals?|nod|clearance|award|praise|loans?|funding|finance|case)\b)(?=.{0,80}(?:\brs\b|₹)).{0,60}\b(?:projects?|transmission schemes?)\b|\bpower ?grid (?:corp(?:oration)? )?gets (?:rs|₹).{0,60}\btransmission (?:projects?|schemes?)\b"),
    ("BUDGETED", r"budget allocat|\ball(?:ocates|ots) (?:a )?(?:record )?(?:rs|₹)|(?<!be )\ballocated (?:an? )?(?:record |all-time high )?(?:rs|₹)|\bsets aside (?:rs|₹)|\b(?:gets|receives) (?:a )?(?:record )?(?:rs|₹).{0,60}\bin (?:the )?(?:union )?budget\b|\bbudget\b.{0,40}\bgets (?:a )?(?:record )?(?:rs|₹)|"
                 r"\b(?:budget|allocation|outlay|capex)(?: for [\w ]{3,40}?)? (?:hiked|raised|increased|doubled|enhanced|soars|rises|jumps|climbs)\b.{0,15}\bto (?:rs|₹)|\bbudget 20\d\d(?:-\d\d)?: (?:rs|₹)[^;]{0,25}crore (?:capex |outlay |allocation |capital )?for\b(?!.*\b(?:likely|expected|sought|demand))|\bbudget 20\d\d(?:-\d\d)?: record (?:high )?(?:rs|₹)[^;]{0,25}crore for\b(?!.*\b(?:likely|expected|sought|demand))|"
                 r"\bbudget(?: 20\d\d(?:-\d\d)?)?: (?:the )?(?:[a-z]+ ){1,3}(?:soars|rises|jumps|climbs|gets (?:an? )?(?:(?:massive|record|all-time high(?: of)?|highest-ever|big) )+)(?: ?to)? ?(?:rs|₹)(?![^;]{0,40}\bmarket value)|\bbudget\b[^;]{0,40}\ballocation (?:is |was )?(?:set|pegged|fixed) at (?:rs|₹)|"
                 r"(?<!may )(?<!to )\b(?:sitharaman|fm|finance minister|govt|government|centre) (?:hikes|raises|boosts|increases) (?:the )?(?:defen[cs]e|railways?|rail) (?:budget|outlay|capex|allocation)\b.{0,15}\bto (?:rs|₹)|"
                 r"\b(?:govt|government|centre) (?:doubles|hikes|raises|boosts|increases) (?:the )?(?:[\w-]+ ){1,5}(?:outlay|budget) to (?:rs|₹)|"
                 + BODY + r"(?:[^;:]{0,80},)? (?:raises|hikes|boosts|doubles|increases|enhances|expands) (?:the )?(?:[\w-]+ ){0,5}?outlay\b.{0,60}(?:rs|₹)|" + BUDGET_IS + r"|outlay of|crore allocated|earmark(?:s|ed)\b|sanctioned|\bsanctions (?:rs|₹)"),
    ("APPROVED", BODY + rf"(?:['’]s)?(?: (?:led|headed|chaired) by [^,:;]{{2,40}}?)?(?: ?{WHEN})? (?:has |on \w+day |also |gives? |gave |given |grants? |granted |accords? |shows? |its |in-principle |(?:an? )?(?:rs\.?|₹) ?[\d.,]+[- ](?:lakh[- ])?crore (?=go[- ]ahead|nod|approval|clearance|green)|ex[- ]post[- ]facto |final |formal |(?:stamp|seal) of )*(?:approve[sd]|clear(?:s|ed)(?! (?:(?:the )?air\b|(?:\w+ )?(?:dues|arrears|bills|doubts|backlog)\b))|ok(?:ay)?(?:s|ed)|passe[sd]|ratifie[sd]|adopt(?:s|ed)(?! (?:an? )?resolution)|nods?|approval|clearance|green[- ]?li(?:ght(?:s|ed)?|t)|green signal|thumbs[- ]up|go[- ]ahead|signs off on|signed off on|(?<=cabinet )(?:backs(?! (?:down|off|out)\b)|endorse[sd])|sanction(?= (?:to|for)\b)|aon|acceptance of necessity)\b|" + BY_BODY + "|" + PLAIN + "|" + BODY + r"(?: (?:decisions?|meeting|meet))?(?: today)?[:;] .{0,80}(?:(?<!be )(?<!get )(?<!not )(?<!yet )\bapproved|\bgets? (?:the |final |its )?nod)\b|" + DEFENCE_BUY + "|" + BODY + r" (?:extends|expands) .{3,80} with (?:an? )?(?:total |enhanced |revised )?(?:outlay of )?(?:rs|₹)|\b(?:govt|government|centre) (?:approves|clears|okays) (?=[^;]*(?:\brs\b|₹))[^;]*\b(?:after|at|post|following) (?:the |union )*cabinet (?:meet|meeting|briefing)\b|\bccea\b|notified(?! of\b)|\b(?:govt|government|centre|ministry|meity|mnre) notifies (?!.*\b(?:guidelines|draft|rules|norms)\b)|\bgazette\b"),
    ("ANNOUNCED", r"announce|unveil|launches|proposes|plans to|scheme for|\bmissions?\b"),
]
# "Awaits cabinet nod" and "cabinet approval likely" are hopes, and a tender "set to be issued" is a plan. They are removed before reading the stage.
PENDING = re.compile(r"\b(?:if|unless|despite|even after|when will|will|once) (?:the |union |final )*" + BODY + r"(?:['’]s)? (?:approve[sd]?|clear(?:s|ed)?|okays|nods?|approval|clearance)\b|"
                     r"\b(?:wants?|demands?|seeks?)\b[^;]{0,60}?\ballocated\b|"
                     r"\b(?:await\w*|seek\w*|sought|pending|needs?|for|to get|may get|no|without|ahead of|before|hop(?:es?|ing) (?:of|for))\s+(?:the |union |final )*" + BODY + r"(?:['’]s)? (?:nod|approval|clearance|go[- ]ahead|green light|green signal)|"
                     r"\b(?:await\w*|seek\w*|sought|pending|needs?|for|to get|may get|no|without|ahead of|before|hop(?:es?|ing) (?:of|for))\s+(?:the |its |final )*(?:approval|nod|clearance|go-ahead) (?:from|of|by) (?:the |union )*" + BODY + r"|"
                     r"\b(?:to be|be|not|never) (?:approved|cleared|okayed|ratified) by (?:the |union )*" + BODY + r"|"
                     r"\b(?:years?|months?|decades?) (?:after|since) (?:the |union )*" + BODY + r" (?:nod|approval|approved|cleared|okayed)\b|"
                     + BODY + r" (?:nod|approval|clearance) (?:is )?(?:to follow|hopes?|awaited|pending|sought|denied|refused|withheld|next\b|soon(?! after)|not (?:given|needed|required|necessary)|(?:likely|expected)(?! to))\b|"
                     + BODY + r" (?:nod|approval|clearance) (?:for|to|on) (?:[^;:,]|,(?=\d)){0,80}?\b(?:(?:likely|expected)(?! to)|soon(?! after)|awaited|next week)\b|"
                     r"\b(?:hasn|didn|haven)['’]?t (?:the |union )*" + BODY + r" approve[sd]?\b|"
                     r"\b(?:to|may|will|could) (?:soon )?(?:double|raise|hike|increase|enhance|expand)\b[^;]{0,15}?\boutlay of\b|"
                     r"\btenders? (?:for|worth) [^;]{0,60}?\b(?:likely\b(?! to)|(?:to|will|may) be (?:issued|floated|invited))|"
                     r"\bccea (?:to|may|will|likely to) \w+|"
                     r"\b(?:to|may|will|could|await\w*|expect\w*|hop\w+ for|no)\b (?:soon )?(?:get |receive |secure )?(?:an? |the )?letters? of (?:award|acceptance)\b|"
                     r"\b(?:to|may|will|could) (?:soon )?(?:win|bag|secure|get|receive|sign|ink|place|award)\b(?:(?!(?:\bas |: )(?:the |union )*" + BODY + r")[^;]){0,60}?\b(?:orders?|contracts?|deals?|pacts?)\b|"      # but in "Navy to get submarines as CCS clears Rs 36,000 crore deal" the deal is cleared
                     r"\bhop(?:eful|ing) of (?:winning|bagging|securing|getting)\b[^;]{0,60}?\b(?:orders?|contracts?|deals?)\b|"
                     r"\b(?:plans|planning|mulls|considers|readies|prepares|preparing|drafts?) (?:to|an?|new|rs|₹)[^;]{0,60}?\btenders?\b|"
                     r"\b(?:demands?|wants?|seeks?|to get|may get)\b[^;]{0,60}?\bbudget allocat\w*|"
                     r"\b(?:once|when|until|not|not yet|yet to be(?:come)?|non)[\s-]+(?:fully )?(?:operational|commissioned)\b|"
                     r"\b(?:to|may|will) (?:soon )?(?:be )?inaugurat\w*|"
                     r"\b(?:to|may|will) (?:soon )?(?:issue|float|invite)\b[^;]{0,60}?\b(?:tenders?|bids?)\b|"
                     r"\btenders? (?:soon|(?:likely|expected)(?! to)|(?:can|to|may|will|likely to|expected to) be (?:issued|floated|invited))\b")
_RS, _NUMBER, _UNIT, _TO = r"(?:\brs\.?|₹|\binr|\brupees|\bworth|\b(?:approves|clears)(?= \d)|\bcost(?:s|ing| of)(?= \d)|\bat(?= \d)|\bof(?= [\d,.]+[- ](?:lakh[- ])?(?:crores?|cr)\b))\s*", r"\d[\d,]*(?:\.\d+)?", r"(?:la(?:kh|c)s?|l)[-\s]+cr(?:ores?)?\b|k[-\s]*cr(?:ores?)?\b|thousand[-\s]+cr(?:ores?)?\b|trillion|trn\b|tn\b|crore|cr\b|bn|billion|million|mn\b", r"\s*(?:[-–—]|to\b)\s*"
# "Rs 20,000-25,000 crore" is one amount, and so is "Rs 20,000 crore to Rs 25,000 crore". The lower end counts.
SIZE = re.compile(rf"{_RS}({_NUMBER})(?:{_TO}(?:{_RS})?{_NUMBER})?[-\s]*({_UNIT})(?:s?{_TO}{_RS}({_NUMBER})[-\s]*({_UNIT}))?", re.I)
RUPEES_LAST = re.compile(rf"(?<![\w.,])(?<!rs )(?<!₹)({_NUMBER}[-\s]*(?:{_UNIT}))[-\s]+rupees?\b", re.I)      # "19.9 billion rupees", the way Reuters writes it
# A corruption story about a scheme is not good news for the scheme.
BAD_NEWS = re.compile(
    r"on hold|\bcancel|\bscrap(?:s|ped)\b|defer(?:s|red)\b|stalled|withdr(?:aws|awn|ew)\b|shelve[sd]\b|delays?\b|put off|reject(?:s|ed)\b|struck down|opposes|\bquash(?:es|ed)\b|\bannul(?:s|led)\b|\brevok(?:es|ed)\b|\bterminat(?:es|ed)\b|irregularit|"
    r"\b(?:court|hc|sc|tribunal)\b.{0,15}\bstay(?:s|ed)\b|briber|scam|\bcag\b|(?<!anti-)\bfrauds?\b|\bprobes?\b|\b(?:raises?|flags?) concerns?\b|\b(?:panel|opposition|court|congress|bjp|aap|tmc|dmk|cpi(?:\(m\)|-m|m)?|mps?|leaders?|unions?|activists?|experts?) questions?\b(?=[^;]*\b(?:approv\w+|nod|clear\w+|contracts?|tenders?|deals?|award\w*|orders?)\b)|\barrest(?:s|ed)?\b|chargesheet|\bcbi\b|\bed\b raid|net worth", re.I)


def tidy(text: str) -> str:
    """Feeds send "&#8377;", non-breaking spaces and invisible marks. They look right on screen, but no rule matches them."""
    text = "".join(c for c in html.unescape(html.unescape(text or "")) if unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[\u2018\u201c\u201d\"]|(?<!\\w)['\u2019]|(?<!s)['\u2019](?!\\w)", "", text.replace("\u2011", "-")).split())      # 'Cabinet' in quotes is still the Cabinet


@lru_cache(maxsize=1)
def sectors() -> dict:
    return yaml.safe_load((DATA / "sectors.yaml").read_text(encoding="utf-8"))


def stage(text: str) -> str:
    low = re.sub(r"\s*\((?:ccea|ccs|dac|mod|nct)\)", "", RUPEES_LAST.sub(r"Rs \1", text).lower())      # "Cabinet Committee on Security (CCS) approves"
    low = PENDING.sub(" ", re.sub(r"\binr\b", "rs", low))
    return next((s for s, pattern in STAGE_PATTERNS if re.search(pattern, low)), "RUMOUR")


def stage_rank(s: str) -> int:
    return STAGES.index(s) if s in STAGES else 0


def size_crore(text: str) -> float | None:
    """Largest rupee amount in the text, in crore (1 crore = 10 million). A range counts as its lower end."""
    def crore(number: str, unit: str) -> float:
        value, unit = float(number.replace(",", "")), unit.lower()
        if unit[0] == "k" or unit.startswith("thousand"):
            return value * 1000
        if unit[0] in "lt":                                 # 1 trillion = 1 lakh crore
            return value * 100_000
        if unit in ("million", "mn"):
            return value / 10
        return value * 100 if unit in ("bn", "billion") else value      # the amount is in rupees: 1 billion = 100 crore
    text = RUPEES_LAST.sub(r"Rs \1", text)
    found = []
    for m in SIZE.finditer(text):
        low, high = crore(m[1], m[2]), crore(m[3], m[4]) if m[3] else 0
        rise = high and re.search(r"\bfrom\s*$", text[:m.start()], re.I)
        found.append(high if rise or high > 2 * low else low)       # "raised from Rs 500 crore to Rs 9,000 crore" is a change, not a range
    return max(found, default=None)


# "To attract Rs 50,000 crore investment" is a hope about other people's money, not the size of the scheme.
HOPED_FOR = re.compile(r"\b(?:to|will|may|could|would)\s+(?:help\s+)?(?:attract|draw|save|bring in|generate|mobili[sz]e|unlock|trigger|spur|catalyse)\b[^;]{0,30}?" + SIZE.pattern
                       + r"|\b(?:expected|projected|estimated|targeted|private) investments? (?:of |worth )?" + SIZE.pattern + r"|\b(?:eyes|eyeing|targets|targeting) " + SIZE.pattern + r"[^;,]{0,20}?\binvestments?\b|" + SIZE.pattern + r" investment (?:target|goal|expected|likely)\b", re.I)
# "Rs 500 crore more for the Rs 24,000 crore solar PLI": the second amount is the older, bigger scheme it belongs to.
BIGGER_SCHEME = re.compile(rf"(?P<approved>{SIZE.pattern}(?:(?!\band\b)[^;:,]){{0,60}}?)\b(?:for|in|under|within|(?:as )?part of|to replace|replacing|of) (?:the |its |an? )?{SIZE.pattern}(?=[^;:,]{{0,40}}\b(?:scheme|mission|programme|program|pli|plan|package|project)\b)", re.I)

# A company's order book, its market value or a day's rally on the stock market isn't the size of the policy.
_WEALTH = r"(?:order ?book|m-?cap|market[- ](?:cap(?:itali[sz]ation)?|value)|market(?= worth)|turnover|(?<!share of )\b(?:revenue|profit)|investors? (?:gain|lose|add)|\b(?:saves|saved|earns|earned)\b|nifty|sensex)"
OTHER_AMOUNT = re.compile(rf"\b{_WEALTH}s?\b(?!-)[^;,]{{0,40}}?{SIZE.pattern}|{SIZE.pattern}[-\s]+(?:in |of )?(?:order ?book|m-?cap|market[- ](?:cap|value)|frauds?|scams?)\b", re.I)


def headline_size(headline: str) -> float | None:
    """The amount that was approved. "Cabinet approves Rs 500 crore line; rail budget is Rs 2.65 lakh crore" is about Rs 500 crore.
    If no part of the headline has both an approval and an amount, the largest amount counts."""
    headline = BIGGER_SCHEME.sub(r"\g<approved>", OTHER_AMOUNT.sub(" ", headline))
    rest = HOPED_FOR.sub(" ", headline)
    headline = rest if size_crore(rest) else headline
    for part in re.split(r"[;|]|\.\s|:\s|\s[-–—]\s|,?\s(?:while|whereas|after|days after)\s", headline):
        if stage_rank(stage(part)) >= stage_rank("APPROVED") and (size := size_crore(part)):
            return size
    return size_crore(headline)


def sector(headline: str) -> tuple[str, list[str]] | None:
    """Best sector for a headline. Word boundaries stop 'chip' matching inside other words; a plural still counts."""
    low, best = headline.lower(), None
    for name, spec in sectors().items():
        hits = [k for k in spec["keywords"] if re.search(r"\b" + re.escape(k) + r"s?\b", low)]
        if hits and (best is None or len(hits) > len(best[1])):
            best = (name, hits)
    return best


def event(headline: str, body: str = "", day: str = "") -> dict | None:
    """One structured event, or None if the headline isn't about a sector we follow.

    The sector comes from the headline only. Article pages are full of menu links ("Railways", "Defence"),
    and those once turned a small-loans scheme into railway news.
    """
    headline, body = tidy(headline), tidy(body)
    found = sector(headline)
    if not found:
        return None
    name, hits = found
    bad = bool(BAD_NEWS.search(headline))
    return {
        "day": day, "headline": headline, "sector": name, "matched": hits, "bad_news": bad,
        "stage": "RUMOUR" if bad else stage(f"{headline} {body}"),
        "size_crore": headline_size(headline) or size_crore(body),
        "companies": sorted(sectors()[name]["companies"], key=lambda c: (c["link"] != 2, c["link"])),
        "ai": None,
    }


def same_size(a: float | None, b: float | None) -> bool:
    """Within 25% of each other, or neither has an amount."""
    return max(a, b) <= 1.25 * min(a, b) if a and b else not a and not b


def merge(events: list[dict]) -> list[dict]:
    """Ten outlets covering one approval is one event. Keep the most advanced version and count the sources."""
    kept: list[dict] = []
    first: list[float | None] = []      # compare with the first amount, not the largest so far, or 6,400, 7,900, 9,800 and 12,200 crore all become one
    for e in events:
        size = e["size_crore"]
        k = next((k for k, start in zip(kept, first) if (k["sector"], k["day"]) == (e["sector"], e["day"]) and same_size(start, size)), None)
        if k is None:
            kept.append({**e, "sources": 1}); first.append(size)
            continue
        k["sources"] += 1
        if stage_rank(e["stage"]) > stage_rank(k["stage"]):
            k.update({f: e[f] for f in ("headline", "stage", "ai")})
        k["size_crore"] = max(k["size_crore"] or 0, size or 0) or None
    return kept


def worth_reading(e: dict | None, min_crore: float = 5000) -> bool:
    """Approved or later, big enough, and the amount is in the headline itself."""
    return bool(e and not e["bad_news"] and e["companies"] and stage_rank(e["stage"]) >= stage_rank("APPROVED")
                and (headline_size(e["headline"]) or 0) >= min_crore and (e["ai"] is None or e["ai"].get("keep")))
