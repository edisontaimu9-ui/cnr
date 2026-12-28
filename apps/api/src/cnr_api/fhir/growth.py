"""POST /fhir/Observation/$evaluate-growth, ported from the old fhir.js and fhirGrowth.js.

A translation layer: FHIR Parameters in, Observations out. Postnatal ages use the WHO growth
indicators, gestational ages use the Fenton preterm chart. Screening aid only, not a diagnosis.
The Fenton reference rows live in the database only and are never returned (licence condition).
"""

import datetime
import math
import re

from cnr_api.clinical import growth

LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
V3 = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"

WEIGHT = {"code": "29463-7", "display": "Body weight"}
LENGTH = {"code": "8302-2", "display": "Body height"}
HC = {"code": "9843-4", "display": "Head circumference"}
BMI = {"code": "39156-5", "display": "Body mass index (BMI)"}
MUAC = {"code": "56072-2", "display": "Circumference.mid upper arm - Left"}
LOINC_CODES = {"weight": WEIGHT, "length": LENGTH, "hc": HC, "bmi": BMI}

# assess() key -> code, display, LOINC, unit, value field, reference.
INDICATORS = {
    "length_height_for_age": ("length-height-for-age", "Length/height-for-age", LENGTH, "cm",
                              "value_cm", "who-2006-2007-length-height-for-age"),
    "weight_for_age": ("weight-for-age", "Weight-for-age", WEIGHT, "kg", "weight_kg",
                       "who-2006-2007-weight-for-age"),
    "weight_for_length_height": ("weight-for-length-height", "Weight-for-length/height", WEIGHT,
                                 "kg", "weight_kg", "who-2006-weight-for-length-height"),
    "bmi_for_age": ("bmi-for-age", "BMI-for-age", BMI, "kg/m2", "bmi", "who-bmi-for-age"),
    "hc_for_age": ("hc-for-age", "Head circumference-for-age", HC, "cm", "hc_cm",
                   "who-2006-hc-for-age"),
    "muac_for_age": ("muac-for-age", "MUAC-for-age", MUAC, "cm", "muac_cm",
                     "who-2006-muac-for-age"),
    "muac_fixed": ("muac-fixed-cutoffs", "MUAC fixed cut-offs", MUAC, "cm", "muac_cm",
                   "fixed-muac-cutoffs"),
}

INTERPRETATION = {
    code: statuses.split("|")
    for code, statuses in {
        "N": "normal|within expected range|appropriate",
        "LL": "severely stunted|severely underweight|severe wasting|severe thinness|"
              "severe microcephaly|very low|severe",
        "L": "stunted|underweight|moderate wasting|thinness|microcephaly|low|moderate",
        "H": "tall|high weight-for-age|possible risk of overweight|overweight|macrocephaly|high",
        "HH": "very tall|very high weight-for-age|obesity|severe macrocephaly|very high",
    }.items()
}
STATUS_CODE = {status: code for code, statuses in INTERPRETATION.items() for status in statuses}
# The Fenton and single-BMI answers use a shorter table.
SHORT_CODE = {"small": "L", "appropriate": "N", "large": "H", "severe thinness": "LL",
              "thinness": "L", "normal": "N", "overweight": "H", "obesity": "HH"}

FENTON_NOTE = (
    "Screening aid only, not a diagnosis. SGA/LGA labels are only valid AT BIRTH per Fenton's own "
    "guidance; 'status' is a generic +/-2SD read usable at any age for interval growth monitoring. "
    "Weight includes the WHO SD23 correction for extreme values; length/HC do not (matches "
    "Fenton's own calculator)."
)
BMI_NOTE = (
    "Screening aid only, not a diagnosis. Cut-offs: severe thinness < -3SD, thinness < -2SD, "
    "normal -2SD to +1SD, overweight > +1SD, obesity > +2SD."
)
# FHIR date and dateTime. A time without a zone is read as UTC.
DATE = re.compile(
    r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})"
    r"(?:T([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.[0-9]+)?)?(Z|[+-][0-9]{2}:[0-9]{2})?)?)?)?"
)


