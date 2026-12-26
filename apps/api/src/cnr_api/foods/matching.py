# ruff: noqa: SIM905
"""Food-name ranking, ported from chakudya-api src/foodMatching.js.

Behaviour must stay identical to the old API: tests/fixtures/food_matching.json
holds the answers the JavaScript gives. Names follow the FCT shape
"<base>[, <qualifier>...][ (<local name or ingredients>)]".
"""

import re
import unicodedata

STATE_WORDS = set(
    "raw cooked boiled fried roasted grilled baked steamed soaked dried smoked toasted stewed "
    "fermented blanched poached braised sauteed sautéed uncooked parboiled".split()
)
FORM_WORDS = set(
    "flour ground powder powdered paste juice puree pureed mashed sliced chopped shredded whole "
    "peeled unpeeled husked shelled grated crushed milled flaked diced minced".split()
)
FRESHNESS_WORDS = set("fresh ripe unripe green wild young mature old".split())
VARIETY_WORDS = set("white brown red black yellow purple".split())
# Attached to the base word, these name a different prepared dish.
DISH_WORDS = set(
    "porridge pudding cake bread sauce stew soup salad pie fritters chips crisps juice wine beer "
    "biscuit biscuits scones pancake pancakes dumpling dumplings relish".split()
)
ATTRIBUTE_CATEGORIES = (
    ("state", STATE_WORDS),
    ("form", FORM_WORDS),
    ("freshness", FRESHNESS_WORDS),
    ("variety", VARIETY_WORDS),
)
ALL_ATTRIBUTE_WORDS = STATE_WORDS | FORM_WORDS | FRESHNESS_WORDS | VARIETY_WORDS
SPELLING_VARIANTS = {"sima": "nsima", "mgayiwa": "mgaiwa"}

_CHICHEWA_STEMS = {
    "ophika": "cooked",
    "aiwisi": "raw",
    "ouma": "dried",
    "okazinga": "fried",
    "owotcha": "roasted",
    "oviika": "soaked",
}
CHICHEWA_STATE_WORDS = {
    prefix + stem: state for stem, state in _CHICHEWA_STEMS.items() for prefix in ("w", "y", "z", "ch")
}
STATE_CANONICAL = {"uncooked": "raw", "sautéed": "sauteed"}
MOIST_HEAT = {"boiled", "steamed", "stewed", "poached", "braised"}
DRY_HEAT = {"fried", "roasted", "baked", "grilled", "toasted", "sauteed"}
DISH_DEFAULT_STAPLE = {"nsima": "maize"}
DISH_PREFERRED_VARIANT = {"nsima": ["refined"]}
COMPOSITE_MARKERS = {"and", "with"}
DEFAULT_STATE_FOR_BARE = {"rice": "cooked", "mpunga": "cooked"}
QUERY_FILLER_WORDS = {"ya", "la", "wa", "a", "an", "the", "of", "some"}
RIPE_LIKE = {"ripe", "fresh", "mature"}


def tokenize(text):
    folded = unicodedata.normalize("NFD", (text or "").lower())
    folded = re.sub("[\u0300-\u036f]", "", folded)
    return [SPELLING_VARIANTS.get(w, w) for w in re.findall(r"[a-z']+", folded)]


def state_of(word):
    if word in STATE_WORDS:
        return STATE_CANONICAL.get(word, word)
    return CHICHEWA_STATE_WORDS.get(word)


def state_relation(asked, named):
    """(kind, bonus) for the state asked for against the state a row names."""
    if asked == named:
        return "match", 18
    if "cooked" in (asked, named):
        other = named if asked == "cooked" else asked
        if other in MOIST_HEAT:
            return "related", 10
        if other in DRY_HEAT:
            return "related", 5
        return "conflict", -25
    if asked in MOIST_HEAT and named in MOIST_HEAT:
        return "related", 4
    if asked in DRY_HEAT and named in DRY_HEAT:
        return "related", 2
    return "conflict", -25


def _best_relation(state, named):
    return max((state_relation(state, n) for n in named), key=lambda r: r[1])


