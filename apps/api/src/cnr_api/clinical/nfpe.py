"""Nutrition-focused physical examination, ported from chakudya-api.

nfpeInterpret and the list handlers (src/nfpe.js). Pure: no I/O. The caller passes the clinical_reference_values
rows to index_rows. tests/fixtures/nfpe.json holds the JavaScript's answers for made-up rows.
"""

import math
import re
from decimal import ROUND_HALF_UP, Decimal

from cnr_api.clinical.biochemistry import _plain, _present

CONDITION = "nfpe"
SOURCE = (
    "Krause's Food & the Nutrition Care Process, 16th ed., Appendix 11 Nutrition-Focused Physical "
    "Assessment (M. D. Litchford), pp. 1067-1075; Part 2 adapted from the Academy/ASPEN consensus "
    "statement (White et al., JPEN 2012). Rows live in clinical_reference_values."
)
CONTEXTS = {"acute": "acute illness or injury", "chronic": "chronic illness",
            "social": "social or environmental circumstances"}
CONTEXT_ALIAS = {
    "acute": "acute", "acute illness": "acute", "injury": "acute", "chronic": "chronic",
    "chronic illness": "chronic", "social": "social", "environmental": "social",
    "social or environmental": "social", "social/environmental": "social",
}
GRADE_ALIAS = {
    "normal": "well_nourished", "none": "well_nourished", "well_nourished": "well_nourished",
    "wellnourished": "well_nourished", "mild": "mild_moderate", "moderate": "mild_moderate",
    "mild_moderate": "mild_moderate", "mild-moderate": "mild_moderate", "severe": "severe",
}
GRADE_RANK = {"well_nourished": 0, "mild_moderate": 1, "severe": 2}
MAX_ITEMS = 60
STOP = {"the", "and", "of", "in", "or", "with", "to", "a", "an", "on", "by", "for", "is", "are",
        "see", "part"}
