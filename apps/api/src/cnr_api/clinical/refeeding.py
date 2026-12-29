"""ASPEN refeeding syndrome classification. A straight port of the old refeedingNutrition.js.

The logic is here; every cut-off, band, dose and text is read from the
clinical_reference_values table (condition 'refeeding').
"""

from cnr_api.clinical.energy import js, num, present, round_to, whole
from cnr_api.clinical.muac import InputError

RANK = {"none": 0, "mild": 1, "moderate": 2, "significant": 3}
LEVELS3 = ("none", "moderate", "significant")
LEVELS4 = ("none", "mild", "moderate", "significant")


class ReferenceError_(Exception):
    """The reference rows are missing or unreadable."""


class Reference:
    def __init__(self, rows):
        if not rows:
            raise ReferenceError_(
                "clinical_reference_values has no refeeding rows. Run "
                "sql/040_add_refeeding_reference_values.sql in Supabase to seed them.")
        self.topics = {}
        for row in sorted(rows, key=lambda r: float(r.get("sort_order") or 0)):
            self.topics.setdefault(row["topic"], []).append(row)

    def value(self, topic, key):
        for row in self.topics.get(topic, []):
            if row["item_key"] == key:
                return row["value"]
        raise ReferenceError_(
            f"Reference value refeeding/{topic}/{key} is missing from clinical_reference_values. "
            "Run sql/040_add_refeeding_reference_values.sql in Supabase (or restore the row).")

    def ladder(self, topic, x, field="level", otherwise="none"):
        rows = self.topics.get(topic)
        if not rows:
            raise ReferenceError_(f"refeeding/{topic} has no rows in clinical_reference_values.")
        for row in rows:
            low, high = row.get("band_min"), row.get("band_max")
            if low is not None and not (x >= float(low) if row.get("min_inclusive") is not False
                                        else x > float(low)):
                continue
            if high is not None and not (x <= float(high) if row.get("max_inclusive") is True
                                         else x < float(high)):
                continue
            return row["value"][field]
        return otherwise

    def text(self, key, x, **extra):
        out = self.value("criteria_basis", key)["text"]
        out = out.replace("{x}", js(x), 1)
        for name, replacement in extra.items():
            out = out.replace("{" + name + "}", str(replacement))
        return out

    def lines(self, key):
        return self.value("guidance_text", key)["lines"]

    def finish(self, data):
        return data | {"disclaimer": self.value("meta", "disclaimer")["text"],
                       "citation": self.value("citation", "aspen")["text"]}


def read_numbers(body, spec):
    """spec: {name: {min, above, required}}. Returns {name: float or None}."""
    if not isinstance(body, dict):
        raise InputError("Send a JSON object")
    values = {}
    for key, rules in spec.items():
        if not present(body.get(key)):
            if rules.get("required"):
                raise InputError(f"'{key}' is required")
            values[key] = None
            continue
        value = num(body[key])
        if not abs(value) < float("inf"):
            raise InputError(f"'{key}' must be a number")
        if "above" in rules and value <= rules["above"]:
            raise InputError(f"'{key}' must be greater than {rules['above']}")
        if "min" in rules and value < rules["min"]:
            raise InputError(f"'{key}' must be at least {rules['min']}")
        values[key] = value
    return values


def read_enum(body, key, allowed):
    if not present(body.get(key)):
        return None
    value = str(body[key]).lower()
    if value not in allowed:
        raise InputError(f"'{key}' must be one of: {', '.join(allowed)}")
    return value


def read_bool(value):
    if isinstance(value, str):
        return value in ("true", "1", "yes")
    return isinstance(value, (bool, int, float)) and value == 1


def overall(criteria, rule, with_mild=False):
    significant = sum(c["level"] == "significant" for c in criteria)
    moderate = sum(RANK.get(c["level"], 0) >= RANK["moderate"] for c in criteria)
    if significant >= rule["significant_min"]:
        return "significant"
    if moderate >= rule["moderate_min"]:
        return "moderate"
    if with_mild and sum(c["level"] != "none" for c in criteria) >= rule["mild_min"]:
        return "mild"
    return "not_at_risk_by_these_criteria"


