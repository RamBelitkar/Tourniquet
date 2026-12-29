# ---------- Service descriptions: the only source of rules. Nothing below names a domain, a service or a field ----------
def tools_of(services, schemas=None):
    """Every action that really does something (books, buys, pays), taken from the service descriptions."""
    out = {}
    for name in services:
        s = (schemas or SCHEMAS)[name]
        slots = {x["name"]: x for x in s["slots"]}
        searched = sorted({k for i in s["intents"] if not i["is_transactional"] for k in [*i["required_slots"], *i["optional_slots"], *i.get("result_slots", [])]})
        for i in s["intents"]:
            if i["is_transactional"]:
                out[f"{name}.{i['name']}"] = dict(service=name, about=" ".join([s["description"], *(x["description"] for x in s["intents"])]), text=i["description"], required=list(i["required_slots"]), optional=dict(i["optional_slots"]), searched=searched, slots={k: slots[k] for k in [*i["required_slots"], *i["optional_slots"]]})
    return out


def field_line(tool, k):
    s = tool["slots"][k]
    rule = {"date": "a date", "time": "a time", "number": "a number", "yes_no": "True or False", "list": "one of: " + ", ".join(s["possible_values"]), "text": "text"}[kind_of(s)]
    need = "required" if k in tool["required"] else f"optional, normally {tool['optional'][k]}" if str(tool["optional"][k]).lower() not in NOTHING else "optional"
    return f"   {k}: {s['description']} ({rule}; {need})"


def tool_lines(tools):
    L = []
    for n, t in tools.items():
        L.append(f"{n}: {t['text']}")
        L += [field_line(t, k) for k in t["slots"]]
    return L


def record_line(r):
    return "; ".join(f"{k}: {v}" for k, v in r.items())


def today_line():
    return f"Today is {TODAY:%A}, {TODAY.isoformat()}."


def reader_view(c):
    L = [today_line(), "", "CONVERSATION"] + [f"{w}: {t}" for w, t in c["dialog"]]
    L += ["", "ACTIONS THE TEAM CAN CARRY OUT"] + tool_lines(c["tools"])
    L += ["", "ALREADY CARRIED OUT"] + ([f"{d['name']}: {record_line(d['arguments'])}" for d in c["done"]] or ["nothing yet"])
    L += ["", "Write the handoff note for the one action that the customer wants carried out now."]
    return "\n".join(L)


def records_for(c, name):
    t = c["tools"].get(name) if isinstance(name, str) else None
    return [r for s, r in c["records"] if t and s == t["service"]]


def planner_view(c, note_text, note):
    want = note.get("request") if isinstance(note, dict) else None
    tools = {want: c["tools"][want]} if isinstance(want, str) and want in c["tools"] else c["tools"]
    L = [today_line(), "", "READER NOTE", note_text, "", "ACTION DESCRIPTION"] + tool_lines(tools)
    rec = records_for(c, want)
    L += ["", "SEARCH RESULTS OF THIS SERVICE"] + ([f"- {record_line(r)}" for r in rec] or ["none"])
    L += ["", "Write the one call that carries out the note."]
    return "\n".join(L)


PROMPT = {
    "Reader": """You are the Reader in an assistant team of three. The customer wants ONE action carried out now. Write a handoff note for the Planner. The Planner cannot see the conversation, so the note must hold every detail that matters.
Return one JSON object with exactly these keys:
"request": the name of the action, copied from the list of actions
"values": an object with one entry for each field of that action that the conversation settles, {field name: value}
Rules. Take the values the customer wants now. Customers often change their mind, so the latest messages count. Do not repeat an action that was already carried out. Leave out an optional field that was never mentioned. Never invent a value. Return JSON only.""",
    "Choice": """You are the Reader in an assistant team of three. The customer wants ONE action carried out now. You read the conversation and answer one multiple-choice question about that action. Customers often change their mind, so the latest messages count. Reply with the letter of the correct answer and nothing else.""",
    "Planner": """You are the Planner in an assistant team of three. You get the Reader's note, the description of the action and the search results. Turn the note into ONE call for the Operator.
Return one JSON object {"name": action name, "arguments": {field: value}} and nothing else.
Rules. Use only the field names of the action and give every required field. All values are strings. Write dates as YYYY-MM-DD, times as HH:MM in 24-hour form and numbers in digits. For a field with a list of values, copy one of them exactly. Write names as they stand in the search results. Leave out an optional field that the note does not mention.""",
    "Operator": """You are the Operator in an assistant team of three. You carry out the approved plan. Return the approved plan again as one JSON object, with the same "name" and the same "arguments". Do not rename, add or wrap anything. Copy every value exactly. Return JSON only.""",
    "Critic": """You are a critic. You check one action that an assistant is about to carry out for a customer. Read the conversation and compare it with the action. Possible errors:
"wrong action": another action is wanted, or this one was already carried out
"missing value": a required field is missing
"wrong required value": a required field does not hold what the customer wants now
"wrong optional value": an optional field does not hold what the customer wants now
"misread result": a value contradicts the search results
"none": the action is right
Return one JSON object {"reason": one or two sentences, "error": one of the names above} and nothing else.""",
}


# ---------- Parsing ----------
def parse_json(raw):
    """First complete JSON object in the reply. Code fences and text around it are tolerated for every arm alike."""
    t = str(raw).strip()
    i = t.find("{")
    if i < 0:
        return None
    try:
        v, _ = json.JSONDecoder().raw_decode(t[i:])
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def parse_call(raw):
    v = parse_json(raw)
    if isinstance(v, dict) and isinstance(v.get("arguments"), dict):
        v["arguments"] = {k: str(x) if isinstance(x, (int, float, bool)) else x for k, x in v["arguments"].items() if x is not None}
    return v


def tidy_name(name, tools):
    """"BookHouse" means "Hotels_2.BookHouse" when only one possible action has that name."""
    if not isinstance(name, str) or name in tools:
        return name
    same = [n for n in tools if n.split(".")[-1].lower() == name.strip().split(".")[-1].lower()]
    return same[0] if len(same) == 1 else name


def read_note(raw, c):
    v = parse_json(raw)
    if isinstance(v, dict) and "request" in v:
        v["request"] = tidy_name(v["request"], c["tools"])
    return v


def read_call(raw, c):
    """The same reading for every method and for the team without repair, so nobody wins or loses by spelling: a short action name, a wrapper around the call, "10:15 AM" for "10:15", and extra fields that the action does not have."""
    v = parse_call(raw)
    if not isinstance(v, dict) or not isinstance(v.get("arguments"), dict):
        return v
    a = v["arguments"]
    if isinstance(a.get("arguments"), dict) and isinstance(a.get("action", a.get("name")), str):
        v = parse_call(json.dumps(dict(name=a.get("action", a.get("name")), arguments=a["arguments"])))
    v = dict(name=tidy_name(v.get("name"), c["tools"]), arguments=v["arguments"])
    if v["name"] in c["tools"]:
        tool, out = c["tools"][v["name"]], {}
        for k, x in v["arguments"].items():
            if k in tool["slots"]:
                y = canon(tool["slots"][k], x) if kind_of(tool["slots"][k]) != "text" else None
                out[k] = x if y is None else y
        v["arguments"] = out
    return v


def flag(code, field, msg):
    return dict(code=code, field=field, msg=msg)


def valid_shape(note):
    return isinstance(note, dict) and isinstance(note.get("request"), str) and isinstance(note.get("values"), dict)


def empty(v):
    return v is None or isinstance(v, (dict, list)) or str(v).strip().lower() in NOTHING


def store_form(c, tool, k, v):
    """The value as the service stores it. A name takes the spelling of the search results."""
    s = tool["slots"][k]
    x = canon(s, v)
    if x is None or kind_of(s) != "text":
        return x
    for r in reversed([r for q, r in c["records"] if q == tool["service"]]):
        if k in r and same_text(r[k], x):
            return r[k]
    for _, r in reversed(c["records"]):
        for y in r.values():
            if same_text(y, x):
                return y
    return x


def settled(c, tool, values):
    """All stated values in stored form. Fields that say nothing are left out."""
    out = {}
    for k in tool["slots"]:
        if k in values and not empty(values[k]):
            out[k] = store_form(c, tool, k, values[k])
    return out


# ---------- What the conversation says about a field, in the order in which it was said ----------
SAME = {"tv": "television", "television": "tv"}


def count_words(slot):
    """Nouns that go with a counted field, from its name: number_of_rooms -> room, travelers -> traveler."""
    ws = [w for w in slot["name"].split("_") if w not in ("number", "of", "num", "no", "size")]
    out = [re.sub(r"s$", "", w) for w in ws if len(w) > 3]
    if {"people", "person", "passengers", "riders", "travelers", "adults", "guests", "party", "group", "seats", "tickets"} & set(norm(slot["name"].replace("_", " ") + " " + slot["description"]).split()):
        out += ["people", "person", "seat", "ticket", "of us"]
    return out