CHARACTERISTICS = ("energy_intake", "weight_loss", "body_fat", "muscle_mass",
                   "fluid_accumulation", "grip_strength")


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _norm(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _tokens(value):
    return [t for t in _norm(value).split(" ") if len(t) > 2 and t not in STOP]


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    if isinstance(value, str):
        if not value.strip() or "_" in value:
            return None
        try:
            value = float(value)
        except ValueError:
            return None
    return value if math.isfinite(value) else None


def _show(number):
    return str(int(number)) if float(number).is_integer() else str(number)


def _known(**fields):
    """Leave out what a row does not have, as the old API's JSON did."""
    return {key: value for key, value in fields.items() if value is not None}


def index_rows(rows):
    ref = {"sites": [], "aspen": {}, "systems": [], "findings": [], "meta": None,
           "procedure": None}
    for raw in rows:
        if raw.get("condition") != CONDITION or raw.get("active") is False:
            continue
        row = {"key": raw["item_key"], "topic": raw.get("topic"), "value": raw.get("value") or {},
               "source": raw.get("source"), "notes": raw.get("notes"),
               "order": raw.get("sort_order") or 0}
        topic = row["topic"]
        if topic == "meta" and row["key"] == "disclaimer":
            ref["meta"] = row["value"].get("text")
        elif topic == "sites":
            if row["key"] == "procedure_notes":
                ref["procedure"] = row["value"].get("text")
            else:
                ref["sites"].append(row)
        elif topic == "aspen":
            ref["aspen"][row["key"]] = row
        elif topic in ("systems", "findings"):
            ref[topic].append(row)
    for name in ("sites", "systems", "findings"):
        ref[name].sort(key=lambda r: r["order"])
    systems = {s["key"]: s["value"] for s in ref["systems"]}
    for finding in ref["findings"]:
        value = finding["value"]
        system = systems.get(value.get("system"), {})
        label = value.get("system_label")
        if label is None:
            label = system.get("label", value.get("system"))
        normal = value.get("normal_findings")
        if normal is None:
            normal = system.get("normal_findings")
        finding["value"] = {**value, "system_label": label, "normal_findings": normal}
    return ref


def _public_finding(finding):
    value = finding["value"]
    return {
        "key": finding["key"],
        **_known(system=value.get("system"), system_label=value.get("system_label"),
                 abnormal_finding=value.get("abnormal_finding"),
                 nutrition_etiologies=value.get("nutrition_etiologies"),
                 nonnutritional_etiologies=value.get("nonnutritional_etiologies")),
        "normal_findings": value.get("normal_findings"),
        **_known(source=finding["source"]),
    }


def _match_finding(ref, text, system):
    """The closest finding to free text, optionally inside one system."""
    wanted = _tokens(text)
    if not wanted:
        return None
    best, best_score = None, 0
    for finding in ref["findings"]:
        value = finding["value"]
        if system and value.get("system") != system:
            continue
        words = set(_tokens(f"{value.get('abnormal_finding')} {value.get('system_label')}"))
        hits = sum(
            t in words or any(len(w) > 4 and (w.startswith(t) or t.startswith(w)) for w in words)
            for t in wanted
        )
        score = hits / len(wanted)
        if score > best_score:
            best, best_score = finding, score
    return (best, best_score) if best and best_score >= 0.5 else None


def _sites(ref, sites, summary):
    if not isinstance(sites, list) or not sites or len(sites) > MAX_ITEMS:
        raise Refused(f"'sites' must be a list of 1 to {MAX_ITEMS} items {{site, grade}}")
    results = []
    for i, item in enumerate(sites):
        if not (isinstance(item, dict) and _present(item.get("site"))
                and _present(item.get("grade"))):
            raise Refused(f"sites[{i}] needs site and grade")
        key = _norm(item["site"]).replace(" ", "_")
        found = next((s for s in ref["sites"] if s["key"] == key), None)
        if not found:
            known = ", ".join(s["key"] for s in ref["sites"])
            raise Refused(f"sites[{i}]: unknown site '{str(item['site'])[:40]}'. Sites: {known}")
        given = str(item["grade"]).lower()
        grade = GRADE_ALIAS.get(given.strip().replace(" ", "_"))
        if not grade:
            raise Refused(f"sites[{i}]: grade must be well_nourished, mild_moderate or severe")
        value = found["value"]
        domain = value.get("domain")
        if GRADE_RANK[grade] > GRADE_RANK.get(summary.get(domain), -1):
            summary[domain] = grade
        grouped = grade == "mild_moderate" and given in ("mild", "moderate")
        results.append({
            "site": found["key"], "grade": grade,
            "malnutrition_indicator": grade != "well_nourished",
            **_known(label=value.get("label"), domain=domain,
                     printed_descriptor=value.get(grade), technique=value.get("tip"),
                     note="The chart groups mild and moderate in one column." if grouped else None),
        })
    return {
        "assessed": len(results),
        "flagged": sum(r["malnutrition_indicator"] for r in results),
        "by_domain": dict(summary), "results": results,
        "note": "Lower-body sites (patella, thigh, calf) are less sensitive to change. Edema can "
                "mask fat and muscle loss; rule out other causes of edema.",
    }


def _findings(ref, findings):
    if not isinstance(findings, list) or not findings or len(findings) > MAX_ITEMS:
        raise Refused(f"'findings' must be a list of 1 to {MAX_ITEMS} items {{key}} or "
                      "{system, text}")
    matched, unmatched = [], []
    for i, raw in enumerate(findings):
        item = {"text": raw} if isinstance(raw, str) else raw
        if not (isinstance(item, dict)
                and (_present(item.get("key")) or _present(item.get("text")))):
            raise Refused(f"findings[{i}] needs key, or text (with optional system)")
        system = str(item["system"]).lower() if _present(item.get("system")) else None
        if system and not any(s["key"] == system for s in ref["systems"]):
            raise Refused(f"findings[{i}]: unknown system '{system[:40]}'. GET /nfpe/systems "
                          "lists them.")
        if _present(item.get("key")):
            row = next((f for f in ref["findings"] if f["key"] == str(item["key"])), None)
            if not row:
                raise Refused(f"findings[{i}]: unknown key '{str(item['key'])[:60]}'. GET "
                              "/nfpe/findings lists the keys.")
            hit = (row, 1)
        else:
            hit = _match_finding(ref, item.get("text"), system)
        said = item.get("text") if item.get("text") is not None else item.get("key")
        if not hit:
            unmatched.append({"input": said, "system": system,
                              "reason": "no finding in the chart matches closely; use GET "
                                        "/nfpe/findings?q= to search"})
            continue
        confidence = float(Decimal(hit[1]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        matched.append({"input": said, "match_confidence": confidence,
                        **_public_finding(hit[0])})
    tally, other = {}, set()
    for match in matched:
        for cause in match.get("nutrition_etiologies", []):
            tally[cause] = tally.get(cause, 0) + 1
        other.update(match.get("nonnutritional_etiologies", []))
    ranked = sorted(tally.items(), key=lambda t: (-t[1], t[0].lower(), t[0]))
    return {
        "matched": len(matched), "unmatched": unmatched, "results": matched,
        "possible_nutrition_etiologies": [
            {"etiology": cause, "supporting_findings": count} for cause, count in ranked
        ],
        "nonnutritional_causes_to_exclude": sorted(other),
        "note": "Etiologies are possibilities from the chart, ranked by how many of the entered "
                "findings point to them. Confirm with intake, anthropometry and biochemistry, and "
                "rule out the nonnutritional causes before attributing a finding to a deficiency.",
    }


def _energy_class(rule, pct, days):
    for name in ("severe", "non_severe"):
        band = rule[name]
        low = pct < band["pct_lt"] if "pct_lt" in band else pct <= band["pct_lte"]
        long = days > band["days_gt"] if "days_gt" in band else days >= band["days_gte"]
        if low and long:
            return name
    return "none"


def _weight_class(rule, pct, days):
    """Severe: loss above the band's percentage. Non-severe: loss at or above it."""
    for band in rule["severe"]:
        if days <= band["days"] and pct > band["pct"]:
            return "severe", band["text"]
    for band in rule["non_severe"]:
        if days <= band["days"] and pct >= band["pct"]:
            return "non_severe", band["text"]
    return "none", None


def _aspen(ref, context, given, summary):
    rules = ref["aspen"]
    if "energy_intake" not in rules or "weight_loss" not in rules:
        raise Refused("The ASPEN rows are not loaded. Run sql/048 in Supabase.", 503)
    where = CONTEXTS[context]
    rows, notes = [], []

    if _present(given.get("energy_intake_pct")) or _present(given.get("energy_intake_days")):
        pct, days = _num(given.get("energy_intake_pct")), _num(given.get("energy_intake_days"))
        if pct is None or not 0 <= pct <= 300 or days is None or days < 0:
            raise Refused("Energy intake needs energy_intake_pct (% of estimated requirement, "
                          "0-300) and energy_intake_days (how long)")
        rule = rules["energy_intake"]["value"]["contexts"][context]
        rows.append({
            "characteristic": "energy_intake",
            "classification": _energy_class(rule, pct, days),
            "observed": f"{_show(pct)}% of estimated requirement for {_show(days)} days",
            "criteria": {"non_severe": rule["non_severe"]["text"],
                         "severe": rule["severe"]["text"]},
        })

    if _present(given.get("weight_loss_pct")) or _present(given.get("weight_loss_days")):
        pct, days = _num(given.get("weight_loss_pct")), _num(given.get("weight_loss_days"))
        if pct is None or not 0 <= pct <= 100 or days is None or days <= 0:
            raise Refused("Weight loss needs weight_loss_pct (% of usual weight lost, 0-100) and "
                          "weight_loss_days (over how many days)")
        rule = rules["weight_loss"]["value"]["contexts"][context]
        found, band = _weight_class(rule, pct, days)
        rows.append({
            "characteristic": "weight_loss", "classification": found,
            "observed": f"{_show(pct)}% of usual weight lost over {_show(days)} days",
            "matched_band": band,
            "criteria": {"non_severe": [b["text"] for b in rule["non_severe"]],
                         "severe": [b["text"] for b in rule["severe"]]},
        })
        notes.append("Weight loss is judged against usual weight; allow for dehydration or fluid "
                     "retention, which can hide or exaggerate loss.")

    for key, domain in (("body_fat", "fat"), ("muscle_mass", "muscle"),
                        ("fluid_accumulation", "fluid")):
        grade = str(given[key]).lower().strip() if _present(given.get(key)) else None
        origin = "supplied"
        if not grade and summary.get(domain):
            grade = "none" if summary[domain] == "well_nourished" else summary[domain]
            origin = "worst site grade from 'sites'"
        if not grade:
            continue
        if grade not in ("none", "mild", "moderate", "severe", "mild_moderate"):
            raise Refused(f"'{key}' must be none, mild, moderate or severe")
        rule = rules[key]["value"]["contexts"][context]
        unresolved = grade == "mild_moderate" and "moderate" in rule["severe_grades"]
        if grade == "none":
            found = "none"
        elif grade != "mild_moderate" and grade in rule["severe_grades"]:
            found = "severe"
        else:
            found = "non_severe"
        row = {
            "characteristic": key, "classification": found,
            "observed": f"{grade.replace('_', '-', 1)} ({origin})",
            "criteria": _known(non_severe=rule.get("non_severe"), severe=rule.get("severe")),
        }
        if unresolved:
            row["note"] = (f"In {where} a moderate grade counts as severe and a mild grade as "
                           "non-severe. Send 'mild' or 'moderate' to settle it; counted as "
                           "non-severe until then.")
        rows.append(row)

    if _present(given.get("grip_strength_reduced")):
        raw = given["grip_strength_reduced"]
        reduced = raw is True or str(raw).lower() == "true"
        rows.append({
            "characteristic": "grip_strength",
            "classification": "severe" if reduced else "none",
            "observed": "measurably reduced against the device's normative standards"
                        if reduced else "not reduced",
            "criteria": {"severe": "Measurably reduced", "non_severe": "N/A"},
        })

    severe = sum(r["classification"] == "severe" for r in rows)
    positive = sum(r["classification"] != "none" for r in rows)
    if severe >= 2:
        status = "severe_malnutrition_criteria_met"
        summary_text = (f"{severe} characteristics meet the severe criteria for malnutrition in "
                        f"the context of {where} (minimum 2).")
    elif positive >= 2:
        status = "non_severe_malnutrition_criteria_met"
        summary_text = (f"{positive} characteristics meet at least the non-severe (moderate) "
                        f"criteria in the context of {where} (minimum 2).")
    elif len(rows) < 2:
        status = "insufficient_data"
        summary_text = (f"Only {len(rows)} of the 6 characteristics supplied. At least 2 positive "
                        "characteristics are needed, so send more.")
    else:
        status = "criteria_not_met"
        summary_text = (f"Fewer than 2 characteristics meet the criteria for malnutrition in the "
                        f"context of {where}. This does not exclude risk: reassess and consider "
                        "other tools.")
    if severe == 1 and positive >= 2:
        notes.append("One severe and one or more non-severe characteristics: the severe "
                     "threshold (2 severe) is not reached, so the result is non-severe.")
    seen = {r["characteristic"] for r in rows}
    return {
        "context": where, "status": status, "summary": summary_text,
        "characteristics_positive": positive, "characteristics_severe": severe,
        "minimum_required": 2, "characteristics": rows,
        "not_assessed": [k for k in CHARACTERISTICS if k not in seen], "notes": notes,
    }


def _context(value):
    if not _present(value):
        return None
    found = CONTEXT_ALIAS.get(str(value).lower().strip())
    if not found:
        raise Refused(f"'context' must be acute, chronic or social (got '{str(value)[:40]}')")
    return found


def _interpret(body, ref):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object")
    sites, findings, aspen = (body.get(k) for k in ("sites", "findings", "aspen"))
    if not any(_present(v) for v in (sites, findings, aspen)):
        raise Refused(
            "Send at least one of: sites [{site, grade}], findings [{key | system + text}], aspen "
            "{context, energy_intake_pct, energy_intake_days, weight_loss_pct, weight_loss_days, "
            "body_fat, muscle_mass, fluid_accumulation, grip_strength_reduced}")
    nested = aspen.get("context") if isinstance(aspen, dict) else None
    context = _context(body.get("context") if body.get("context") is not None else nested)
    data = {"disclaimer": ref["meta"], "source": SOURCE}
    summary = {}
    if _present(sites):
        data["sites"] = _sites(ref, sites, summary)
    if _present(findings):
        data["findings"] = _findings(ref, findings)
    if _present(aspen) or context:
        if _present(aspen) and not isinstance(aspen, dict):
            raise Refused("'aspen' must be an object")
        if not context:
            raise Refused("Send 'context' (acute, chronic or social) to apply the Academy/ASPEN "
                          "characteristics")
        data["aspen"] = _aspen(ref, context, aspen if isinstance(aspen, dict) else {}, summary)
    data["next_step"] = (
        "Record findings as NCP nutrition assessment (physical findings domain) and use them with "
        "intake, anthropometry and biochemistry for the nutrition diagnosis (PES statement). "
        "Educational aid, not a diagnosis.")
    return data


def interpret(body, ref):
    """Site grades, observed findings and ASPEN characteristics."""
    try:
        return {"ok": True, "data": _plain(_interpret(body, ref))}
    except Refused as error:
        return {"ok": False, "error": str(error), "status": error.status}


def reference_catalog(ref):
    sections = {"meta": 1 if ref["meta"] else 0, "sites": len(ref["sites"]) + bool(ref["procedure"]),
                "aspen": len(ref["aspen"]), "systems": len(ref["systems"]),
                "findings": len(ref["findings"])}
    return {"condition": CONDITION, "rows": sum(sections.values()), "sections": sections,
            "disclaimer": ref["meta"],
            "note": "GET /nfpe/sites, /nfpe/findings, /nfpe/systems and /nfpe/aspen return the "
                    "rows. Rows live in clinical_reference_values and can be edited in Supabase.",
            "source": SOURCE}


def _pick(source, *keys):
    return {key: source[key] for key in keys if key in source}


def sites(ref, query):
    domain = str(query["domain"]).lower() if _present(query.get("domain")) else None
    if domain and domain not in ("fat", "muscle", "fluid"):
        return {"ok": False, "error": "'domain' must be fat, muscle or fluid"}
    found = [{"key": s["key"], **s["value"], "source": s["source"]}
             for s in ref["sites"] if not domain or s["value"].get("domain") == domain]
    return {"ok": True, "data": _plain({
        "count": len(found), "sites": found, "procedure": ref["procedure"],
        "grades": "well_nourished | mild_moderate | severe (normal, mild and moderate are "
                  "accepted as aliases)",
        "source": SOURCE,
    })}


def systems(ref, query):
    found = [{"system": s["key"], **_pick(s["value"], "label", "normal_findings")}
             for s in ref["systems"]]
    return {"ok": True, "data": _plain({
        "count": len(found), "systems": found, "source": SOURCE,
    })}


def findings(ref, query):
    system = str(query["system"]).lower() if _present(query.get("system")) else None
    if system and not any(s["key"] == system for s in ref["systems"]):
        known = ", ".join(s["key"] for s in ref["systems"])
        return {"ok": False, "error": f"Unknown system '{system[:40]}'. Systems: {known}"}
    words = _tokens(query["q"]) if _present(query.get("q")) else []
    cause = _norm(query["etiology"]) if _present(query.get("etiology")) else None

    def wanted(finding):
        value = finding["value"]
        if system and value.get("system") != system:
            return False
        text = _norm(f"{value.get('abnormal_finding')} {value.get('system_label')}")
        if not all(word in text for word in words):
            return False
        return not cause or any(cause in _norm(e) for e in value.get("nutrition_etiologies", []))

    found = [_public_finding(f) for f in ref["findings"] if wanted(f)]
    return {"ok": True, "data": _plain({
        "count": len(found), "findings": found,
        "filters": {"system": system, "q": query.get("q"), "etiology": query.get("etiology")},
        "caution": ref["meta"], "source": SOURCE,
    })}


def aspen(ref, query):
    context = None
    if _present(query.get("context")):
        context = CONTEXT_ALIAS.get(str(query["context"]).lower().strip())
        if not context:
            return {"ok": False, "error": "'context' must be acute, chronic or social "
                                          f"(got '{str(query['context'])[:40]}')"}
    out = {}
    for key, row in ref["aspen"].items():
        if key == "rule":
            continue
        value = row["value"]
        if context:
            contexts = value.get("contexts") or {}
            shown = {"contexts": _pick(contexts, context)}
        else:
            shown = _pick(value, "contexts")
        out[key] = {**_pick(value, "characteristic", "note"), **shown,
                    "source_note": row["notes"]}
    rule = ref["aspen"].get("rule")
    return {"ok": True, "data": _plain({
        "context": CONTEXTS[context] if context else "all", "characteristics": out,
        "rule": rule["value"] if rule else None, "source": SOURCE,
    })}


LISTS = {"sites": sites, "systems": systems, "findings": findings, "aspen": aspen}