def risk_adult(body, ref):
    values = read_numbers(body, {"bmi": {"above": 0}, "weight_loss_percent": {}})
    fields = {"weight_loss_timeframe": ("1_month", "3_months", "6_months")}
    fields |= dict.fromkeys(("caloric_intake_level", "prefeeding_electrolyte_abnormality_level",
                             "subcutaneous_fat_loss", "muscle_mass_loss",
                             "comorbidity_severity"), LEVELS3)
    chosen = {key: read_enum(body, key, allowed) for key, allowed in fields.items()}
    bmi, loss = values["bmi"], values["weight_loss_percent"]
    timeframe = chosen["weight_loss_timeframe"]
    if (loss is None) != (timeframe is None):
        raise InputError("'weight_loss_percent' and 'weight_loss_timeframe' must be sent together")
    criteria = []
    if bmi is not None:
        criteria.append({"criterion": "bmi", "level": ref.ladder("adult_bmi", bmi),
                         "basis": ref.text("adult_bmi", bmi)})
    if loss is not None:
        rule = ref.value("adult_weight_loss", timeframe)
        limit = rule["min_percent"]
        hit = loss > limit if rule["comparison"] == "gt" else loss >= limit
        basis = ref.text("adult_weight_loss", loss, timeframe=timeframe.replace("_", " "))
        criteria.append({"criterion": "weight_loss", "level": rule["level"] if hit else "none",
                         "basis": basis})
    for criterion, field, key in (
        ("caloric_intake", "caloric_intake_level", "adult_caloric_intake"),
        ("prefeeding_electrolyte_abnormality", "prefeeding_electrolyte_abnormality_level",
         "adult_electrolytes"),
        ("subcutaneous_fat_loss", "subcutaneous_fat_loss", "adult_fat_loss"),
        ("muscle_mass_loss", "muscle_mass_loss", "adult_muscle_loss"),
        ("comorbidity_severity", "comorbidity_severity", "adult_comorbidity"),
    ):
        if chosen[field]:
            criteria.append({"criterion": criterion, "level": chosen[field],
                             "basis": ref.text(key, "")})
    if not criteria:
        raise InputError("Provide at least one criterion.")
    rule = ref.value("rules", "adult")
    return ref.finish({"population": rule["population"], "criteria": criteria,
                       "overallRisk": overall(criteria, rule), "rule": rule["text"]})


def risk_pediatric(body, ref):
    values = read_numbers(body, {"z_score_change_from_baseline": {},
                                 "weight_gain_percent_of_expected": {},
                                 "low_intake_days": {"min": 0}, "muac_z_score": {}})
    chosen = {
        key: read_enum(body, key, LEVELS3 if key == "muscle_mass_loss" else LEVELS4)
        for key in ("prefeeding_electrolyte_abnormality_level", "comorbidity_severity",
                    "subcutaneous_fat_loss", "muscle_mass_loss")
    }
    criteria = []

    def add(criterion, level, basis):
        criteria.append({"criterion": criterion, "level": level, "basis": basis})

    for key, criterion, topic, text in (
        ("z_score_change_from_baseline", "z_score_change", "ped_z_score_change",
         "ped_z_score_change"),
        ("weight_gain_percent_of_expected", "weight_gain_vs_expected", "ped_weight_gain_pct",
         "ped_weight_gain"),
        ("low_intake_days", "low_intake_duration", "ped_low_intake_days", "ped_low_intake"),
    ):
        if values[key] is not None:
            add(criterion, ref.ladder(topic, values[key]), ref.text(text, values[key]))
    if chosen["prefeeding_electrolyte_abnormality_level"]:
        add("prefeeding_electrolyte_abnormality",
            chosen["prefeeding_electrolyte_abnormality_level"], ref.text("ped_electrolytes", ""))
    if chosen["comorbidity_severity"]:
        add("comorbidity_severity", chosen["comorbidity_severity"],
            ref.text("ped_comorbidity", ""))
    arm = values["muac_z_score"]
    for criterion, short in (("subcutaneous_fat_loss", "fat"), ("muscle_mass_loss", "muscle")):
        if chosen[criterion]:
            add(criterion, chosen[criterion], ref.text(f"ped_{short}_loss_direct", ""))
        elif arm is not None:
            add(criterion, ref.ladder(f"ped_muac_{short}", arm),
                ref.text(f"ped_{short}_loss_muac", arm))
    if not criteria:
        raise InputError("Provide at least one criterion.")
    rule = ref.value("rules", "pediatric")
    data = {"population": rule["population"], "criteria": criteria,
            "overallRisk": overall(criteria, rule, with_mild=True), "rule": rule["text"]}
    if "note" in rule:
        data["note"] = rule["note"]
    return ref.finish(data)