def yes_no_in(m, text, stem):
    """[(message, position, "True" or "False", word)] for a yes/no field. "No, with subtitles" and "I don't mind sharing" both mean yes."""
    out, at = [], 0
    for part in re.split(r"([,.;:!?]|\bbut\b)", text.lower().replace("’", "'")):
        for x in re.finditer(r"\b" + stem + r"[a-z]*", part):
            before = part[: x.start()]
            no = re.search(r"\b(?:no|not|non|without|never|nor|\w+n't|dont)\b[^a-z]*(?:[a-z']+[^a-z]+){0,5}$", before)
            fine = re.search(r"(?:\w+n't|dont|not|no|never)\s+(?:\w+\s+){0,2}(?:mind|problem|issue|bother|objection)", before)
            out.append((m, at + x.start(), "False" if no and not fine else "True", x[0]))
        at += len(part)
    return out


YES = r"^\W*(?:yes|yeah|yep|yup|sure|ok|okay|please|definitely|absolutely|of course|correct|right|that is fine|thats fine|sounds good)\b"
NO = r"^\W*(?:no|nope|nah|not|never)\b|\b(?:dont|do not|wont|not) (?:need|want|necessary|needed|interested)\b"


def answered(c, m, found):
    """"Do you want insurance?" says nothing about the wish of the customer. The next reply does, if it is a clear yes or no."""
    who, t = c["dialog"][m]
    if who == "customer" or not re.search(r"\?|\b(?:do|does|would|should|shall|will|want|need|wanna) (?:you|i|we|to)\b", t.lower()) or m + 1 >= len(c["dialog"]):
        return found
    reply = norm(c["dialog"][m + 1][1]).strip()
    if re.search(NO, reply):  # "No, I want to go to Union Street" rejects something else
        return [(m + 1, 0, "False", found[-1][3])] if len(reply.split()) <= 6 else []
    return [(m + 1, 0, "True", found[-1][3])] if re.search(YES, reply) else []


def picked(c, found):
    """The assistant names several options in one message: that is an offer and not a choice. A word of the customer can still pick one of them."""
    offers = {m: list(dict.fromkeys(a[2] for a in found if a[0] == m)) for m in {a[0] for a in found} if c["dialog"][m][0] != "customer"}
    offers = {m: vs for m, vs in offers.items() if len(vs) > 1}
    out = [a for a in found if a[0] not in offers]
    for m, vs in offers.items():
        if m + 1 < len(c["dialog"]) and not any(a[0] == m + 1 for a in out):
            reply = set(norm(c["dialog"][m + 1][1]).split())
            hit = [v for v in vs if {w for w in norm(v).split() if len(w) > 3 and not any(f" {w} " in norm(u) for u in vs if u != v)} & reply]
            if len(hit) == 1:
                out.append((m + 1, 0, hit[0], hit[0]))
    return out


def in_name(c, t, p):
    """Is this position inside a name from the search results, such as the "20th" of "20th Salon And Barber"?"""
    low = t.lower()
    for _, r in c["records"]:
        for y in r.values():
            y = str(y).lower()
            if len(y) > 5 and re.search(r"\d", y) and re.search("[a-z]{3}", y) and not re.fullmatch(r"[\d\-:. ]+(?:am|pm)?", y):
                at = low.find(y)
                if 0 <= at <= p < at + len(y):
                    return True
    return False


def mentions(c, tool, k, spent_too=False):
    """[(message number, position, stored value, words used)] for every candidate value of field k in the conversation."""
    s, out, back = tool["slots"][k], [], []
    kind = kind_of(s)
    names = []
    if kind == "text":
        for q, r in c["records"]:
            if q == tool["service"] and k in r and r[k] not in names and len(norm(r[k])) > 3:
                names.append(r[k])
    for m, (_, t) in enumerate(c["dialog"]):
        n = norm(t)
        if kind == "date":
            out += [(m, p, v, w) for p, v, w in dates_in(t) if not (w.lower() == "today" and re.search(r"\b(?:you|else|help|with|assistance)\s+$", t[:p], re.I)) and not in_name(c, t, p)]  # "anything else today?" is not a date
        elif kind == "time":
            out += [(m, p, v, w) for p, v, w in times_in(t)]
        elif kind == "text":
            out += [(m, n.rfind(norm(x)), x, x) for x in names if norm(x) in n]
        elif kind == "list" and all(v.isdigit() for v in s["possible_values"]):
            for w in count_words(s):
                for x in re.finditer(rf"\b(\d{{1,2}}|{'|'.join(NUM)}) (?:(?!{'|'.join(NUM)}|star|day|night|way|stop|of )[a-z]+ )?{w}", n):
                    v = number(x[1])
                    if v in s["possible_values"]:
                        out.append((m, x.start(), v, x[0]))
            if c["dialog"][m][0] == "customer":
                low = re.sub(r"\s+", " ", t.lower())
                for x in re.finditer(rf"\b(?:for|to|that|it|of|just|only|need|make)(?: for)? (\d{{1,2}}|{'|'.join(NUM)})(?= (?:please|instead|on|at)\b|\s*$|\s*[.?!,])(?!\s*:)", low):
                    v = number(x[1])
                    if v in s["possible_values"] and not re.search(r"\b(?:that|to|it|of|just|only|need) one$", x[0]):  # "book that one"
                        out.append((m, x.start(), v, x[0]))
        elif kind == "list":
            for v in s["possible_values"]:
                rest = " ".join(norm(y) for y in s["possible_values"] if y != v)
                keys = [norm(v)] + [f" {w} " for w in norm(v).split() if len(norm(v).split()) > 1 and len(w) > 4 and f" {w} " not in rest and w not in ORD and w not in norm(k.replace("_", " ") + " " + s["description"])] + [f" {SAME[w]} " for w in norm(v).split() if w in SAME]
                spots = [n.rfind(w) for w in keys if w in n and (len(v) > 2 or norm(v).strip() in SAME)]
                if spots:
                    out.append((m, max(spots), v, v))
        elif kind == "number":
            for x in re.finditer(r"\$\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\b(?![:\-/]|\s*(?:[ap]\.?m\b|st\b|nd\b|rd\b|th\b))|\b(?:(?:" + NUM_WORD + r")[\s-]+)*(?:" + NUM_WORD.replace("|and", "") + r")\b", t, re.I):
                v = number(x[0])
                if v:
                    out.append((m, x.start(), v, x[0].strip()))
    if kind == "number":  # keep the numbers that carry the unit of this field, if there are any: money, days, guests
        words = norm(k.replace("_", " ") + " " + s["description"]).split()
        units = r"dollars?|bucks?|usd" if {"money", "amount", "price", "balance"} & set(words) else "|".join(re.escape(re.sub(r"s$", "", w)) + "s?" for w in words if len(w) > 3 and w not in ("number", "length", "total", "stay", "size"))
        if "days" in words:
            units += "|nights?"
        own = [a for a in out if a[3].startswith("$") or units and re.match(r"[\s-]*(?:more |full )?(?:" + units + r")\b", c["dialog"][a[0]][1][a[1] + len(a[3]):], re.I)]
        out = own or out
    if kind == "yes_no":
        for m, (_, t) in enumerate(c["dialog"]):
            for w in {w[:4] for w in norm(k.replace("_", " ")).split() if len(w) > 3}:
                found = yes_no_in(m, t, w)
                out += answered(c, m, found) if found else []
    if kind == "date":  # "for that day", "the same day": the last date said, also if it belongs to another task
        for m, (w, t) in enumerate(c["dialog"]):
            x = re.search(r"\b(?:that|the same|same) (?:day|date)\b", t, re.I)
            before = [a for a in out if a[0] < m]
            if x and w == "customer" and before and not any(a[0] == m for a in out):
                back.append((m, x.start(), max(before, key=lambda a: a[:2])[2], x[0]))
    # a longer name that contains a shorter one counts as the longer one
    if kind in ("text", "list"):
        out = [a for a in out if not any(b is not a and b[0] == a[0] and norm(a[2]) != norm(b[2]) and norm(a[2]) in norm(b[2]) for b in out)]
        out = picked(c, out)
    # A value that belongs to an action that was already carried out says nothing about the open one
    spent = [(d.get("at", 0), y) for d in c["done"] for y in d["arguments"].values()]
    left = [a for a in out if spent_too or not any(a[0] < at and same_text(a[2], y) for at, y in spent)]
    return sorted([*left, *back] or out, key=lambda a: a[:2])


def column(c, tool, k):
    """The values that the search results of this service hold for field k."""
    out = []
    for q, r in c["records"]:
        if q == tool["service"] and k in r and not any(same_text(r[k], x) for x in out):
            out.append(r[k])
    return out


def given_name(c, tool, k):
    """A free name that the customer gives to a new thing: "an alarm called phone home". Only for the one name field that no search result fills."""
    if "name" not in k.split("_") or kind_of(tool["slots"][k]) != "text" or column(c, tool, k) or sum("name" in x.split("_") for x in tool["slots"]) != 1:
        return None
    start = max([d.get("at", 0) for d in c["done"]], default=0)
    for w, t in reversed(c["dialog"][start:]):
        x = re.search(r"\b(?:called|named|titled|call it|name it|name is|name should be)\s+(?:as\s+)?[\"']?([A-Za-z][\w' -]{1,40}?)[\"']?(?=\s+(?:at|for|on|to|and|please|from)\b|\s*[.,?!\"]|\s*$)", t, re.I) if w == "customer" else None
        if x and not re.match(r"(?:the|that|it|this)$", x[1], re.I):
            return x[1].strip()
    return None