class Refused(Exception):
    def __init__(self, message, status=400, code="invalid"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def outcome(message, code="invalid"):
    return {"resourceType": "OperationOutcome",
            "issue": [{"severity": "error", "code": code, "diagnostics": message}]}


def number(value):
    """A finite JSON number, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def plain(value):
    """Whole numbers are printed without a decimal point."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def text_of(value):
    """A value as the old API wrote it inside a message."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(plain(value))


# ── input ────────────────────────────────────────────────────────────────────

VALUES = ("valueQuantity", "valueCode", "valueString", "valueDecimal", "valueInteger",
          "valueDate", "valueDateTime")


def _value(parameter):
    for name in VALUES:
        if name in parameter and (name != "valueQuantity" or parameter[name]):
            return parameter[name]
    return None


def _named(items):
    if not isinstance(items, list):
        return []
    return [p for p in items
            if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"]]


def flatten(body):
    found = {}
    for p in _named(body.get("parameter")):
        if isinstance(p.get("part"), list):
            entries = found.get(p["name"])
            if not isinstance(entries, list):
                entries = found[p["name"]] = []
            entries.append({sub["name"]: _value(sub) for sub in _named(p["part"])})
        else:
            found[p["name"]] = _value(p)
    return found


def _quantity(q):
    if not isinstance(q, dict):
        return None, ""
    unit = q.get("code") or q.get("unit") or ""
    return number(q.get("value")), unit.lower() if isinstance(unit, str) else ""


def grams(q):
    value, unit = _quantity(q)
    if value is None or unit not in ("g", "kg"):
        return None
    return value if unit == "g" else value * 1000


def kilograms(q):
    value = grams(q)
    return None if value is None else value / 1000


def centimetres(q):
    value, unit = _quantity(q)
    if value is None or unit not in ("cm", "m"):
        return None
    return value if unit == "cm" else value * 100


def instant(text):
    """A FHIR date or dateTime as a UTC datetime, else None. Day 29-31 rolls over."""
    match = DATE.fullmatch(text)
    if not match:
        return None
    year, month, day, hour, minute, second, zone = match.groups()
    year, month, day = int(year), int(month or 1), int(day or 1)
    hour, minute, second = int(hour or 0), int(minute or 0), int(second or 0)
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour <= 23 and minute <= 59 and second <= 59):
        return None
    try:
        at = datetime.datetime(year, month, 1, hour, minute, second)
        at += datetime.timedelta(days=day - 1)
        if zone and zone != "Z":
            offset = datetime.timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6]))
            at = at - offset if zone[0] == "+" else at + offset
    except (ValueError, OverflowError):
        return None
    return at


def parse(body, now):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = flatten(body)
    sex = p["sex"].lower() if isinstance(p.get("sex"), str) else None
    if sex not in ("male", "female"):
        raise Refused("Parameter 'sex' is required: male or female "
                      "(FHIR administrative-gender codes).")
    measurements = p.get("measurement")
    if not isinstance(measurements, list) or not measurements:
        raise Refused("At least one 'measurement' part ({type, value}) is required.")
    for m in measurements:
        if m.get("type") not in ("weight", "length", "hc", "bmi", "muac"):
            got = text_of(m["type"]) if "type" in m else "undefined"
            raise Refused("measurement.type must be weight, length, hc, bmi, or muac "
                          f'(got "{got}").')

    def string(name):
        return p[name] if isinstance(p.get(name), str) else None

    weeks, birth = number(p.get("gestationalAgeWeeks")), string("birthDate")
    if weeks is None and birth is None:
        raise Refused(
            "Provide either 'gestationalAgeWeeks' (+ optional 'gestationalAgeDays') for a "
            "preterm/gestational-age evaluation, or 'birthDate' for a postnatal-age evaluation.")
    days, year = number(p.get("gestationalAgeDays")), number(p.get("referenceYear"))
    effective = string("effectiveDateTime")
    if effective is None:
        effective = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    return {
        "sex": sex,
        "measurements": measurements,
        "effective": effective,
        "weeks": weeks,
        "days": 0 if days is None else days,
        "year": 2025 if year is None else year,
        "birth": birth,
        "measured": (string("measured") or "").lower(),
        "muac_scheme": (string("muacScheme") or "").lower(),
    }


def route_of(parsed):
    """Returns ("fenton" | "who-growth" | "bmi-for-age", postnatal age in months)."""
    weeks = parsed["weeks"]
    if weeks is not None:
        if not 22 <= weeks <= 50:
            raise Refused(f"gestationalAgeWeeks must be 22-50 (got {text_of(weeks)}).", 422)
        return "fenton", None
    birth, at = instant(parsed["birth"]), instant(parsed["effective"])
    if birth is None or at is None:
        raise Refused(f'Could not parse birthDate "{parsed["birth"]}" / effectiveDateTime '
                      f'"{parsed["effective"]}".', 422)
    months = (at.year - birth.year) * 12 + at.month - birth.month - (at.day < birth.day)
    if not 0 <= months <= 228:
        raise Refused(
            f"Postnatal age {months} months is outside every reference this facade covers "
            "(birth to 19y0m, or use gestationalAgeWeeks for a preterm infant).", 422)
    if months >= 61 and all(m["type"] == "bmi" for m in parsed["measurements"]):
        return "bmi-for-age", months
    return "who-growth", months


# ── building Observations ────────────────────────────────────────────────────

def _coding(base, system, **fields):
    return {"coding": [{"system": f"{base}/fhir/CodeSystem/{system}", **fields}]}


def _component(base, code, display, value):
    return {"code": _coding(base, "growth-metric", code=code, display=display), **value}


def _status(base, status):
    concept = {"valueCodeableConcept": _coding(base, "growth-status", code=status)}
    return _component(base, "status", "Growth status", concept)


def _quantity_of(value, unit):
    return {"value": plain(value), "unit": unit, "system": UCUM, "code": unit}


def _interpretation(table, status):
    return [{"coding": [{"system": V3, "code": table.get(status, "N")}]}]


def _extension(base, name, value):
    return {"url": f"{base}/fhir/StructureDefinition/{name}", "valueString": value}


# ── Fenton ───────────────────────────────────────────────────────────────────

def _normal_cdf(z):
    x = z / math.sqrt(2)
    sign = -1 if x < 0 else 1
    x = abs(x)
    t = 1 / (1 + 0.3275911 * x)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t
             + 0.254829592) * t * math.exp(-x * x)
    return 0.5 * (1 + sign * y)


def fenton_classify(row, value, metric):
    """z-score, percentile and status from one LMS row. Weight gets the SD23 correction."""
    power, median, spread = float(row["l"]), float(row["m"]), float(row["s"])
    try:
        if power != 0:
            z = (math.pow(value / median, power) - 1) / (power * spread)
        else:
            z = math.log(value / median) / spread
        if metric == "weight" and (z > 3 or z < -3):
            sign = 1 if z > 3 else -1
            sd3 = median * math.pow(1 + power * spread * (3 * sign), 1 / power)
            sd2 = median * math.pow(1 + power * spread * (2 * sign), 1 / power)
            step = sd3 - sd2 if sign > 0 else sd2 - sd3
            z = 3 * sign + (value - sd3) / step
    except (ValueError, ZeroDivisionError, OverflowError):
        z = math.nan
    if not math.isfinite(z):
        raise Refused(f'measurement.value for "{metric}" is outside what the Fenton reference '
                      "can classify.", 422)
    percentile = growth.rnd(_normal_cdf(z) * 1000, 0) / 10
    z = growth.rnd(z, 2) + 0  # the status is read from the z-score as shown
    status = "small" if z < -2 else "large" if z > 2 else "appropriate"
    return {"z": plain(z), "percentile": plain(percentile), "status": status}


def fenton(base, parsed, fenton_row):
    sex = "boys" if parsed["sex"] == "male" else "girls"
    year, weeks, days = parsed["year"], parsed["weeks"], parsed["days"]
    observations = []
    for m in parsed["measurements"]:
        metric = m["type"]
        if metric == "bmi":
            raise Refused("measurement.type 'bmi' is not valid for a gestational-age (Fenton) "
                          "evaluation — use weight, length, or hc.")
        unit = "g" if metric == "weight" else "cm"
        value = grams(m.get("value")) if metric == "weight" else centimetres(m.get("value"))
        if value is None:
            raise Refused(f'measurement.value for "{metric}" needs a recognized unit '
                          "(g/kg for weight, cm/m for length/hc).")
        # The old API classified a negative value as "appropriate".
        if value <= 0:
            raise Refused(f'measurement.value for "{metric}" must be greater than zero.')
        row = fenton_row(year, sex, metric, (weeks - 22) * 7 + days)
        if not row:
            raise Refused(
                "Fenton reference row for this age (has sql/013 been run and the table seeded "
                "for this reference_year/metric?) not found", 404, "not-found")
        result = fenton_classify(row, value, metric)
        coding = [{"system": LOINC, **LOINC_CODES.get(metric, {})}]
        observations.append({
            "resourceType": "Observation",
            "status": "final",
            "code": {"coding": coding},
            "effectiveDateTime": parsed["effective"],
            "valueQuantity": _quantity_of(value, unit),
            "component": [
                _component(base, "z-score", "Z-score", {"valueQuantity": {"value": result["z"]}}),
                _component(base, "percentile", "Percentile",
                           {"valueQuantity": {"value": result["percentile"], "unit": "%"}}),
                _status(base, result["status"]),
            ],
            "interpretation": _interpretation(SHORT_CODE, result["status"]),
            "note": [{"text": FENTON_NOTE}],
            "extension": [
                _extension(base, "growth-reference-used", f"fenton-preterm-{text_of(year)}"),
                _extension(base, "gestational-age", f"{text_of(weeks)}w{text_of(days)}d"),
            ],
        })
    if len(observations) == 1:
        return observations[0]
    return {"resourceType": "Bundle", "type": "collection", "total": len(observations),
            "entry": [{"resource": o} for o in observations]}


# ── WHO indicators ───────────────────────────────────────────────────────────

def assess_params(parsed, months):
    """The measurements as the query /growth/assess reads."""
    params = {"sex": "boys" if parsed["sex"] == "male" else "girls", "age_months": str(months)}
    seen = set()
    for m in parsed["measurements"]:
        kind, value = m["type"], m.get("value")
        if kind in seen:
            raise Refused(f'measurement.type "{kind}" was given more than once.')
        seen.add(kind)
        if kind == "weight":
            kg = kilograms(value)
            if kg is None:
                raise Refused("weight needs a unit: kg or g.")
            params["weight_kg"] = repr(kg)
        elif kind in ("length", "hc"):
            cm = centimetres(value)
            if cm is None:
                raise Refused(f"{kind} needs a unit: cm or m.")
            params[f"{kind}_cm"] = repr(cm)
        elif kind == "muac":
            amount, unit = _quantity(value)
            if amount is None or unit not in ("cm", "mm"):
                raise Refused("muac needs a unit: cm or mm.")
            params[f"muac_{unit}"] = repr(amount)
        # "bmi" is worked out from weight and length.
    if parsed["measured"]:
        params["measured"] = parsed["measured"]
    if parsed["muac_scheme"]:
        params["muac_scheme"] = parsed["muac_scheme"]
    return params


def _indicator(base, key, result, months, effective):
    code, display, loinc, unit, value_key, reference = INDICATORS[key]
    if key == "bmi_for_age":
        reference = "who-2006-bmi-for-age-under-5" if months <= 60 else "who-2007-bmi-for-age"
    concept = _coding(base, "growth-indicator", code=code, display=display)
    components = [_component(base, "indicator", "Growth indicator",
                             {"valueCodeableConcept": concept})]
    if number(result.get("z_score")) is not None:
        components.append(_component(base, "z-score", "Z-score",
                                     {"valueQuantity": {"value": plain(result["z_score"])}}))
    if number(result.get("percentile")) is not None:
        quantity = {"value": plain(result["percentile"]), "unit": "%"}
        components.append(_component(base, "percentile", "Percentile",
                                     {"valueQuantity": quantity}))
    components.append(_status(base, result["status"]))
    observation = {"resourceType": "Observation", "status": "final",
                   "code": {"coding": [{"system": LOINC, **loinc}]}}
    if number(result.get(value_key)) is not None:
        observation["valueQuantity"] = _quantity_of(result[value_key], unit)
    observation |= {
        "component": components,
        "interpretation": _interpretation(STATUS_CODE, result["status"]),
        "extension": [
            _extension(base, "growth-reference-used", reference),
            _extension(base, "postnatal-age-months", str(months)),
        ],
    }
    notes = []
    if result.get("implausible"):
        notes.append({"text": "Value is biologically implausible for this age and sex; check the "
                              "measurement and units."})
    adjustment = result.get("position_adjustment")
    if adjustment:
        notes.append({"text": adjustment.get("note")
                      or "Length/height was adjusted for lying vs standing measurement."})
    if notes:
        observation["note"] = notes
    if key == "muac_fixed":
        components.append(_component(base, "scheme", "Fixed MUAC scheme",
                                     {"valueString": result["scheme"]}))
    observation["effectiveDateTime"] = effective
    return observation


def who_bundle(base, months, assessed, effective):
    resources, errors = [], []
    for key, result in assessed["indicators"].items():
        if "error" in result:
            errors.append(f"{INDICATORS[key][0]}: {result['error']}")
        else:
            resources.append(_indicator(base, key, result, months, effective))
    signals = assessed.get("acute_malnutrition_signals")
    if signals:
        level = _coding(base, "acute-malnutrition-level", code=signals["level"])
        reasons = [_component(base, "reason", "Reason", {"valueString": reason})
                   for reason in signals.get("reasons") or []]
        resources.append({
            "resourceType": "Observation",
            "status": "final",
            "effectiveDateTime": effective,
            "code": _coding(base, "growth-indicator", code="acute-malnutrition-signals",
                            display="Acute malnutrition signals"),
            "component": [
                _component(base, "status", "Growth status", {"valueCodeableConcept": level}),
                *reasons,
                _component(base, "oedema-assessed", "Oedema assessed", {"valueBoolean": False}),
            ],
            "note": [{"text": signals["note"]}],
            "extension": [_extension(base, "postnatal-age-months", str(months))],
        })
    bundle = {"resourceType": "Bundle", "type": "collection", "total": len(resources),
              "entry": [{"resource": r} for r in resources]}
    issues = [{"severity": "error", "code": "invalid", "diagnostics": e} for e in errors]
    issues += [{"severity": "information", "code": "informational",
                "diagnostics": f"{n['indicator']}: {n['reason']}"}
               for n in assessed.get("not_assessed") or []]
    if issues:
        bundle["entry"].append({"resource": {"resourceType": "OperationOutcome", "issue": issues}})
    return bundle


# ── one BMI value, 5-19 years ────────────────────────────────────────────────

def bmi_for_age(base, parsed, months, fetch):
    found = {}
    for m in parsed["measurements"]:
        found.setdefault(m["type"], m.get("value"))
    # This route is only taken when every measurement is a BMI.
    value = found["bmi"]
    bmi = number(value.get("value")) if isinstance(value, dict) else None
    if bmi is None or not 0 < bmi <= 100:
        raise Refused("Computed/provided BMI is not plausible.")
    sex = "boys" if parsed["sex"] == "male" else "girls"
    rows = fetch("bmi_for_age", {"sex": sex, "age_months": months}, 1)
    if not rows:
        raise Refused("BMI-for-age reference row not found", 404, "not-found")
    result = growth.classify_bmi_for_age(rows[0], bmi)
    return {
        "resourceType": "Observation",
        "status": "final",
        "code": {"coding": [{"system": LOINC, **BMI}]},
        "valueQuantity": _quantity_of(result["bmi"], "kg/m2"),
        "component": [_status(base, result["status"])],
        "interpretation": _interpretation(SHORT_CODE, result["status"]),
        "note": [{"text": BMI_NOTE}],
        "extension": [
            _extension(base, "growth-reference-used", "who-2007-bmi-for-age"),
            _extension(base, "postnatal-age-months", str(months)),
        ],
        "effectiveDateTime": parsed["effective"],
    }


# ── the operation ────────────────────────────────────────────────────────────

def evaluate(body, base, fetch, fenton_row, now):
    """FHIR Parameters in, FHIR resource out. Raises Refused."""
    parsed = parse(body, now)
    route, months = route_of(parsed)
    if route == "fenton":
        return fenton(base, parsed, fenton_row)
    if route == "bmi-for-age":
        return bmi_for_age(base, parsed, months, fetch)
    params = assess_params(parsed, months)
    try:
        assessed = growth.assess(params, fetch)
    except growth.InputError as error:
        raise Refused(str(error)) from None
    return who_bundle(base, months, assessed, parsed["effective"])