ELEMENTS = ("phosphorus", "potassium", "magnesium")


def severity(body, ref):
    spec = {}
    for element in ELEMENTS:
        spec[f"{element}_baseline"] = {"above": 0}
        spec[f"{element}_current"] = {"above": 0}
        spec[f"{element}_percent_decrease"] = {}
    values = read_numbers(body, spec)

    def flag(key):
        return read_bool(body[key]) if present(body.get(key)) else None

    organ = flag("organ_dysfunction_from_electrolyte_decrease")
    thiamin = flag("thiamin_deficiency")
    within5 = flag("within_5_days_of_refeeding")
    found = []
    for element in ELEMENTS:
        percent = values[f"{element}_percent_decrease"]
        before, now = values[f"{element}_baseline"], values[f"{element}_current"]
        if percent is None and before is not None and now is not None:
            percent = (before - now) / before * 100
        if percent is None:
            continue
        percent = round_to(percent, 2)
        found.append({"electrolyte": element, "percentDecrease": percent,
                      "classification": ref.ladder("severity_electrolyte_decrease", percent,
                                                   "classification", "normal_or_increased")})
    if not found and organ is None and thiamin is None:
        raise InputError("Provide at least one electrolyte's baseline+current (or "
                         "percent_decrease), or organ_dysfunction_from_electrolyte_decrease, or "
                         "thiamin_deficiency.")
    order = ("normal_or_increased", "mild", "moderate", "severe")
    worst = max((x["classification"] for x in found), key=order.index,
                default="normal_or_increased")
    reasons = []
    if worst != "normal_or_increased":
        reasons.append(f"electrolyte decrease ({worst})")
    if organ:
        worst = "severe"
        reasons.append("organ dysfunction from electrolyte decrease")
    if thiamin:
        worst = "severe"
        reasons.append("thiamin deficiency")
    definition = ref.value("severity_rules", "definition")
    data = {
        "electrolytes": found,
        "organDysfunctionFromElectrolyteDecrease": organ,
        "thiaminDeficiency": thiamin,
        "severityClassification": worst,
        "severityBasis": reasons or ["no qualifying decrease/finding provided"],
        "meetsAspenRsDefinition": worst != "normal_or_increased" and within5 is not False,
    }
    if within5 is not True:
        data["note"] = definition["note_timing_unspecified" if within5 is None
                                  else "note_timing_false"]
    return ref.finish(data)