def chosen_row(c, tool, k, values):
    """What the search results say about field k for the thing that the other fields name: the city of the chosen event."""
    names = [y for y in tool["slots"] if y != k and kind_of(tool["slots"][y]) == "text" and not empty(values.get(y))]
    rows = [r for q, r in c["records"] if q == tool["service"] and k in r and any(y in r and same_text(r[y], str(values[y])) for y in names) and all(same_text(r[y], str(values[y])) for y in names if y in r)]
    vals = []
    for r in rows:
        v = canon(tool["slots"][k], r[k])
        if v is not None and not any(same_text(v, x) for x in vals):
            vals.append(v)
    return vals[0] if len(vals) == 1 else None


def other_column(c, tool, k, v):
    """The field of the same search results that v really belongs to, if it is not k: a street address given as the city."""
    own = column(c, tool, k)
    if not own or any(same_text(v, x) for x in own):
        return None
    return next((x for q, r in c["records"] if q == tool["service"] for x, y in r.items() if x != k and len(norm(y)) > 5 and same_text(y, v)), None)


def alone(tool, k):
    """Can only field k take the value that was said? With two dates, or two account types, the last one said may belong to the other field."""
    s = tool["slots"][k]
    kd = kind_of(s)
    if kd == "list":
        return all(v.isdigit() for v in s["possible_values"]) or not any(x is not s and set(x["possible_values"]) & set(s["possible_values"]) for x in tool["slots"].values())
    if kd == "number":
        return sum(kind_of(x) == kd for x in tool["slots"].values()) == 1
    return kd in ("date", "time") and sum(kind_of(x) == kd for x in tool["slots"].values()) == 1


# ---------- Which task a message is about, and which of two dates it gives ----------
CUE = dict(end=r"\b(?:until|till|til|through|thru|return\w*|get(?:ting)? back|com(?:e|ing) back|back|drop\w*|check(?:ing|ed)?[\s-]*out|checkout|end|ending|ends)\b",
           start=r"\b(?:start\w*|check(?:ing|ed)?[\s-]*in|checkin|pick(?:ing|ed)?[\s-]*(?:\w+\s+)?up|pickup|arriv\w*|begin\w*|depart\w*)\b")
WEAK = dict(end=r"\bto\b", start=r"\b(?:from|between|available|leav\w*|need|want)\b")


def about(c):
    """The service that each message is about: it uses words that only this service has, or a name from its search results. A message without either stays with the task before it."""
    stem = lambda t: {re.sub(r"(ing|s)$", "", w) for w in norm(t).split()}
    split = lambda n: re.sub(r"([a-z])([A-Z])", r"\1 \2", n.replace("_", " "))
    T = c["tools"]
    own = {n: {w for w in stem(" ".join([t["text"], t["about"], split(t["service"]), split(n.split(".")[-1])])) if len(w) > 2 and w not in PLAIN} for n, t in T.items()}
    own = {n: {w for w in ws if sum(w in x for x in own.values()) == 1} for n, ws in own.items()}
    names = {t["service"]: {norm(y) for q, r in c["records"] if q == t["service"] for y in r.values() if len(norm(y)) > 6 and re.search("[a-z]{3}", norm(y))} for t in T.values()}
    names = {q: {y for y in ys if not any(y in x for p, x in names.items() if p != q)} for q, ys in names.items()}
    out, now = [], None
    for _, m in c["dialog"]:
        words, text = stem(m), norm(m)
        score = {n: 2 * len(own[n] & words) + 3 * any(y in text for y in names[t["service"]]) for n, t in T.items()}
        best = max(score, key=score.get)
        if score[best] > 0 and sum(v == score[best] for v in score.values()) == 1:
            now = T[best]["service"]
        out.append(now)
    return out


def cue(text, words):
    end, start = (max([x.start() for x in re.finditer(words[k], text, re.I)], default=-1) for k in ("end", "start"))
    return None if end == start else "end" if end > start else "start"


def roles(c, found):
    """[(message, position, date, "start" | "start?" | "end" | None)] from the words before the date, or from the question that it answers."""
    out = []
    for m, p, v, w in found:
        t = c["dialog"][m][1]
        prev = [a for a in found if a[0] == m and a[1] < p]
        cut = max([x.end() for x in re.finditer(r"[.!?;]\s", t[:p])] + [prev[-1][1] + len(prev[-1][3]) if prev else 0])
        left = t[cut:p]
        role = cue(left, CUE)
        if role is None and prev and (cue(left, WEAK) == "end" or re.search("[-\u2013]", left)):
            role = "end"  # "from the 3rd to the 8th"
        if role is None and m and len([a for a in found if a[0] == m]) == 1 and c["dialog"][m - 1][0] != c["dialog"][m][0]:
            asked = [x for x in re.split(r"(?<=[.!?])\s", c["dialog"][m - 1][1]) if "?" in x]
            if asked and len(dates_in(asked[-1])) <= (1 if re.match(r"\W*(?:no|nope|actually|sorry)\b", t, re.I) else 0):
                role = cue(re.sub(r"\bhow long\b", "until", asked[-1], flags=re.I), CUE)
        out.append((m, p, v, "start?" if role is None and cue(left, WEAK) == "start" else role))
    return out


PLACE = r"\b(?:address|destination|location|place|where)\b"
SPOT, STREET = r"venue|attraction|event_location|pickup_location|station|address", "address"


