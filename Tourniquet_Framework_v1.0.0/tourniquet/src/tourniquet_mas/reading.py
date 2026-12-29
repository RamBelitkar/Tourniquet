"""Everyday wording that the conversations of the paper did not contain.

The tested method in `_method.py` reads dates, times and amounts as they occur in the Schema-Guided Dialogue dataset. Real people also
write "2.5k", "05/01/2027", "in 3 days" or "next Friday". This layer runs before the method and rewrites such words for it.
One principle holds for everything that can be read in two ways: if the words allow what the agent wants to send, the agent is not overruled.
Conversations without such words pass through unchanged.
"""
from __future__ import annotations

import datetime
import re

from . import _method as m

UNIT = {"k": 10**3, "thousand": 10**3, "lakh": 10**5, "lakhs": 10**5, "lac": 10**5, "million": 10**6, "mn": 10**6, "crore": 10**7, "crores": 10**7}
MONEY_BEFORE = r"(?:₹|€|£|\brs\.?|\binr|\beur|\bgbp|\baed)\s?"
MONEY_AFTER = r"\s?(?:rupees?|euros?|pounds?|dirhams?|rs|inr|eur|gbp|aed)\b"
AMOUNT = r"\d[\d,]*(?:\.\d+)?"
NUMBER = {**{w: n for w, n in m.NUM.items() if n}, "a": 1, "an": 1}
COUNT = r"(\d{1,3}|" + "|".join(sorted(NUMBER, key=len, reverse=True)) + r")"
POINTS_BACK = r"\b(?:the\s+)?(?:first|second|third|last|other|former|latter|previous|earlier|cheaper|cheapest|closer|closest|better|best)\s+(?:one|option|choice)\b|\bthe\s+(?:former|latter|other)\b"
CHANGE = r"\b(?:instead|sorry|actually|rather|wait|change|changed|not to|not for)\b|^\W*no\b"
MONEY = {"money", "amount", "price", "balance", "cost", "fee", "budget", "rent", "payment", "sum"}
MEASURE = "minute min hour hr second km kilometer kilometre mile meter metre star percent year month".split()
STREET = r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Nagar|Marg|Boulevard|Blvd|Way|Square)"
LEAVING = r"\b(?:leaving|leave|returning|return|until|till|til|through|check(?:ing)?[\s-]*out|checkout|back|ending|ends?)\s+(?:on\s+|by\s+|at\s+)?(?:the\s+)?$"
ENDS = r"\b(?:end|ending|return|checkout|check out|until|till|back|drop|dropoff|leave|leaving)\b"


def amounts(text: str) -> str:
    """ "₹2.5k" -> "$2500": the method knows one currency sign, and here it only marks the number as money."""
    def full(x):
        n = float(x[1].replace(",", "")) * UNIT[x[2].lower()]
        return str(int(n)) if n == int(n) else str(n)

    text = re.sub(rf"(?<![\w.])({AMOUNT})\s?({'|'.join(sorted(UNIT, key=len, reverse=True))})\b", full, text, flags=re.I)
    text = re.sub(rf"{MONEY_BEFORE}({AMOUNT})", r"$\1", text, flags=re.I)
    return re.sub(rf"(?<![\w$.])({AMOUNT}){MONEY_AFTER}", r"$\1", text, flags=re.I)


def _count(word):
    return int(word) if word.isdigit() else NUMBER[word.lower()]


