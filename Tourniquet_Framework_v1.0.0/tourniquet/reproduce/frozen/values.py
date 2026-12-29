# ---------- Values: read dates, times, numbers and names the way a booking service stores them ----------
TODAY = datetime.date(2019, 3, 1)  # the day on which all SGD conversations take place
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
ORD = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split())}
M_, D_ = "|".join(MONTHS) + "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec", "|".join(DAYS)
O_ = r"(?:\d{1,2}(?:st|nd|rd|th)|" + "|".join(sorted(ORD, key=len, reverse=True)) + ")"
DATE_RE = re.compile(rf"""\b(?:(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})
 |(?P<m1>{M_})\.?\s+(?:the\s+)?(?P<d1>{O_}|\d{{1,2}})\b(?!:)
 |(?P<d2>{O_}|\d{{1,2}})\s+(?:of\s+)?(?P<m2>{M_})\b
 |(?P<after>(?:the\s+)?day\s+after\s+tomorrow)|(?P<tom>tomorrow)|(?P<tod>today|tonight)
 |(?P<nw1>next\s+week(?:\s+on)?)\s+(?P<w1>{D_})|(?P<w2>{D_})\s+(?P<nw2>next\s+week)
 |(?P<q>next|this|coming|upcoming)?\s*(?P<w3>{D_})\b
 |(?:the\s+)?(?P<d3>{O_})\b(?!\s+(?:street|st|ave|avenue|floor|one|class|time|thought)))""", re.X | re.I)


def day_no(t):
    t = t.lower()
    return ORD.get(t) or int(re.match(r"\d+", t)[0])


def month_no(t):
    return next(i for m, i in MONTHS.items() if m.startswith(t.lower()[:3]))


def make_date(y, m, d):
    try:
        return datetime.date(y, m, d)
    except ValueError:
        return None


def dates_in(text):
    """[(position, ISO date, words used)]"""
    out = []
    for x in DATE_RE.finditer(text):
        g = x.groupdict()
        d = None
        if g["iso"]:
            d = make_date(*map(int, g["iso"].split("-")))
        elif g["m1"] or g["m2"]:
            d = make_date(TODAY.year, month_no(g["m1"] or g["m2"]), day_no(g["d1"] or g["d2"]))
        elif g["after"]:
            d = TODAY + datetime.timedelta(2)
        elif g["tom"]:
            d = TODAY + datetime.timedelta(1)
        elif g["tod"]:
            d = TODAY
        elif g["w1"] or g["w2"]:
            monday = TODAY - datetime.timedelta(TODAY.weekday()) + datetime.timedelta(7)
            d = monday + datetime.timedelta(DAYS.index((g["w1"] or g["w2"]).lower()))
        elif g["w3"]:
            k = (DAYS.index(g["w3"].lower()) - TODAY.weekday()) % 7
            d = TODAY + datetime.timedelta(k or 7)
        elif g["d3"]:
            if len(text) > 30 and not g["d3"][0].isdigit() and not re.search(r"\b(on|from|until|till|by|for|to|of)\s+$", text[: x.start()], re.I):
                continue  # "the first bus" is not a date
            d = make_date(TODAY.year, TODAY.month, day_no(g["d3"]))
        if d:
            out.append((x.start(), d.isoformat(), " ".join(x[0].split())))
    return out


PART = r"(?:in\s+the\s+(?P<part{0}>morning|afternoon|evening)|(?:at|in\s+the)\s+(?P<night{0}>night))"
TIME_RE = re.compile(rf"""(?<![\d$.:-])\b(?:(?P<pre>morning|afternoon|evening|night)\s+(?:at\s+)?)?(?:
  (?P<frac>half\s+past|quarter\s+past|quarter\s+to)\s+(?P<h1>\d{{1,2}}|{'|'.join(NUM)})(?:\s*(?P<ap1>[ap]\.?m\b\.?)|\s+(?:o['"]?clock\s+)?{PART.format(1)})?
 |(?P<h2>\d{{1,2}}):(?P<m2>\d{{2}})(?::\d\d)?(?:\s*(?P<ap2>[ap]\.?m\b\.?)|\s+(?:o['"]?clock\s+)?{PART.format(2)})?
 |(?P<h3>\d{{1,2}}|{'|'.join(NUM)})\s*(?:(?P<ap3>[ap]\.?m\b\.?)|(?:o['"]?clock\s*)?{PART.format(3)}|(?P<oc>o['"]?clock))
 |(?P<noon>noon|midday)|(?P<mid>midnight))
 |(?<![\w$])(?P<pre2>morning|afternoon|evening|night)\s+(?:at\s+)?(?P<h4>\d{{1,2}})(?![\d:])""", re.X | re.I)


def times_in(text):
    """[(position, HH:MM, words used)]"""
    out = []
    for x in TIME_RE.finditer(text):
        g = x.groupdict()
        if g["noon"] or g["mid"]:
            h, m, half = (12 if g["noon"] else 0), 0, None
        else:
            raw = (g["h1"] or g["h2"] or g["h3"] or g["h4"]).lower()
            h, m = NUM[raw] if raw in NUM else int(raw), int(g["m2"] or 0)
            f = " ".join((g["frac"] or "").lower().split())
            if f:
                h, m = (h, 30) if f == "half past" else (h, 15) if f == "quarter past" else (h - 1, 45)
            ap = (g["ap1"] or g["ap2"] or g["ap3"] or "").lower().replace(".", "")
            part = (g["part1"] or g["part2"] or g["part3"] or g["pre"] or g["pre2"] or "").lower()
            night = part == "night" or bool(g["night1"] or g["night2"] or g["night3"])
            late = ap == "pm" or part in ("afternoon", "evening") or night and h >= 5
            early = ap == "am" or part == "morning"
            if late and h < 12:
                h += 12
            if (early or night) and h == 12:
                h = 0
        if 0 <= h < 24 and 0 <= m < 60:
            out.append((x.start(), f"{h:02d}:{m:02d}", " ".join(x[0].split())))
    return out