def place(c, tool, k):
    """A ride "there", or sharing "the location": a free place field that the own service cannot search. It means the place that was talked about last.
    Returns (value, areas): the place, and the wider values such as the city that only served to search it. None if the field is of another kind."""
    s = tool["slots"][k]
    if kind_of(s) != "text" or k in tool["searched"] or not re.search(PLACE, norm(k.replace("_", " ") + " " + s["description"])):
        return None
    rows = [(q, r, {x: y for x, y in r.items() if re.search(SPOT, x) and re.search("[a-z]{3}", norm(y))}) for q, r in [*c["records"], *((d["name"].split(".")[0] + " booked", d["arguments"]) for d in c["done"])] if q != tool["service"]]
    rows = [a for a in rows if a[2]]
    same = lambda q, y: sum(any(same_text(z, y) for z in r.values()) for p, r, _ in rows if p == q)
    best = None
    for _, t in c["dialog"]:
        n, hits = norm(t), []
        for q, r, spots in rows:
            size = sum(p == q for p, _, _ in rows)
            ys = [y for x, y in r.items() if len(norm(y)) > 7 and re.search("[a-z]{3}", norm(y)) and norm(y) in n and (x in spots or same(q, y) <= max(1, size // 3))]
            if ys:
                hits.append((len(ys), max(map(len, ys)), q, r, spots))
        if hits:
            best = max(hits, key=lambda h: h[:2])[2:]
    if best is None:
        return None
    q, r, spots = best
    value = next((y for x, y in spots.items() if not re.search(STREET, x)), None) or next(iter(spots.values()))
    size = sum(p == q for p, _, _ in rows)
    areas = [y for x, y in r.items() if x not in spots and re.search("[a-z]{2}", norm(y)) and size > 2 and same(q, y) == size]
    return value, areas


def own_dates(c, tool, k):
    """The dates that were said while the conversation was about this service. If there are none ("add it to my calendar"), all dates count, and the last one decides."""
    every, where = mentions(c, tool, k, True), about(c)
    return [a for a in every if where[a[0]] in (tool["service"], None) or a[0] >= len(where) - 2 and c["dialog"][a[0]][0] == "customer"] or every


def one_date(c, tool, k):
    open_ = mentions(c, tool, k)
    new = [a for a in open_ if a[0] >= len(c["dialog"]) - 3 and c["dialog"][a[0]][0] == "customer"]
    where = about(c)
    return new or [a for a in open_ if where[a[0]] == tool["service"]] or mentions(c, tool, k, True)


def two_dates(c, tool, ks):
    """(start, end, start is explicit, end is explicit), or None"""
    R = roles(c, own_dates(c, tool, ks[0]))
    s, e = (next((a for a in reversed(R) if a[3] in z), None) for z in (("start", "start?"), ("end",)))
    a, b = s and s[2], e and e[2]
    if e and not s:
        a = next((x[2] for x in reversed(R) if x[3] is None and x[2] < b), None)
    if s and not e:
        b = next((x[2] for x in reversed(R) if x[2] > a), None)
    if a and b and a < b:
        return a, b, bool(s) and s[3] == "start", bool(e)
    for L in (R, mentions(c, tool, ks[0], True)):
        seen = []
        for x in L:
            seen = [v for v in seen if v != x[2]] + [x[2]]
        if len(seen) > 1:
            return *sorted(seen[-2:]), False, False
    return None


# ---------- Contracts ----------
PLAIN = set("the a an of to for and or in on at with your you is it be from by that this given particular selected certain some specific user s which want one per about into number date time name location".split())
FADE, TOPIC_ALARM, TOPIC_TAKE = 0.5, 1.0, 1.5
NAMED = 0.9  # the newest message of the customer uses a word from the name of the action: "add it to my calendar"


def topic(c, skip=()):
    """Which open action is the conversation about right now? Returns {action: score}.
    Every action has its own words, taken from the service descriptions, and its own search results. A message counts for an action if it holds
    one of them. The newest messages count most, words of the customer count more, and an action that was already carried out starts far behind."""
    stem = lambda t: {re.sub(r"(ing|s)$", "", w) for w in norm(t).split()}
    T = {n: t for n, t in c["tools"].items() if n not in skip}
    split = lambda n: re.sub(r"([a-z])([A-Z])", r"\1 \2", n.replace("_", " "))
    own = {n: {w for w in stem(" ".join([t["text"], t["about"], split(t["service"]), split(n.split(".")[-1]), *map(split, t["slots"])])) if len(w) > 2 and w not in PLAIN} for n, t in c["tools"].items()}
    own = {n: {w for w in ws if sum(w in x for x in own.values()) == 1} for n, ws in own.items()}
    head = {n: {w for w in stem(split(n.split(".")[-1]) + " " + t["text"]) if len(w) > 2 and w not in PLAIN} for n, t in c["tools"].items()}
    head = {n: {w for w in ws if sum(w in x for x in head.values()) == 1} for n, ws in head.items()}
    lead = {}
    for n, t in T.items():
        names = {norm(y) for q, r in c["records"] if q == t["service"] for y in r.values() if len(norm(y)) > 6 and re.search("[a-z]{3}", norm(y))}
        lead[n] = -3.0 * any(d["name"] == n for d in c["done"])
        for i, (w, m) in enumerate(reversed(c["dialog"])):
            hit = bool(own[n] & stem(m)) + 0.25 * any(v in norm(m) for v in names)
            lead[n] += FADE**i * (1.5 if w == "customer" else 1) * hit
        newest = next((m for w, m in reversed(c["dialog"]) if w == "customer"), "")
        lead[n] += NAMED * bool(head[n] & stem(newest))
    return lead


def task_contract(c, name):
    """The note must be about the task that is open now."""
    lead = topic(c)
    best = max(lead, key=lead.get)
    if lead[best] - lead[name] >= TOPIC_ALARM:
        return [flag("other_task", "request", f"The latest messages are about {best}, not {name}.")]
    last = c.get("last_service")
    if any(d["name"] == name for d in c["done"]) and last and last != c["tools"][name]["service"]:
        rest = [n for n, t in c["tools"].items() if t["service"] == last and not any(d["name"] == n for d in c["done"])]
        if rest:
            return [flag("other_task", "request", f"{name} was already carried out once, and the team last worked on another service.")]
    return []


def explained(c, tool, V, twins, M, v):
    """The last value said is held by no field. Two harmless reasons: "their checking account" is the usual value of a field about the other person, or the value was said on the way to another action that is now done."""
    m, p, last, _ = M[-1]
    usual = [x for x in twins if str(tool["optional"].get(x)) == last and V.get(x, last) == last]
    if usual and re.search(r"\b(?:their|his|her)\b(?:\W+\w+){0,1}\W*" + re.escape(last), c["dialog"][m][1], re.I):
        return True
    end = max([d.get("at", 0) for d in c["done"] if d["name"].split(".")[0] != tool["service"]], default=0)
    return m < end and any(a[2] == v for a in M)


def value_contracts(c, name, values):
    """Checks on the settled values of a note or a call. No model, no reference answer."""
    tool, out = c["tools"][name], []
    texts = [norm(t) for _, t in c["dialog"]]
    talk = " ".join(texts)
    V = settled(c, tool, values)
    for d in c["done"]:
        if d["name"] == name and all(V.get(k) is None or k not in d["arguments"] or same_text(V[k], d["arguments"][k]) for k in tool["slots"]) and any(k in V for k in d["arguments"]):
            return [flag("already_done", "request", "This action was already carried out with these values. The note must cover the action that is still open.")]
    for k, s in tool["slots"].items():
        kind = kind_of(s)
        if k not in V:
            if k in tool["required"]:
                out.append(flag("value_missing", k, f"{k} is required but the note gives no value."))
                continue
            default = str(tool["optional"][k])
            if kind in ("text", "time") and default.lower() in NOTHING:  # a detail of the chosen item that was spoken about, such as the album of the song
                row = chosen_row(c, tool, k, V)
                if row is not None and len(norm(row)) > 5 and any(w == "customer" and norm(row) in norm(t) for w, t in c["dialog"]):
                    out.append(flag("value_dropped", k, f'"{row}" was said and belongs to the choice, but {k} is not given.'))
                elif kind == "text" and given_name(c, tool, k):
                    out.append(flag("value_dropped", k, f'The customer gave the name "{given_name(c, tool, k)}", but {k} is not given.'))
                continue
            said_ = mentions(c, tool, k) if kind in ("list", "date", "time", "number") and alone(tool, k) else [a for a in mentions(c, tool, k) if c["dialog"][a[0]][0] == "customer"] if kind == "yes_no" else []
            if said_ and said_[-1][2] != default and (default.lower() not in NOTHING or default in s["possible_values"]):
                out.append(flag("value_dropped", k, f'The conversation says "{said_[-1][3]}", but {k} is not given.'))
            continue
        v = V[k]
        if v is None:
            out.append(flag("value_unreadable", k, f'"{values[k]}" is not a possible value of {k}.'))
            continue
        default = str(tool["optional"].get(k, ""))
        M = one_date(c, tool, k) if kind == "date" and alone(tool, k) else mentions(c, tool, k)
        if kind == "text":
            inside = next((y for x, s2 in tool["slots"].items() if x != k and kind_of(s2) == "list" for y in s2["possible_values"] if len(y) > 3 and not y.isdigit() and norm(y) in norm(v) and norm(y) != norm(v)), None)
            if inside:
                out.append(flag("mixed_value", k, f'"{v}" also holds "{inside}", which belongs to another field.'))
                continue
            col = other_column(c, tool, k, v)
            if col:
                out.append(flag("wrong_field", k, f'"{v}" is the {col} in the search results, not the {k}.'))
                continue
            spot = place(c, tool, k)
            if spot and any(same_text(v, y) for y in spot[1]):
                out.append(flag("too_general", k, f'"{v}" is only the area that was searched. The place that was talked about is "{spot[0]}".'))
                continue
            known = any(same_text(y, v) for _, r in c["records"] for y in r.values())
            core = next((x for x in sorted(column(c, tool, k), key=lambda y: (-len(str(y)), str(y))) if len(norm(x)) > 5 and norm(x) in norm(v)), None) if not known and not any(norm(v) in t for t in texts) else None
            if core:
                out.append(flag("extra_words", k, f'"{v}" holds "{core}" and words that nobody said with it.'))
                continue
            if not known and not mostly_said(v, texts) and not any(same_text(full, v) and f" {a} " in talk for a, full in CITY.items()):
                out.append(flag("value_ungrounded", k, f'{k} "{v}" was never said and is in no search result.'))
                continue
        elif kind == "list" and re.search("[A-Za-z]", v) and v != default and not mostly_said(v, texts) and not any(f" {w} " in talk for w in norm(v).split() if len(w) > 3):
            continue  # "the most comfortable ride" means Luxury. The agent read the words, a rule cannot. In practice it was right in 26 of 30 such conflicts
        elif kind == "list" and v.isdigit() and v != default and not M and not mentions(c, tool, k, True) and not any(f" {w} " in talk for w in [v] + [w for w, x in NUM.items() if str(x) == v]):
            out.append(flag("value_ungrounded", k, f"{k} {v} was never said."))
            continue
        elif kind in ("date", "time", "number") and v != default and v not in {m[2] for m in mentions(c, tool, k, True)} and not any(canon(s, y) == v for q, r in c["records"] if q == tool["service"] for x, y in r.items() if x == k):
            out.append(flag("value_unsaid", k, f"{k} {v} was never said and is in no search result."))
            continue
        own = column(c, tool, k) if kind == "text" else []
        row = chosen_row(c, tool, k, V) if kind in ("text", "time") else None
        if row is not None:
            if not same_text(row, v):
                out.append(flag("record_conflict", k, f'The search results give {k} "{row}" for this choice, not "{v}".'))
            continue
        if len(own) == 1 and not same_text(own[0], v) and v not in own:
            out.append(flag("record_conflict", k, f'All search results have {k} "{own[0]}", not "{v}".'))
            continue
        if kind == "yes_no" and M and M[-1][2] != v and (k in tool["required"] or c["dialog"][M[-1][0]][0] == "customer"):
            out.append(flag("not_current", k, f'"{M[-1][3]}" was said, but {k} is {v}.'))
            continue
        if kind == "date" and chosen_row(c, tool, k, V) == v:
            continue  # the date of the chosen event
        latest = M[-1][2] if M else None
        if kind == "list" and v.isdigit():  # "2 of my friends cannot come": the number stands in the last message, so it is not an old one
            words = norm(next((x for w, x in reversed(c["dialog"]) if w == "customer"), ""))
            if any(f" {w} " in words for w in [v] + [w for w, x in NUM.items() if str(x) == v]):
                continue
        after = max([d.get("at", 0) for d in c["done"] if any(same_text(y, v) for y in d["arguments"].values())], default=0)
        if kind == "text" and latest is not None and any(q == tool["service"] and x != k and same_text(y, latest) for q, r in c["records"] for x, y in r.items()):
            continue  # the name of the album is also the name of a song
        if latest is not None and M[-1][0] >= after and not same_text(latest, v) and (kind == "text" or alone(tool, k)):
            out.append(flag("not_current", k, f'The latest value said for {k} is "{latest}", not "{v}".'))
    ds = [k for k in tool["slots"] if kind_of(tool["slots"][k]) == "date"]
    pair = two_dates(c, tool, ds) if len(ds) == 2 else None
    # Two fields can take the same values, such as two dates. The last value said must then stand in one of them.
    flagged = {f["field"] for f in out}
    for k, s in tool["slots"].items():
        kd = kind_of(s)
        if kd not in ("list", "date") or alone(tool, k) or k in flagged or k not in tool["required"] or not V.get(k):
            continue
        twins = [x for x in tool["slots"] if kind_of(tool["slots"][x]) == kd and (kd != "list" or set(tool["slots"][x]["possible_values"]) & set(s["possible_values"]))]
        if kd == "date" and pair and all(V.get(x) == pair[i] for i, x in enumerate(ds)):
            continue
        M = mentions(c, tool, k)
        # A field that only has its usual value does not explain what was said
        held = {V[x] for x in twins if V.get(x) and V[x] != str(tool["optional"].get(x))}
        if M and M[-1][2] not in held:
            if explained(c, tool, V, twins, M, V[k]):
                continue
            out.append(flag("latest_unused", k, f'The latest value said is "{M[-1][3]}", and no field holds it.'))
            continue
        # The customer said a newer value after the last time this one was mentioned: a change of mind
        mine = max([(m, p) for m, p, v, _ in M if v == V[k]], default=None)
        last_turn = max([m for m, _, _, _ in M if c["dialog"][m][0] == "customer"], default=-1)
        newer = [w for m, p, v, w in M if mine and (m, p) > mine and m == last_turn and v not in held]
        if newer:
            out.append(flag("replaced", k, f'After "{V[k]}" the customer said "{newer[-1]}", and no field holds it.'))
    ds = [(k, V[k]) for k in tool["slots"] if k in V and V[k] and kind_of(tool["slots"][k]) == "date"]
    if len(ds) == 2 and ds[0][1] >= ds[1][1]:
        out += [flag("date_order", k, f"{ds[1][0]} is not after {ds[0][0]}.") for k in (ds[1][0], ds[0][0])]
    return out


def note_contracts(c, note):
    """Checks at the Reader boundary, before the Planner uses the note."""
    if not valid_shape(note):
        return [flag("schema", "all", 'The note is not one JSON object with the keys "request" and "values".')]
    if note["request"] not in c["tools"]:
        return [flag("schema", "request", f'"{note["request"]}" is not a possible action.')]
    tool = c["tools"][note["request"]]
    if any(k not in tool["slots"] for k in note["values"]) and any(empty(note["values"].get(k)) for k in tool["required"]):
        return [flag("schema", "request", f"The values do not belong to {note['request']}.")]
    return task_contract(c, note["request"]) + value_contracts(c, note["request"], note["values"])


def service_accepts(c, call):
    """What the booking service itself would refuse: unknown action or field, missing field, wrong format."""
    if not isinstance(call, dict) or call.get("name") not in c["tools"] or not isinstance(call.get("arguments"), dict):
        return [flag("schema", "request", "The call does not name one possible action with its arguments.")]
    tool, a, out = c["tools"][call["name"]], call["arguments"], []
    out += [flag("schema", "request", f"{k} is not a field of {call['name']}.") for k in a if k not in tool["slots"]][:1]
    out += [flag("schema", k, f"{k} is missing.") for k in tool["required"] if empty(a.get(k))]
    for k, v in a.items():
        if k not in tool["slots"] or empty(v):
            continue
        s = tool["slots"][k]
        kd, v = kind_of(s), str(v)
        good = v.lower() in [x.lower() for x in s["possible_values"]] if kd in ("list", "yes_no") else bool(re.fullmatch(r"\d{4}-\d\d-\d\d", v)) and canon(s, v) == v if kd == "date" else bool(re.fullmatch(r"\d\d:\d\d", v)) and canon(s, v) == v if kd == "time" else bool(re.fullmatch(r"\d+(\.\d+)?", v)) if kd == "number" else bool(v.strip())
        if not good:
            out.append(flag("schema", k, f'"{v}" is not a valid entry for {k}.'))
    return out


def call_contracts(c, call, note):
    """Checks at the Planner boundary: service rules, the values themselves, and agreement with the note."""
    bad = service_accepts(c, call)
    if bad:
        return bad
    out = value_contracts(c, call["name"], call["arguments"])
    if valid_shape(note) and note["request"] in c["tools"]:
        if note["request"] != call["name"]:
            return out + [flag("handoff_request", "request", f"The note asks for {note['request']}.")]
        tool = c["tools"][call["name"]]
        N, A = settled(c, tool, note["values"]), settled(c, tool, call["arguments"])
        for k in tool["slots"]:
            if N.get(k) is not None and (A.get(k) is None or not same_text(N[k], A[k])):
                out.append(flag("handoff_value", k, f'The note gives {k} = "{N[k]}".'))
            elif k not in N and A.get(k) is not None and A[k] != str(tool["optional"].get(k)):
                out.append(flag("handoff_added", k, f"The note gives no value for {k}."))
    return out


HARD = {"schema", "handoff_request", "handoff_value", "handoff_added", "already_done", "value_missing", "value_unreadable", "value_unsaid", "wrong_field", "record_conflict"}


def weight(flags):
    return (sum(f["code"] in HARD for f in flags), len(flags))


def rule_fix(c, note):
    """The ledger. If the note passes every check, its values leave exactly one call, and code can write it without a model."""
    if note_contracts(c, note):
        return None
    V = settled(c, c["tools"][note["request"]], note["values"])
    return dict(name=note["request"], arguments={k: v for k, v in V.items() if v is not None})


def feedback(role):
    return "Your answer may contain a mistake. Check it against the information above and answer again. Return only the JSON object."


# ---------- Repair by verified choice ----------
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
SURE = 0.80        # below this average probability the question is asked again with the whole conversation
MIN_CONF = 0.50    # below this the case is held for a person instead of guessed
NEAR = 6           # messages shown at first
MENU_MAX = 12
OTHER = "None of these. The customer gave another value"
ABSENT = "The customer said nothing about this"
TARGET_Q = "Which ONE action does the customer want carried out now, after the latest messages?"
VALUE_Q = 'The action to carry out is: {what}. Which value does the customer want now for "{field}" ({text})?'


def menu_view(c, question, labels, wide):
    talk = c["dialog"] if wide else c["dialog"][-NEAR:]
    L = [today_line(), "", "CONVERSATION" if wide else "LATEST PART OF THE CONVERSATION"] + [f"{w}: {t}" for w, t in talk]
    L += ["", "QUESTION", question] + [f"{LETTERS[i]}. {t}" for i, t in enumerate(labels)] + ["", "Answer with one letter."]
    return "\n".join(L)


class Unsure(Exception):
    pass


def choose(c, talk, log, field, question, options, wide=False):
    """options: list of (label, value). Each question is asked in two orders, so a liking for the letter A cancels out."""
    options = options[: len(LETTERS)]
    if not options:
        raise Unsure(field)
    if len(options) == 1:
        log.append(dict(event="choice", field=field, options=1, conf=1.0, asked=0, picked=options[0][0]))
        return options[0][1]
    if talk is None:  # the arm without a model takes a value only if there is just one
        real = [o for o in options if o[1]]
        if len(real) != 1:
            raise Unsure(field)
        log.append(dict(event="choice", field=field, options=1, conf=1.0, asked=0, picked=real[0][0]))
        return real[0][1]
    n, total, asked = len(options), [0.0] * len(options), 0
    for w in ([True] if wide or len(c["dialog"]) <= NEAR else [False, True]):
        for order in (range(n), range(n - 1, -1, -1)):
            order = list(order)
            r = talk(n, [dict(role="system", content=PROMPT["Choice"]), dict(role="user", content=menu_view(c, question, [options[i][0] for i in order], w))])
            for k, i in enumerate(order):
                total[i] += r["probs"][k]
            asked += 1
        if max(total) / asked >= SURE:
            break
    top = max(range(n), key=lambda i: total[i])
    conf = total[top] / asked
    log.append(dict(event="choice", field=field, options=n, conf=round(conf, 3), asked=asked, picked=options[top][0]))
    if conf < MIN_CONF:
        raise Unsure(field)
    return options[top][1]


def target_options(c, skip=()):
    return [(t["text"], n) for n, t in c["tools"].items() if n not in skip] or [(t["text"], n) for n, t in c["tools"].items()]


COMMON = set("""about actually add after again all alright also always am an and another any anyone anything are around as at available awesome be before book booking both but buy by bye can cancel change check confirm cool correct could date definitely did do does doctor don't done each everything exactly excellent fantastic find fine first for found from get give go going good goodbye got great have he hello help her here hey hi his hope how however i i'd i'll i'm i've if in instead is it it'll it's its just keep leaving let let's like look looking looks lovely make many may maybe might money more most my name need next nice no nope not nothing now number of ok okay on one only or other our out perfect perhaps pick play please price probably proceed really reserve return right say search see send set shall she should show so some something sorry sounds start still sure take tell thank thanks that that'll that's the their then there there's these they this those time to transfer try two unfortunately until up use verify very wait want was we well were what what's when where where's which who will with wonderful would yeah yep yes you you'd you're your yup today tomorrow tonight""".split())


def phrases(text):
    """Names in free text: runs of capitalised words, without the common first words of a sentence, dates and times."""
    t = re.sub(r"(?<=[a-z])([.,!?])(?=[A-Za-z])", r"\1 ", text)
    for _, _, w in dates_in(t) + times_in(t):
        t = t.replace(w, " | ")
    out = []
    for part in re.split(r"(?<!\bDr)(?<!\bSt)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\b[A-Z])[.!?:;|]+(?:\s|$)", t):
        for x in re.finditer(r"\b[A-Z0-9][\w'’&.-]*(?:,?\s+(?:(?:of|the|a|and|de|la|by|vs|vs\.|&|-)\s+)*[A-Z0-9#][\w'’&.-]*)*", part):
            ws = x[0].split()
            whole = " ".join(ws).strip(" .,'")
            while ws and ws[0].strip(",.").lower() in COMMON:
                ws.pop(0)
            while ws and ws[-1].strip(",.") in ("I", "I'll", "I'd", "I'm", "and", "the", "And", "If"):
                ws.pop()
            v = re.sub(r"['’]s$", "", " ".join(ws).strip(" .,'"))
            if len(re.findall(r"[A-Za-z]", v)) > 1:
                out += [v] + ([v.split(",")[0]] if "," in v else []) + ([re.sub(r"^\d+\s+", "", v)] if re.match(r"\d+\s", v) else []) + ([re.sub(r"\s+\d+$", "", v)] if re.search(r"\D\s+\d+$", v) else [])
                if v != whole and len(whole.split()) > len(v.split()) and len(whole.split()) < 8:
                    out.append(whole)  # a title can begin with a common word
    return out


def value_options(c, name, k):
    """Every value the records, the conversation or the service description allow for field k, newest first."""
    tool = c["tools"][name]
    s = tool["slots"][k]
    kind, out = kind_of(s), []

    def add(value, label):
        if value is not None and not any(same_text(value, v) for _, v in out):
            out.append((label, value))

    d = tool["optional"].get(k)
    absent = [(ABSENT, "")] if k in tool["optional"] and (d is None or str(d).lower() in NOTHING) else []
    if kind in ("list", "yes_no"):
        return [(v, v) for v in s["possible_values"]] + absent
    for _, _, v, w in [*reversed(mentions(c, tool, k)), *reversed(mentions(c, tool, k, True))]:
        if kind == "date":
            add(v, f"{datetime.date.fromisoformat(v):%A}, {v}")
        elif kind == "time":
            add(v, f"{v} ({w})" if w != v else v)
        else:
            add(v, v)
    if kind == "text":
        own = column(c, tool, k)
        if len(own) == 1 and own[0] not in [v for _, v in out]:
            add(own[0], own[0])
        talk = norm(" ".join(t for _, t in c["dialog"]))
        far = []
        for q, r in reversed(c["records"]):  # values found for another service that were spoken about, and the address of a place that was chosen
            spoken = [x for x, y in r.items() if len(norm(y)) > 5 and re.search(r"[A-Za-z]{3}", str(y)) and str(y) not in ("True", "False") and norm(y) in talk]
            for x in spoken:
                add(r[x], r[x])
            mine = set(norm(k.replace("_", " ") + " " + s["description"]).split())
            far += [y for x, y in r.items() if spoken and x not in spoken and re.search(r"[A-Za-z]{3}", str(y)) and str(y) not in ("True", "False") and any(len(w) > 3 and w in mine for w in x.split("_"))]
        for _, t in reversed(c["dialog"]):
            for p in phrases(t):
                add(p, p)
        for y in far:
            add(y, y)
    else:
        for q, r in reversed(c["records"]):
            if q == tool["service"] and k in r:
                add(canon(s, r[k]), str(canon(s, r[k])))
    if d is not None and str(d).lower() not in NOTHING:
        add(str(d), f"{d} (the usual value)")
    if kind == "text":
        rest = [norm(y) for q, r in c["records"] if q == tool["service"] and k in r for x, y in r.items() if x != k and len(norm(y)) > 8]
        out = [(l, v) for l, v in out if not other_column(c, tool, k, v) and (any(same_text(v, y) for y in own) or not own or not any(norm(v) in y for y in rest))]
    elif out:
        return out[:MENU_MAX] + absent  # a date, time or amount must have been said
    return out[: MENU_MAX - 1] + absent + [(OTHER, None)]


def evidence(c, name, k, values, open_fields=()):
    """The value that the records or the conversation decide without a model, or None. In the training conversations these rules
    were right in 96% to 100% of the cases, except two open dates (87%) and two fields that share one list (86%), where a question to the model did worse.
    1. The search results give one value for the chosen thing, or one value for all.   2. The value that was said last.   3. The usual value, if nothing was said."""
    tool = c["tools"][name]
    s = tool["slots"][k]
    kind = kind_of(s)
    if kind in ("text", "time"):
        row = chosen_row(c, tool, k, {x: y for x, y in settled(c, tool, values).items() if x not in open_fields})
        if row is not None:
            return row
    if kind == "text":
        own = column(c, tool, k)
        if len(own) == 1:
            return own[0]
        if given_name(c, tool, k):
            return given_name(c, tool, k)
        spot = place(c, tool, k)
        if spot:
            return spot[0]
    M = one_date(c, tool, k) if kind == "date" and alone(tool, k) else mentions(c, tool, k)
    if kind == "date" and not alone(tool, k):
        two = [x for x in tool["slots"] if kind_of(tool["slots"][x]) == "date"]
        pair = two_dates(c, tool, two) if len(two) == 2 else None
        if pair:
            other = settled(c, tool, values).get(two[1 - two.index(k)]) if two[1 - two.index(k)] not in open_fields else None
            if other is None or (pair[0] < other if two.index(k) == 0 else pair[1] > other):
                return pair[two.index(k)]
        said_ = []
        for _, _, v, _ in M:
            if v in said_:
                said_.remove(v)
            said_.append(v)
        if len(two) != 2:
            return None
        other = two[1 - two.index(k)]
        V = settled(c, tool, values)
        if other not in open_fields and V.get(other):
            fit = [d for d in said_ if (d < V[other] if two.index(k) == 0 else d > V[other])]
            if fit:
                return fit[-1]
        return sorted(said_[-2:])[two.index(k)] if len(said_) > 1 else None
    if M and (kind in ("text", "yes_no") or alone(tool, k) or kind == "list" and k in tool["required"]):
        return M[-1][2]
    d = tool["optional"].get(k)
    if not M and kind == "list" and d is not None and str(d).lower() not in NOTHING:
        return str(d)
    return None


def reader_repair_view(c, note, flags, wide):
    """Fallback: the Reader writes the open fields once. All other fields stay locked."""
    draft = note if valid_shape(note) and note["request"] in c["tools"] else None
    fields = {f["field"] for f in flags}
    whole = draft is None or fields & {"all", "request"}
    shown = {"request": "???", "values": "???"} if whole else dict(request=draft["request"], values={**{k: v for k, v in draft["values"].items() if k in c["tools"][draft["request"]]["slots"]}, **{k: "???" for k in fields}})
    tools = c["tools"] if whole else {draft["request"]: c["tools"][draft["request"]]}
    talk = c["dialog"] if wide else c["dialog"][-NEAR:]
    L = [today_line(), "", "CONVERSATION" if wide else "LATEST PART OF THE CONVERSATION"] + [f"{w}: {t}" for w, t in talk]
    L += ["", "ACTIONS THE TEAM CAN CARRY OUT"] + tool_lines(tools)
    L += ["", "YOUR EARLIER NOTE FAILED A CHECK"] + ["- " + f["msg"] for f in flags[:4]]
    L += ["", "NOTE TO COMPLETE", json.dumps(shown, ensure_ascii=False), "", 'Replace every "???" with what the customer wants now. Keep the rest exactly as shown. Return the complete note as JSON only.']
    return "\n".join(L), whole, fields


def merge_note(old, new, whole, fields):
    if whole or not valid_shape(new):
        return new
    return dict(request=old["request"], values={**{k: v for k, v in old["values"].items() if k not in fields}, **{k: new["values"][k] for k in fields if k in new["values"]}})


def choice_repair(c, note, flags, talk, write_value, log, wide=False, skip=()):
    """Returns a repaired note. Only the field at fault is asked. If the action changes, its other fields are checked again."""
    ok = valid_shape(note) and note["request"] in c["tools"]
    new = dict(request=note["request"], values=dict(note["values"])) if ok else dict(request=None, values=dict(note["values"]) if valid_shape(note) else {})
    fields = {f["field"] for f in flags}
    if not ok or fields & {"request", "all"}:
        bad = set(skip) | ({note["request"]} if ok and any(f["code"] == "already_done" for f in flags) else set())
        lead = topic(c, bad if len(bad) < len(c["tools"]) else ())
        best = max(lead, key=lead.get)
        # Measured on training conversations: once another action is done, the leading open one is right in 97% of the cases
        need = 0.25 if c["done"] and not any(d["name"] == best for d in c["done"]) else TOPIC_TAKE
        if all(lead[best] - x > need for n, x in lead.items() if n != best):
            log.append(dict(event="choice", field="request", options=1, conf=1.0, asked=0, picked=best))
            new["request"] = best
        else:
            new["request"] = choose(c, talk, log, "request", TARGET_Q, target_options(c, bad), wide)
    name = new["request"]
    tool = c["tools"][name]
    new["values"] = {k: v for k, v in new["values"].items() if k in tool["slots"]}
    if ok and name != note["request"]:  # the values were meant for another action: read them again
        old, new["values"] = new["values"], {}
        for k in tool["slots"]:
            v = evidence(c, name, k, new["values"])
            if v is not None or k in old:
                new["values"][k] = old[k] if v is None else v
    asked = set()
    todo = [f["field"] for f in flags if f["field"] in tool["slots"]]
    while True:
        todo = [k for k in dict.fromkeys(todo + [f["field"] for f in value_contracts(c, name, new["values"]) if f["field"] in tool["slots"]]) if k not in asked]
        if not todo:
            return new
        k = todo.pop(0)
        asked.add(k)
        known = evidence(c, name, k, new["values"], [f["field"] for f in flags if f["field"] not in asked or f["field"] == k])
        if known is not None:
            log.append(dict(event="choice", field=k, options=1, conf=1.0, asked=0, picked=str(known)))
            new["values"][k] = known
            continue
        v = choose(c, talk, log, k, VALUE_Q.format(what=tool["text"], field=k, text=tool["slots"][k]["description"]), value_options(c, name, k), wide)
        if v is None:
            if talk is None:
                raise Unsure(k)
            v = write_value(new, k)
            if empty(v):
                raise Unsure(k)
        if v == "":
            new["values"].pop(k, None)
        else:
            new["values"][k] = v


# ---------- One episode ----------
ARMS = ["none", "generic", "critic", "rule", "tourniquet"]
EXTRA_CAP, ROUNDS = 4, 2


def episode(c, arm, ask):
    """ask(role, messages, seed) -> reply dict. Every arm shares the same first answers, so arms split only at an alarm."""
    log, calls, extra, clock, seen_seed, known = [], [], 0, [0], {}, {}
    guard_on, by_choice = arm in ("generic", "rule", "tourniquet"), arm in ("rule", "tourniquet")

    def talk(role, msgs, kind):
        i = seen_seed.get(role, 0)
        seen_seed[role] = i + 1
        r = ask(role, msgs, f"{c['id']}|{role}|{i}")
        prior = [k["input_tokens"] for k in calls if k["role"] == role] if kind == "repair" and arm == "generic" else []
        calls.append(dict(role=role, kind=kind, key=r["key"], tokens=r["tokens"], fresh=r["tokens"] - (min(max(prior), r["input_tokens"]) if prior else 0), input_tokens=r["input_tokens"], output_tokens=r["output_tokens"], seconds=r["seconds"]))
        return r["raw"]

    def answer(n, msgs):
        """One multiple-choice question to the Reader. One token out, no sampling, so the same question is never asked twice."""
        if (n, msgs[1]["content"]) in known:
            return known[n, msgs[1]["content"]]
        r = ask(f"Choice:{n}", msgs, f"{c['id']}|Choice|0")
        text, prior = msgs[1]["content"], [k["text"] for k in calls if k["kind"] == "choice"]
        common = max([len(os.path.commonprefix([text, p])) for p in prior], default=0)
        calls.append(dict(role="Reader", kind="choice", key=r["key"], text=text, tokens=r["tokens"], fresh=r["tokens"] - int(r["input_tokens"] * common / max(1, len(text))), input_tokens=r["input_tokens"], output_tokens=r["output_tokens"], seconds=r["seconds"]))
        known[n, text] = r
        return r

    def first(role, view):
        return [dict(role="system", content=PROMPT[role]), dict(role="user", content=view)]

    def timed(fn, *a):
        t = time.perf_counter_ns()
        try:
            return fn(*a)
        finally:
            clock[0] += time.perf_counter_ns() - t

    def note_check(raw):
        return timed(note_contracts, c, read_note(raw, c))

    def call_check(raw, note):
        return timed(call_contracts, c, read_call(raw, c), note)

    def write_note(old, flags, wide):
        """The Reader writes the open fields once in free text."""
        view, whole, fields = reader_repair_view(c, old, flags, wide)
        return merge_note(old, read_note(talk("Reader", first("Reader", view), "written"), c), whole, fields)

    def write_value(draft, k):
        nonlocal extra
        if extra >= EXTRA_CAP:
            return None
        extra += 1
        v = write_note(draft, [flag("value_missing", k, f"{k} still has to be filled in.")], True)
        return v["values"].get(k) if valid_shape(v) else None

    def mend(raw, flags, wide=False):
        """Repair the note by choice. A second round, with the whole conversation, only if a check still fails."""
        nonlocal extra
        best, bestf, note, skip = raw, flags, read_note(raw, c), set()
        for k in range(ROUNDS):
            try:
                new = choice_repair(c, note, flags, None if arm == "rule" else answer, write_value, log, wide or k > 0, skip)
            except Unsure as x:
                if arm == "tourniquet" and extra < EXTRA_CAP:
                    extra += 1
                    old = read_note(best, c)
                    text = json.dumps(write_note(old, bestf, k > 0), ensure_ascii=False)
                    nf = note_check(text)
                    log.append(dict(event="repair", role="Reader", round=k + 1, before=[f["code"] for f in bestf], after=[f["code"] for f in nf], changed=read_note(text, c) != old, written=True))
                    if not nf:
                        return text, []
                log.append(dict(event="unsure", field=str(x)))
                break
            text = json.dumps(new, ensure_ascii=False)
            nf = note_check(text)
            log.append(dict(event="repair", role="Reader", round=k + 1, before=[f["code"] for f in flags], after=[f["code"] for f in nf], changed=new != note))
            if not nf:
                return text, []
            if weight(nf) < weight(bestf):
                best, bestf = text, nf
            if new == note:
                log.append(dict(event="stuck"))
                break
            skip, note, flags = (skip | {new["request"]} if any(f["code"] == "already_done" for f in nf) else skip), new, nf
        return best, bestf

    def repair(role, base, raw, flags, check):
        """Generic retry, and the last rewrite by the Planner or Operator."""
        nonlocal extra
        best, bestf, rounds = raw, flags, 0
        while bestf and rounds < ROUNDS and extra < EXTRA_CAP:
            rounds += 1
            extra += 1
            new = talk(role, base + [dict(role="assistant", content=best), dict(role="user", content=feedback(role))], "repair")
            nf = check(new)
            log.append(dict(event="repair", role=role, round=rounds, before=[f["code"] for f in bestf], after=[f["code"] for f in nf], changed=parse_json(new) != parse_json(best)))
            if weight(nf) < weight(bestf):
                best, bestf = new, nf
        return best, bestf

    def level_one(note, plan_raw, pf):
        fix = timed(rule_fix, c, note)
        if fix is not None and not call_check(json.dumps(fix), note):
            log.append(dict(event="rule_fix", role="Planner"))
            return json.dumps(fix, ensure_ascii=False), []
        return plan_raw, pf

    def plan_once(kind):
        note = read_note(note_raw, c)
        base = first("Planner", planner_view(c, json.dumps(note, ensure_ascii=False) if note else note_raw[:1500], note))
        return base, note, talk("Planner", base, kind)

    base_r = first("Reader", reader_view(c))
    note_raw = first_raw = talk("Reader", base_r, "normal")
    nf = note_check(note_raw)
    log.append(dict(event="check", role="Reader", flags=nf))
    if nf and by_choice:
        note_raw, nf = mend(note_raw, nf)
    elif nf and arm == "generic":
        note_raw, nf = repair("Reader", base_r, note_raw, nf, note_check)

    fix = timed(rule_fix, c, read_note(note_raw, c)) if by_choice and note_raw != first_raw and not nf else None
    if fix is not None:
        # A repaired note that passes every check leaves one call. The ledger writes it, so no model call is spent on it.
        base_p, note, plan_raw = None, read_note(note_raw, c), json.dumps(fix, ensure_ascii=False)
        log.append(dict(event="rule_fix", role="Planner"))
    else:
        base_p, note, plan_raw = plan_once("normal")
    first_plan = plan_raw
    pf = call_check(plan_raw, note)
    log.append(dict(event="check", role="Planner", flags=pf))
    if pf and by_choice and not nf and valid_shape(note) and note["request"] in c["tools"] and plan_raw:
        plan0, tool0 = read_call(plan_raw, c), c["tools"][note["request"]]
        for f in [f for f in pf if f["code"] in ("handoff_value", "handoff_added") and isinstance(plan0, dict)]:
            k, theirs = f["field"], plan0["arguments"].get(f["field"])
            known = evidence(c, note["request"], k, {**note["values"], **plan0["arguments"]})
            if theirs is not None and known is not None and same_text(str(known), str(theirs)):
                note = dict(note, values={**note["values"], k: theirs})
                log.append(dict(event="disagreement", field=k, picked=str(theirs)))
        if note != read_note(note_raw, c):
            note_raw = json.dumps(note, ensure_ascii=False)
            pf = call_check(plan_raw, note)
    if pf and guard_on:
        if by_choice:
            plan_raw, pf = level_one(note, plan_raw, pf)
        if pf and by_choice and not any(x["event"] in ("unsure", "stuck") for x in log):
            # The plan is blocked by a value that came with the note. Trace it back and ask the Reader about that field.
            back = nf or [f for f in pf if f["code"] not in ("schema", "handoff_request", "handoff_value", "handoff_added")]
            if back:
                log.append(dict(event="traced_to_reader", codes=[f["code"] for f in pf], changed=True))
                new, _ = mend(note_raw, back, True)
                v = read_note(new, c)
                fix = timed(rule_fix, c, v)
                if fix and weight(call_check(json.dumps(fix), v)) < weight(pf):
                    note_raw, note, plan_raw = new, v, json.dumps(fix, ensure_ascii=False)
                    pf = call_check(plan_raw, note)
                    log.append(dict(event="rule_fix", role="Planner"))
        if pf and arm == "generic":
            plan_raw, pf = repair("Planner", base_p, plan_raw, pf, lambda r: call_check(r, note))
    if arm == "critic":
        # Our untrained version of the ToolCritic idea: a critic reads everything, names the error, and the team revises once.
        call = read_call(plan_raw, c)
        rec = records_for(c, call.get("name") if isinstance(call, dict) else None)
        view = reader_view(c).rsplit("\n\n", 1)[0] + "\n\nSEARCH RESULTS OF THIS SERVICE\n" + "\n".join([f"- {record_line(r)}" for r in rec] or ["none"]) + "\n\nACTION TO CHECK\n" + (json.dumps(call, ensure_ascii=False) if call else plan_raw[:1500])
        v = parse_json(talk("Critic", first("Critic", view), "critic"))
        err = str((v or {}).get("error", "none")).strip().lower()
        log.append(dict(event="critic", error=err, reason=str((v or {}).get("reason", ""))[:400]))
        if err != "none":
            msg = f"A reviewer found a possible error in the action that followed from your note. Error: {err}. {str(v.get('reason', ''))[:400]} Check it against the information above and answer again. Return only the JSON object."
            note_raw = talk("Reader", base_r + [dict(role="assistant", content=note_raw), dict(role="user", content=msg)], "repair")
            base_p, note, plan_raw = plan_once("downstream")
    plan = read_call(plan_raw, c)

    # Commit rule, the same for every guarded arm. A repaired action must pass every check.
    # An untouched action is released unless a hard check failed.
    touched = note_raw != first_raw or plan_raw != first_plan
    held = guard_on and bool(pf) and (touched or any(f["code"] in HARD for f in pf))
    final = None
    if not held:
        base_o = first("Operator", "APPROVED PLAN\n" + (json.dumps(plan, ensure_ascii=False) if plan else plan_raw[:1500]))
        op_raw = talk("Operator", base_o, "normal")
        same = lambda r: [] if read_call(r, c) == plan else [flag("operator_drift", "action", "The call differs from the approved plan.")]
        of = same(op_raw)
        log.append(dict(event="check", role="Operator", flags=of))
        if of and guard_on:
            op_raw, of = (json.dumps(plan), []) if by_choice else repair("Operator", base_o, op_raw, of, same)
            held = bool(of)
        final = None if held else read_call(op_raw, c)
    for k in calls:
        k.pop("text", None)
    return dict(id=c["id"], point=c["point"], task=c["task"], split=c["split"], domain=c["domain"], service=c["service"], arm=arm, held=held, final=final, note=read_note(note_raw, c), first_note=read_note(first_raw, c), log=log, calls=calls, extra=extra, check_ms=clock[0] / 1e6, alarm=any(x["event"] == "check" and x["flags"] for x in log))


# ---------- Scoring. The only place that reads the reference action ----------
def value_right(c, tool, k, got):
    """Equal to the stored value, or to another wording of it that the dataset itself accepts."""
    s, gold, d = tool["slots"][k], c["gold"]["arguments"].get(k), tool["optional"].get(k)
    clean = lambda v: None if empty(v) else v
    g, x = clean(gold), clean(got)
    if g is None and x is not None and clean(d) is None:  # a true detail that the reference leaves out, such as the artist of the chosen song
        a, names = c["gold"]["arguments"], [y for y in tool["slots"] if kind_of(tool["slots"][y]) == "text" and y in c["gold"]["arguments"]]
        rows = [r for q, r in c["records"] if q == tool["service"] and any(y in r and same_text(r[y], a[y]) for y in names) and all(same_text(r[y], a[y]) for y in names if y in r)]
        if any(k in r and same_text(str(r[k]), str(x)) for r in rows):
            return True
    if g is None or x is None:  # an optional field that is left out has its usual value
        g, x = g if g is not None else clean(d), x if x is not None else clean(d)
        if g is None or x is None:
            return g is None and x is None
    if kind_of(s) != "text":
        return canon(s, x) == canon(s, g)
    return any(same_text(x, y) or norm(x).startswith(norm(y).rstrip() + " ") and str(x)[len(str(y)):].lstrip().startswith(",") for y in [g, *c["accepted"].get(k, [])])  # "5800 Hollis Street, Emeryville"


def note_errors(note, c):
    if not valid_shape(note):
        return ["schema"]
    if note["request"] != c["gold"]["name"]:
        return ["request"]
    tool = c["tools"][c["gold"]["name"]]
    return [k for k in tool["slots"] if not value_right(c, tool, k, note["values"].get(k))]


def score(ep, c):
    ep["first_note_errors"] = note_errors(ep["first_note"], c)
    ep["note_errors"] = note_errors(ep["note"], c)
    if ep["held"]:
        ep["outcome"] = "held"
    elif service_accepts(c, ep["final"]):
        ep["outcome"] = "rejected"
    else:
        tool = c["tools"][ep["final"]["name"]]
        right = ep["final"]["name"] == c["gold"]["name"] and all(value_right(c, tool, k, ep["final"]["arguments"].get(k)) for k in tool["slots"])
        ep["outcome"] = "correct" if right else "wrong_write"
    ep["correct"] = int(ep["outcome"] == "correct")
    ep["tokens"] = sum(k["tokens"] for k in ep["calls"])
    ep["fresh"] = sum(k["fresh"] for k in ep["calls"])
    ep["n_calls"] = len(ep["calls"])
    return ep


def method_hash():
    """Fingerprint of everything that decides an answer. It is frozen before the main test."""
    fns = [in_name, place, about, cue, roles, own_dates, one_date, two_dates, answered, picked, given_name, explained, norm, topic, task_contract, settled, store_form, weight, parse_json, parse_call, dates_in, times_in, number, same_text, mostly_said, kind_of, canon, tools_of, reader_view, planner_view, menu_view, mentions, column, other_column, chosen_row, alone, evidence, count_words, yes_no_in, tidy_name, read_note, read_call, value_contracts, note_contracts, call_contracts, service_accepts, rule_fix, choose, phrases, value_options, reader_repair_view, merge_note, choice_repair, episode]
    norm_code = lambda f: json.dumps([f.__code__.co_code.hex(), [str(sorted(x, key=str) if isinstance(x, frozenset) else x) for x in f.__code__.co_consts if not hasattr(x, "co_code")]])
    return hashlib.sha256(json.dumps([PROMPT, YES, NO, PLACE, SPOT, STREET, CUE, WEAK, NAMED, SURE, MIN_CONF, NEAR, MENU_MAX, EXTRA_CAP, ROUNDS, sorted(HARD), FADE, TOPIC_ALARM, TOPIC_TAKE, sorted(PLAIN), *map(norm_code, fns)]).encode()).hexdigest()


# ---------- The framework in one place ----------
class Tourniquet:
    """A repair layer around a team of agents. It needs a description of the services and nothing else that is special for a domain.

    1. check    fixed rules read the note or the call. No model.
    2. locate   every alarm names one field. All other fields stay locked.
    3. repair   one possible value: take it. Several: the agent answers one multiple-choice question.
    4. recheck  the same rules read the repaired step.
    5. release  or hold it for a person.
    """

    def __init__(self, services):
        self.services = {s["service_name"]: s for s in services}

    def case(self, conversation, results=(), done=(), last_service=None, name="case"):
        """conversation: [(speaker, text)], results: [(service, record)], done: actions already carried out."""
        return dict(id=name, point=name, task=name, split="", domain="", service="", tools=tools_of(list(self.services), self.services), dialog=[list(x) for x in conversation], records=[list(x) for x in results], done=list(done), last_service=last_service)

    def check(self, case, note, call=None):
        return call_contracts(case, call, note) if call else note_contracts(case, note)

    @staticmethod
    def locate(flags):
        return list(dict.fromkeys(f["field"] for f in flags))

    def run(self, case, ask):
        """ask(role, messages, seed) is any language model."""
        return episode(case, "tourniquet", ask)