def _dates(text, today, wanted):
    """Dates that the method does not read, and dates with two readings. `wanted`: the dates that the agent wants to send."""
    def numeric(x):
        a, b, y = int(x[1]), int(x[2]), int(x[3]) + (2000 if len(x[3]) == 2 else 0)
        ways = [d.isoformat() for d in dict.fromkeys((m.make_date(y, b, a), m.make_date(y, a, b))) if d]
        hit = [d for d in ways if d in wanted]
        return hit[0] if hit else ways[0] if len(ways) == 1 else x[0]

    def ahead(x):
        return "on " + (today + datetime.timedelta(_count(x[1]) * (7 if x[2].lower().startswith("week") else 1))).isoformat()

    def weekday(x):
        """ "next Friday" is the coming Friday for some people and the one after it for others."""
        day = m.DAYS.index(x[1].lower())
        near = today + datetime.timedelta((day - today.weekday()) % 7 or 7)
        ways = [near, near + datetime.timedelta(7)]
        hit = [d.isoformat() for d in ways if d.isoformat() in wanted]
        return hit[0] if hit else x[0]

    def weekend(x):
        sat = today + datetime.timedelta((5 - today.weekday()) % 7)
        hit = [d.isoformat() for d in (sat, sat + datetime.timedelta(1)) if d.isoformat() in wanted]
        return "on " + hit[0] if hit else x[0]

    text = re.sub(r"(?<![\d/.-])(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d|\d\d)(?![\d/-])", numeric, text)
    text = re.sub(rf"\bin\s+{COUNT}\s+(days?|weeks?)(?:'\s*time)?\b|\b{COUNT}\s+(days?|weeks?)\s+from\s+(?:now|today)\b", lambda x: ahead(x) if x[1] else ahead([None, x[3], x[4]]), text, flags=re.I)
    text = re.sub(rf"\bnext\s+({m.D_})\b(?!\s+week)", weekday, text, flags=re.I)
    return re.sub(r"\b(?:on\s+|over\s+)?(?:this|the)\s+(?:coming\s+)?weekend\b", weekend, text, flags=re.I)


def _times(text, wanted):
    """ "at 9" and "7:30" say nothing about morning or evening. The agent's reading counts if it is one of the two."""
    def half(h, mi):
        if not (1 <= h <= 12 and 0 <= mi < 60):
            return None
        return next((t for t in (f"{h % 12:02d}:{mi:02d}", f"{h % 12 + 12:02d}:{mi:02d}") if t in wanted), None)

    known = {a[0]: a for a in m.times_in(text)}

    def clock(x):
        if known.get(x.start(), ("", "", ""))[2].lower() != x[0].lower():  # am, pm, "in the evening" were said
            return x[0]
        return half(int(x[1]), int(x[2])) or x[0]

    text = re.sub(r"(?<![\d$.:-])\b(\d{1,2}):(\d{2})\b(?!:)", clock, text)
    return re.sub(r"\b(at|by|from|to|until|till|around)\s+(\d{1,2})(?=\s*(?:[,;!?]|\.(?!\d)|$|\s(?:in|on|please|instead|today|tomorrow|for|to|and|with|sharp)\b))(?!\s+in\s+the\s+(?:morning|afternoon|evening))", lambda x: f"{x[1]} {half(int(x[2]), 0) or x[2]}", text, flags=re.I)


def _one_date(text, ends, nights, before):
    """An action with only one date. "from the 2nd to the 5th" and "arriving 15 Jan, leaving 18 Jan" hold its value and the other end of
    the stay, which is no change of mind. `before`: a date that was said in an earlier message."""
    D = m.dates_in(text)
    for (p, a, w), (q, b, u) in reversed(list(zip(D, D[1:]))):
        between = re.sub(r"^(?:st|nd|rd|th)?,?\s*(?:20\d\d)?", "", text[p + _length(text[p:], w):q])
        joined = re.fullmatch(r"\s*(?:to|till|til|until|through|thru|-|\u2013|\u2014)\s*(?:the\s+)?", between, re.I)
        if a < b and (joined or re.search(LEAVING, text[:q], re.I)):
            days = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days
            stop = q + _length(text[q:], u)
            text = text[:p] + (text[q:stop] if ends else text[p:p + _length(text[p:], w)]) + (f" for {days} days" if str(days) in nights else "") + text[stop:]
    D = m.dates_in(text)
    if not ends and before and len(D) == 1 and D[0][1] > before and re.search(LEAVING, text[:D[0][0]], re.I):
        p, b, u = D[0]
        days = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(before)).days
        text = text[:p] + (f"{days} days" if str(days) in nights else "then") + text[p + _length(text[p:], u):]
    return text