def initiation(body, ref):
    if not isinstance(body, dict):
        raise InputError("'population' is required (adult or pediatric)")
    population = read_enum(body, "population", ("adult", "pediatric"))
    if not population:
        raise InputError("'population' is required (adult or pediatric)")
    weight = read_numbers(body, {"weight_kg": {"required": True, "above": 0}})["weight_kg"]
    at_risk = read_bool(body["at_risk_for_rs"]) if present(body.get("at_risk_for_rs")) else None
    low = body.get("prefeeding_electrolytes_severely_low")
    severely_low = present(low) and read_bool(low)
    kind = "standard" if at_risk is False else "at_risk"
    electrolytes = [*ref.lines("electrolytes_before"), *ref.lines(f"electrolytes_monitor_{kind}"),
                    *ref.lines("electrolytes_after")]
    monitoring = [*ref.lines(f"monitoring_vitals_{kind}"), *ref.lines("monitoring_common")]
    delay = {"delayInitiationNote": ref.lines("delay_initiation")[0]} if severely_low else {}

    if population == "adult":
        c = ref.value("initiation_adult", "calories")
        low_kcal, high_kcal = c["kcal_per_kg_low"], c["kcal_per_kg_high"]
        return ref.finish({
            "population": c["population"],
            "initialCalories": {
                "rangeKcalPerKgPerDay": [low_kcal, high_kcal],
                "rangeTotalKcalFirst24h": [whole(weight * low_kcal), whole(weight * high_kcal)],
                "alternativeAbsoluteDextroseGramsFirst24h": [c["dextrose_g_low"],
                                                             c["dextrose_g_high"]],
                "note": c["dextrose_note"],
            },
            "advancement": c["advancement"],
            "fluidSodiumProteinRestriction": c["fluid_sodium_protein_restriction"],
            "electrolytes": electrolytes,
            "thiamin": ref.lines("thiamin_adult"),
            "monitoring": monitoring,
            **delay,
        })

    c = ref.value("initiation_pediatric", "nutrition")
    t = ref.value("initiation_pediatric", "thiamin_dose")

    def grams(rate):
        return round_to(rate * weight * 1440 / 1000, 1)

    dose = round_to(min(max(t["mg_per_kg"] * weight, t["min_mg"]), t["max_mg"]), 1)
    return ref.finish({
        "population": c["population"],
        "initialNutrition": {
            "maxPercentOfGoal": [c["max_percent_of_goal_low"], c["max_percent_of_goal_high"]],
            "glucoseInfusionRateMgKgMin": {
                "start": [c["gir_start_low"], c["gir_start_high"]],
                "advanceDailyBy": [c["gir_advance_low"], c["gir_advance_high"]],
                "max": [c["gir_max_low"], c["gir_max_high"]],
            },
            "derivedDextroseGramsPerDay": {
                "atStartGir": [grams(c["gir_start_low"]), grams(c["gir_start_high"])],
                "atMaxGir": [grams(c["gir_max_low"]), grams(c["gir_max_high"])],
                "note": c["derived_note"],
            },
            "note": c["note"],
        },
        "fluidSodiumProteinRestriction": c["fluid_sodium_protein_restriction"],
        "electrolytes": electrolytes,
        "thiamin": [line.replace("{dose_mg}", js(dose), 1)
                    for line in ref.lines("thiamin_pediatric")],
        "monitoring": [*monitoring, *ref.lines("monitoring_pediatric_extra")],
        **delay,
    })


CALCULATORS = {
    "risk-adult": risk_adult,
    "risk-pediatric": risk_pediatric,
    "severity": severity,
    "initiation": initiation,
}


def reference_catalog(ref, section):
    """The section names with row counts, or one section's rows."""
    topics = sorted(ref.topics)
    if section:
        if section not in ref.topics:
            raise InputError(f"Unknown section '{section}'. Sections: {', '.join(topics)}")
        columns = ("item_key", "band_min", "band_max", "min_inclusive", "max_inclusive", "value",
                   "unit", "source", "notes")
        return {"section": section,
                "rows": [{name: row.get(name) for name in columns} for row in ref.topics[section]]}
    return {"condition": "refeeding", "sections": topics,
            "note": "GET /refeeding/reference?section=<name> returns the rows of one section. Rows "
                    "live in clinical_reference_values and can be edited in Supabase.",
            "counts": {name: len(ref.topics[name]) for name in topics}}