def parse_food_name(food_name):
    name = food_name or ""
    paren = re.match(r"^(.*?)\s*\(([^)]*)\)\s*\Z", name)
    main = (paren.group(1) if paren else name).strip()
    segments = [s.strip() for s in main.split(",") if s.strip()]
    return {
        "base": tokenize(segments[0] if segments else main),
        "qualifiers": [w for s in segments[1:] for w in tokenize(s)],
        "paren": tokenize(paren.group(2)) if paren else [],
        "all": tokenize(main),
    }


def parse_query(query):
    words = tokenize(query)
    stated = {"state": None, "form": None, "freshness": None, "variety": None}
    core = []
    for word in words:
        state = state_of(word)
        if state and not stated["state"]:
            stated["state"] = state
            continue
        for category, word_set in ATTRIBUTE_CATEGORIES:
            if category != "state" and word in word_set and not stated[category]:
                stated[category] = word
                break
        else:
            core.append(word)
    return {"words": words, "core": core, "stated": stated}


def implied_state_for(attrs):
    if attrs["stated"]["state"]:
        return None
    states = [DEFAULT_STATE_FOR_BARE.get(w) for w in attrs["core"] if w not in QUERY_FILLER_WORDS]
    if states and states[0] and all(s == states[0] for s in states):
        return states[0]
    return None


def _implied_form(attrs, supplied):
    """supplied: None means "not given"; a dict (even empty) replaces the default."""
    base = {"state": implied_state_for(attrs)} if supplied is None else supplied
    return {k: base[k] for k in ("state", "freshness") if base.get(k) and not attrs["stated"][k]}


def implied_defaults_for(query):
    words = [w for w in tokenize(query) if w not in QUERY_FILLER_WORDS]
    staples = [DISH_DEFAULT_STAPLE.get(w) for w in words]
    if not words or not all(staples) or any(s != staples[0] for s in staples):
        return None
    preferred = [v for w in words for v in DISH_PREFERRED_VARIANT.get(w, [])]
    return {"staple": staples[0], "preferred": list(dict.fromkeys(preferred))}


def prefer_default_staple(rows, query):
    implied = implied_defaults_for(query)
    if not implied or len(rows) < 2:
        return rows

    def rank(row):
        parsed = parse_food_name(row.get("food_name"))
        if implied["staple"] not in parsed["base"]:
            return 3
        if COMPOSITE_MARKERS.intersection(parsed["base"]):
            return 2
        return 0 if any(w in parsed["qualifiers"] for w in implied["preferred"]) else 1

    return sorted(rows, key=rank)