def _month(text, spoken, wanted, today):
    """ "from 5 February to the 9th": a day without a month stays in the month that was said last."""
    for x in reversed(list(m.DATE_RE.finditer(text))):
        if x["d3"]:
            near = next((d for q, d, _ in m.dates_in(text) if q == x.start()), None)
            here = [d for q, d, _ in m.dates_in(text[:x.start()]) if any(y.start() == q and (y["m1"] or y["m2"]) for y in m.DATE_RE.finditer(text[:x.start()]))]
            last = here[-1] if here else spoken
            if near and last:
                y, mo = map(int, last.split("-")[:2])
                same = m.make_date(y, mo, m.day_no(x["d3"]))
                if same and same >= today and same.isoformat() != near and near not in wanted:
                    text = text[:x.start()] + _say(same.isoformat()) + text[x.end():]
    return text


def _say(day):
    """A date in words, so that its numbers are not mistaken for amounts. The year only if the words alone would mean another one."""
    d = datetime.date.fromisoformat(day)
    short = f"{d.day}{'th' if 10 < d.day < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')} {d:%B}"
    return short if [x[1] for x in m.dates_in(short)] == [day] else day


def _plain_dates(text):
    """Write every date without bare numbers: "18 Jan 2027" -> "18th January"."""
    for x in reversed(list(m.DATE_RE.finditer(text))):
        if x["m1"] or x["m2"] or x["iso"]:
            day = next((d for q, d, _ in m.dates_in(text) if q == x.start()), None)
            if day:
                year = re.match(r"(?:st|nd|rd|th)?,?\s+(?:of\s+)?20\d\d\b(?!:)", text[x.end():]) if not x["iso"] else None
                text = text[:x.start()] + _say(day) + text[x.end() + (year.end() if year else 0):]
    return text


def _numbers(text, money, own):
    """Hide numbers that cannot be the amount: "30 minutes", "14 Lake Road", and prices if the action has no field for money."""
    if not money:
        text = re.sub(r"\$\s?\d[\d,]*(?:\.\d+)?", "some money", text)
    units = "|".join(u for u in MEASURE if u not in own and u + "s" not in own)
    if units:
        text = re.sub(rf"\b\d[\d,.]*(?:[\s-]*(?:{units})s?\b|\s?%)", "some", text, flags=re.I)
    # A dash after a house number hides it from the search for amounts, and the comparison of names does not see the dash
    return re.sub(rf"\b(\d{{1,5}})(?=,?\s+(?:[A-Z0-9][\w'.]*,?\s+)*{STREET}\b)", r"\1-", text)


def plain(value):
    """Take the dash of a house number out again."""
    return re.sub(rf"\b(\d{{1,5}})-(?=,?\s+(?:[A-Z0-9][\w'.-]*,?\s+)*{STREET}\b)", r"\1", value) if isinstance(value, str) else value


def _length(text, words):
    x = re.match(r"\s+".join(map(re.escape, words.split())), text)
    return x.end() if x else len(words)


def prepare(dialog, tool, proposals, today):
    """The conversation as the method should read it. proposals: the argument sets that the agents want to send."""
    slots = tool["slots"]
    want = {kind: {m.canon(s, p[k]) for p in proposals for k, s in slots.items() if m.kind_of(s) == kind and k in p and not m.empty(p[k])} - {None} for kind in ("date", "time", "number")}
    dates = [k for k, s in slots.items() if m.kind_of(s) == "date"]
    words = lambda k: " ".join(m.norm(k.replace("_", " ") + " " + slots[k]["description"]).split())
    long = [k for k, s in slots.items() if m.kind_of(s) == "number" and re.search(r"\b(?:nights?|days?|stay|duration)\b", words(k))]
    nights = want["number"] if long else set()
    number = [k for k, s in slots.items() if m.kind_of(s) == "number"]
    money = any(MONEY & set(words(k).split()) for k in number)
    texts = {str(p[k]) for p in proposals for k, s in slots.items() if m.kind_of(s) == "text" and k in p and not m.empty(p[k])}
    out, spoken, before = [], None, None
    for who, t in dialog:
        for v in texts:  # "2 dosas" holds the dish "dosa"
            if not m.said(v, m.norm(t)) and re.search(r"[a-z]{3}$", v, re.I):
                t = re.sub(rf"\b{re.escape(v)}(?:e?s)\b", v, t, flags=re.I)
        if want["date"]:
            t = _dates(t, today, want["date"])
        if want["time"]:
            t = _times(t, want["time"])
        if dates:
            t = _month(t, spoken, want["date"], today)
            said = [d for q, d, _ in m.dates_in(t) if any(y.start() == q and (y["m1"] or y["m2"]) for y in m.DATE_RE.finditer(t))]
            spoken = said[-1] if said else spoken
        if len(dates) == 1:
            t = _one_date(t, bool(re.search(ENDS, dates[0].replace("_", " "))), nights, before)
            before = next((d for _, d, _ in reversed(m.dates_in(t))), before)
        if number:
            t = _numbers(_plain_dates(t), money, {w for k in number for w in words(k).split()})
        if "2" in nights:
            t = re.sub(r"\ba\s+couple\s+of\b", "2", t, flags=re.I)
        if nights:
            t = re.sub(rf"\b{COUNT}\s+weeks?\b", lambda x: f"{7 * _count(x[1])} days" if str(7 * _count(x[1])) in nights else x[0], t, flags=re.I)
        out.append([who, t])
    return out