def norm(t):
    return " " + " ".join(re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b|['’]", "", str(t).lower()))) + " "


def said(v, text):
    """text is already normalised"""
    return len(norm(v)) > 2 and norm(v) in text


TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
NUM_WORD = "|".join(sorted([*NUM, *TENS, "hundred", "thousand", "and"], key=len, reverse=True))


def words_to_int(ws):
    total = part = 0
    for w in ws:
        if w in NUM or w in TENS:
            part += NUM.get(w, TENS.get(w, 0))
        elif w == "hundred":
            part = max(1, part) * 100
        elif w == "thousand":
            total, part = total + max(1, part) * 1000, 0
    return total + part


def number(t):
    """One amount: "$1,200", "two rooms", "eight hundred dollars"."""
    s = str(t).strip().lower()
    d = re.findall(r"\d[\d,]*(?:\.\d+)?", s)
    if len(d) == 1:
        x = float(d[0].replace(",", "").rstrip("."))
        return str(int(x)) if x == int(x) else f"{x:.2f}"
    if d:
        return None
    w = [x for x in re.findall(r"[a-z]+", s) if x in NUM or x in TENS or x in ("hundred", "thousand")]
    return str(words_to_int(w)) if w else None


CITY = {"sf": "san francisco", "sfo": "san francisco", "san fran": "san francisco", "frisco": "san francisco", "la": "los angeles", "lax": "los angeles", "nyc": "new york", "ny": "new york", "new york city": "new york", "philly": "philadelphia", "vegas": "las vegas", "dc": "washington", "washington dc": "washington", "washington d c": "washington", "chi town": "chicago", "atl": "atlanta", "sd": "san diego", "kl": "kuala lumpur", "pdx": "portland"}


def same_text(a, b):
    """The same name in another spelling: case, punctuation, a common short form of a city, a missing "the"."""
    def f(t):
        t = re.sub(r",\s*([A-Z]{2}|USA|England|France|Australia|Canada|India|Malaysia)\.?$", "", str(t).strip())  # "Seattle, WA"
        t = re.sub(r"\bM\.\s?D\.?|\b(MD|Dr|DDS)\b\.?", " ", t)  # titles
        return re.sub(r"^the ", "", CITY.get(norm(t).strip(), norm(t).strip()))
    return f(a) == f(b)


NOTHING = {"", "none", "null", "dontcare", "don't care", "dont care", "any", "no preference", "n/a", "not specified", "unknown", "unspecified"}


def kind_of(slot):
    """The type of a field, read from the service description only."""
    v = slot["possible_values"]
    if slot["is_categorical"]:
        return "yes_no" if set(v) == {"True", "False"} else "list"
    if re.search(r"(^|_)date($|_)", slot["name"]):
        return "date"
    if re.search(r"(^|_)time($|_)", slot["name"]):
        return "time"
    words = (slot["description"] + " " + slot["name"].replace("_", " ")).lower()
    if re.search(r"(^|\b(the|total|a|for) )(number|amount|quantity)\b(?! (to|for) (call|contact))|\bhow many\b|\bnumber of\b.*\b\w+s\b|\b(length|duration)\b.*\bin (days|nights|weeks|hours|minutes)\b", words) and not re.search(r"(^|_)(phone|name|id|code)$|phone", slot["name"]):
        return "number"
    return "text"


def canon(slot, value):
    """The stored form of a value, or None if it cannot be read. Used by checks, ledger and scoring, never shown to a role."""
    if value is None or isinstance(value, (dict, list)) or str(value).strip().lower() in NOTHING:
        return None
    k, s = kind_of(slot), str(value).strip()
    if k == "yes_no":
        t = norm(s).strip()
        return "True" if t in ("true", "yes", "y") else "False" if t in ("false", "no", "n") else None
    if k == "list":
        hit = [v for v in slot["possible_values"] if norm(v) == norm(s)]
        n = number(s)
        hit = hit or [v for v in slot["possible_values"] if n is not None and v == n]
        hit = hit or [v for v in slot["possible_values"] if norm(v) in norm(s)]
        return hit[0] if len(hit) == 1 else None
    if k == "date":
        d = {x[1] for x in dates_in(s)}
        return d.pop() if len(d) == 1 else None
    if k == "time":
        d = {x[1] for x in times_in(s)}
        if not d and re.fullmatch(r"\d{1,2}", s):
            d = {f"{int(s):02d}:00"} if int(s) < 24 else set()
        return d.pop() if len(d) == 1 else None
    if k == "number":
        return number(s)
    return s


def mostly_said(v, texts):
    """A name counts as said when at least 60% of its words stand in one message ("Dr. Moss" is not enough for "Moss Mary Kay MD")."""
    ws = [w for w in norm(v).split() if w not in ("dr", "md", "m", "d", "the", "by", "of", "and")]
    return bool(ws) and max((sum(f" {w} " in t for w in ws) for t in texts), default=0) >= 0.6 * len(ws)