def score_candidate(row, attrs, ctx=None):
    """(score, reasons) for one row. Only comparable within one query."""
    ctx = ctx or {}
    form = ctx.get("form") or {}
    name = row.get("food_name") or ""
    parsed = parse_food_name(name)
    base, quals, paren = parsed["base"], parsed["qualifiers"], parsed["paren"]
    words, core, stated_all = attrs["words"], attrs["core"], attrs["stated"]
    reasons = []
    score = 0

    if name.strip().lower() == " ".join(words):
        score += 100
        reasons.append("exact_name")
    elif len(words) > 1 and sorted(parsed["all"]) == sorted(words):
        score += 30
        reasons.append("same_words_as_main_name")

    in_base = [w for w in core if w in base]
    ratio = len(in_base) / len(core) if core else 0
    score += ratio * 40
    if ratio == 1 and core:
        reasons.append("full_core_match_in_base")
    if core and len(base) == len(core) and ratio == 1:
        score += 15
        reasons.append("base_equals_core")

    only_quals = [w for w in core if w not in base and w in quals]
    if only_quals:
        score += len(only_quals) * 10
        reasons.append("core_match_in_qualifier")

    dish = [w for w in base if w in DISH_WORDS]
    if dish:
        if any(w in words for w in dish):
            score += 20
            reasons.append("requested_dish_word")
        else:
            score -= 30
            reasons.append("unrequested_dish_word")

    implied = implied_defaults_for(" ".join(words))
    if implied and implied["staple"] in base:
        if COMPOSITE_MARKERS.intersection(base):
            score += 8
            reasons.append("default_staple_composite")
        else:
            score += 25
            reasons.append("default_staple")
            if any(w in quals for w in implied["preferred"]):
                score += 6
                reasons.append("default_variant")

    for category, word_set in ATTRIBUTE_CATEGORIES:
        stated = stated_all[category]
        if category == "state":
            found = [state_of(w) for w in parsed["all"] + paren]
            named = list(dict.fromkeys(s for s in found if s))
            if stated and named:
                kind, bonus = _best_relation(stated, named)
                score += bonus
                reasons.append(f"state_{kind}")
            elif named and form.get("state"):
                kind, _ = _best_relation(form["state"], named)
                bonus, label = {"match": (14, "match"), "related": (8, "related")}.get(kind, (-10, "other"))
                score += bonus
                reasons.append(f"default_state_{label}")
            elif named:
                score -= 4
                reasons.append("state_unrequested")
            continue
        value = next((w for w in parsed["all"] if w in word_set), None)
        if category == "freshness" and not stated and value and form.get("freshness"):
            want = form["freshness"]
            if value == want:
                bonus, label = 14, "match"
            elif value in RIPE_LIKE and want in RIPE_LIKE:
                bonus, label = 6, "related"
            else:
                bonus, label = -10, "other"
            score += bonus
            reasons.append(f"default_freshness_{label}")
            continue
        if stated and value == stated:
            score += 18
            reasons.append(f"{category}_match")
        elif stated and value:
            score -= 15 if category == "variety" else 25
            reasons.append(f"{category}_conflict")
        elif not stated and value:
            score -= 4
            reasons.append(f"{category}_unrequested")

    unrequested = [w for w in quals if w not in ALL_ATTRIBUTE_WORDS and w not in core]
    if unrequested:
        score -= len(unrequested) * 3
        reasons.append("uncategorized_qualifier_unrequested")

    unaccounted = [w for w in core if w not in base and w not in quals]
    if unaccounted:
        paren_ratio = len([w for w in unaccounted if w in paren]) / len(core)
        if paren_ratio > 0:
            score += paren_ratio * 35
            reasons.append("parenthetical_match")
            if paren_ratio == 1:
                reasons.append("full_parenthetical_match")

    if core and all(w in base or w in quals or w in paren for w in core):
        score += 20
        reasons.append("full_query_coverage")

    if ctx.get("gap_words") and ctx.get("alias_words") and ctx["alias_words"].intersection(base):
        score += 20
        reasons.append("alias_match_in_base")

    score += max(0, 10 - len(name) / 10)
    return score, reasons


def score_candidates(rows, query, aliases=(), implied=None):
    """[(score, reasons, row)], best first. Ties keep the database order."""
    attrs = parse_query(query)
    ctx = {"form": _implied_form(attrs, implied)}
    if aliases and attrs["core"]:
        parsed = [parse_food_name(r.get("food_name")) for r in rows]
        ctx["gap_words"] = [
            w for w in attrs["core"]
            if not any(w in p["base"] or w in p["qualifiers"] or w in p["paren"] for p in parsed)
        ]
        ctx["alias_words"] = {w for a in aliases for w in tokenize(a) if w not in attrs["words"]}
    scored = [(*score_candidate(row, attrs, ctx), row) for row in rows]
    return sorted(scored, key=lambda s: -s[0])


def rank_rows(rows, query, aliases=(), implied=None):
    if len(rows) < 2:
        return rows
    return [row for _, _, row in score_candidates(rows, query, aliases, implied)]


def has_stated_attributes(query):
    return any(parse_query(query)["stated"].values())


def retrieval_term_for(query):
    kept = [w for w in parse_query(query)["core"] if w not in QUERY_FILLER_WORDS]
    return " ".join(kept) if kept else (query or "").strip()


def search_ranked(fetch_rows, raw_query, max_results=8, rank_query="", aliases=(), implied=None):
    """Shortlist with fetch_rows(term, width), then rank by intent."""
    query = re.sub(r"[A-Za-z']+", lambda m: SPELLING_VARIANTS.get(m[0].lower(), m[0]), raw_query)
    intent = rank_query or query
    width = min(max_results * 3, 50)
    rows = list(fetch_rows(query, width) or [])
    if not rank_query and len(rows) < max_results and has_stated_attributes(intent):
        core = retrieval_term_for(intent)
        if core and core.lower() != query.strip().lower():
            seen = {r["id"] for r in rows}
            for row in fetch_rows(core, width) or []:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    rows.append(row)
    if implied_defaults_for(intent):
        ordered = prefer_default_staple(rows, intent)
    else:
        ordered = rank_rows(rows, intent, aliases, implied)
    return ordered[:max_results]