def doubt(c, tool, k, old, new, others=None):
    """A reason not to replace a value that was said by another one, or None. Such an action goes to a person instead."""
    s = tool["slots"][k]
    kind = m.kind_of(s)
    if kind == "text" and not m.empty(new) and not m.column(c, tool, k) and any(x != k and not m.empty(v) and m.same_text(v, new) for x, v in (others or {}).items()):
        return f'"{new}" is already the value of another field.'
    if kind == "number" and not m.empty(new):
        owner = next((x for x, v in (others or {}).items() if x != k and not m.empty(v) and m.kind_of(tool["slots"][x]) == "text" and str(new) in re.findall(r"\d+", str(v))), None)
        if owner:
            return f'The number {new} belongs to {owner}.'
    if m.empty(old) or m.empty(new) or kind not in ("text", "number"):
        return None
    was = m.canon(s, old)
    M = m.mentions(c, tool, k, True)
    if was is None or not any(m.same_text(a[2], was) for a in M):
        return None
    last = next((a for a in reversed(M) if m.same_text(a[2], new)), None)
    if last is None:
        return None
    at, p, _, w = last
    if kind == "number" and not w.startswith("$"):
        noun = re.match(r"\s+([a-z]{3,})\b", c["dialog"][at][1][p + len(w):], re.I)
        own = m.norm(k.replace("_", " ") + " " + s["description"]) + " instead please only and for from now not then today tomorrow with but more less nights night days day people guests persons " + " ".join(m.count_words(s) + [w + "s" for w in m.count_words(s)]) + " "
        if noun and f" {noun[1].lower()} " not in own:
            return f'"{w} {noun[1]}" may be about something else than {k}.'
    if kind == "text":
        for i, (who, t) in enumerate(c["dialog"]):
            if who == "customer" and i >= at and re.search(POINTS_BACK, t, re.I) and not m.said(new, m.norm(t)):
                return f'The customer points at an option ("{re.search(POINTS_BACK, t, re.I)[0]}"), and it is not clear which one.'
    return None


def unheard(c, tool, args):
    """What the newest message of the customer changes and the action does not hold: [(field, message)]. The method checks a time only if
    the action has one time field, and a free name only if a search returned names. Here such an action goes to a person."""
    newest = next((t for who, t in reversed(c["dialog"]) if who == "customer"), "")
    out, held = [], {k: str(v) for k, v in args.items()}
    times = [k for k, s in tool["slots"].items() if m.kind_of(s) == "time"]
    said = m.times_in(newest)
    if len(times) > 1 and said and said[-1][1] not in {m.canon(tool["slots"][k], held.get(k)) for k in times}:
        out.append((times[0], f'The newest message says "{said[-1][2]}", and no field holds it.'))
    free = [k for k, s in tool["slots"].items() if m.kind_of(s) == "text" and k in tool["required"] and not m.column(c, tool, k)]
    if free and re.search(CHANGE, newest, re.I):
        words = set(m.norm(" ".join(held.values())).split())
        names = [p for p in m.phrases(newest) if len(p.split()) > 1 and not set(m.norm(p).split()) & words]
        if names:
            out.append((free[0], f'The newest message names "{names[-1]}", and no field holds it.'))
    return out
