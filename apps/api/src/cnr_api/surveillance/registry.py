"""What the surveillance engine knows: districts, groups, indicators, and months.

registry.json holds the lists and the wording, unchanged from surveillance.js.
"""

import datetime
import json
import math
import re
from pathlib import Path

from cnr_api.core.config import settings
from cnr_api.research import jsvalues as js

DATA = json.loads(Path(__file__).with_name("registry.json").read_text("utf-8"))
REGIONS, GROUPS, INDICATORS = DATA["regions"], DATA["groups"], DATA["indicators"]
CAVEAT = DATA["caveat"]
DISTRICTS = [{"district": name, "region": region} for region, names in REGIONS.items()
             for name in names]
_PLACES = {d["district"].lower(): d for d in DISTRICTS}
# The city councils sit inside a district, and their records count there
CITIES = {"mzuzu": "mzimba", "lilongwe": "lilongwe", "blantyre": "blantyre", "zomba": "zomba"}
BANDS = ("very low", "low", "medium", "high", "very high")
WHO_LIMITS = {"stunting": (2.5, 10, 20, 30), "wasting": (2.5, 5, 10, 15),
              "overweight": (2.5, 5, 10, 15)}
MALAWI = datetime.timezone(datetime.timedelta(hours=2))
MOST_MONTHS = 36


class Refused(ValueError):
    pass


def place(given):
    """{district, region}, or None."""
    text = re.sub(r"[_\s-]+", " ", js.string("" if given is None else given).lower()).strip()
    city = text.endswith(" city")
    text = re.sub(r"\s+(district|city|council|dho)\Z", "", text).strip()
    if city and text in CITIES:
        return _PLACES[CITIES[text]]
    return _PLACES.get({"nkhatabay": "nkhata bay", "mzuzu": "mzimba"}.get(text, text))


def indicators_of(group):
    return [name for name, about in INDICATORS.items() if group in about["groups"]]


def who_band(indicator, group, prevalence):
    """How serious WHO calls this prevalence. For children under five only."""
    limits = WHO_LIMITS.get(INDICATORS[indicator].get("who"))
    if not limits or group != "under5" or prevalence is None:
        return None
    return BANDS[sum(prevalence >= limit for limit in limits)]


def min_cell():
    """Groups smaller than this are never shown."""
    return max(5, settings.surveillance_min_cell)


def rounded(value, places=0):
    factor = 10 ** places
    out = math.floor(value * factor + 0.5) / factor
    return int(out) if out.is_integer() else out


# ── months, as "2027-01-01" ─────────────────────────────────────────────────

def this_month(now=None):
    return (now or datetime.datetime.now(MALAWI)).astimezone(MALAWI).strftime("%Y-%m-01")


def plus(month, count):
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 + count
    return f"{index // 12:04}-{index % 12 + 1:02}-01"


def apart(first, last):
    return (int(last[:4]) - int(first[:4])) * 12 + int(last[5:7]) - int(first[5:7])


def months(first, last):
    return [plus(first, n) for n in range(apart(first, last) + 1)]


def month_of(text):
    """The month of "2027-01" or "2027-01-14", or None."""
    text = js.string("" if text is None else text).strip()
    if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", text, re.ASCII):
        return None
    try:
        datetime.date.fromisoformat(text if len(text) == 10 else f"{text}-01")
    except ValueError:
        return None
    return f"{text[:7]}-01"


def whole(text):
    """parseInt, or None."""
    found = re.match(r"\s*([+-]?\d{1,9})", text or "", re.ASCII)
    return int(found[1]) if found else None


def window(params, now=None, count=12):
    """(first month, last month) from ?from=, ?to= and ?months=. Raises Refused."""
    last = this_month(now)
    if params.get("to"):
        last = month_of(params["to"])
        if not last:
            raise Refused("'to' must be a month like 2026-09 (or a date)")
    if params.get("from"):
        first = month_of(params["from"])
        if not first:
            raise Refused("'from' must be a month like 2026-01 (or a date)")
    else:
        wanted = whole(params["months"]) if params.get("months") is not None else count
        if wanted is None or not 1 <= wanted <= MOST_MONTHS:
            raise Refused(f"'months' must be a whole number from 1 to {MOST_MONTHS}")
        first = plus(last, 1 - wanted)
    if first > last:
        raise Refused("'from' must not be after 'to'")
    if apart(first, last) + 1 > MOST_MONTHS:
        raise Refused(f"The window can cover at most {MOST_MONTHS} months")
    return first, last


def reference():
    about = DATA["reference"]
    return {
        **about, "privacy": {**about["privacy"], "minimum_cell_size": min_cell()},
        "regions": REGIONS, "districts": DISTRICTS, "population_groups": GROUPS,
        "settings": DATA["settings"],
        "indicators": {name: {
            "label": i["label"], "population_groups": i["groups"], "statuses": i["statuses"],
            "counts_as_case": i["case"], "severe": i["severe"], "kind": i["kind"],
            "classified_by_server_from_measurements": bool(i.get("computed")),
            "derived": bool(i.get("derived"))} for name, i in INDICATORS.items()},
        "method": DATA["method"], "data_caveat": CAVEAT,
    }
