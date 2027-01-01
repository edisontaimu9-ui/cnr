"""Values worked out from other values, only when every input is present."""

import math

from cnr_api.careplan.classify import adult_bmi_class, weight_loss_significance
from cnr_api.clinical import muac
from cnr_api.fhir.assessment import evaluate_glim
from cnr_api.research import variables as v
from cnr_api.research.cells import is_number

GLIM_INPUTS = ("muscle-mass-reduction", "inflammation-status", "malabsorption",
               "intake-percent-of-requirement", "intake-reduction-duration",
               "malnutrition-screen-positive")
MACROS = (("protein-intake-g", "protein-percent-energy", 4),
          ("fat-intake-g", "fat-percent-energy", 9),
          ("carbohydrate-intake-g", "carbohydrate-percent-energy", 4))
ATWATER = ("Atwater general factors (protein 4, fat 9, carbohydrate 4 kcal/g); alcohol and fibre "
           "are not counted")


def _round(value, places):
    factor = 10 ** places
    return math.floor(value * factor + 0.5) / factor


def derive(vals, dates, opts):
    derived, flags = {}, []

    def put(name, value, **extra):
        derived[name] = {"value": value, **extra}

    def note(name, code, message, info=True):
        flags.append({"variable": name, "code": code, "message": message,
                      **({"severity": "info"} if info else {})})

    age = vals.get("age-years")
    born = dates.get("date-of-birth")
    if not is_number(age) and born:
        used = next((n for n in ("assessment-date", "admission-date", "index-date")
                     if n in dates), None)
        if used:
            years = (dates[used] - born).days / 365.2425
            if not 0 <= years <= 120:
                note("age-years", "age_from_dates_implausible",
                     "Age worked out from date of birth is outside 0 to 120 years.", info=False)
            else:
                age = years
                put("age-years", _round(years, 2), unit="y",
                    derived_from=["date-of-birth", used])
    if is_number(age):
        adult = age >= 18
    else:
        adult = {"adult": True, "paediatric": False}.get(opts["population"])

    w, h, bmi = vals.get("weight"), vals.get("height"), vals.get("bmi")
    if is_number(w) and is_number(h) and h != 0:
        calc = w / (h / 100) ** 2
        if not is_number(bmi):
            bmi = calc
            put("bmi", _round(calc, 2), unit="kg/m²", derived_from=["weight", "height"])
        elif abs(calc - bmi) > 0.5:
            note("bmi", "bmi_mismatch", f"Supplied BMI {v.text_of(_round(bmi, 1))} differs from "
                 f"weight and height ({v.text_of(_round(calc, 1))}).", info=False)
    if is_number(bmi):
        if vals.get("pregnant") is True:
            note("bmi-category", "not_applicable_pregnancy",
                 "WHO adult BMI classes do not apply in pregnancy; no category was assigned.")
        elif adult is False:
            note("bmi-category", "needs_growth_reference", "Under 18 years: BMI classes need an "
                 "age- and sex-specific growth reference. Use GET /growth/assess (WHO BMI-for-age "
                 "z-scores). No category was assigned.")
        elif adult is True:
            put("bmi-category", adult_bmi_class(bmi)["code"], system="WHO adult BMI classes")
        else:
            note("bmi-category", "age_needed", "Age is needed to choose between adult BMI classes "
                 "and a child growth reference. Send age, or set 'population' to adult or "
                 "paediatric.")
    waist = vals.get("waist")
    if is_number(waist) and is_number(h) and h != 0 and not is_number(vals.get("waist-to-height-ratio")):
        put("waist-to-height-ratio", _round(waist / h, 3), unit="ratio",
            derived_from=["waist", "height"])

    pct, previous = vals.get("weight-change-percent"), vals.get("weight-previous")
    if not is_number(pct) and is_number(previous) and is_number(w) and previous > 0:
        pct = (previous - w) / previous * 100
        put("weight-change-percent", _round(pct, 2), unit="%", note="positive = loss",
            derived_from=["weight-previous", "weight"])
    interval = vals.get("weight-change-interval")
    if is_number(pct) and is_number(interval):
        found = weight_loss_significance(pct, interval)
        if found:
            put("weight-loss-significance", found["level"], interval=found["interval"])

    arm = vals.get("muac")
    if is_number(arm) and is_number(age):
        months = math.floor(age * 12)
        scheme = opts.get("muac_scheme") or "impow"
        if months < 6:
            note("muac-status", "muac_under_6_months",
                 "Fixed MUAC cut-offs start at 6 months; no status was assigned.")
        elif scheme == "cmam" and months > 59:
            note("muac-status", "cmam_scheme_age",
                 "The CMAM MUAC scheme covers 6 to 59 months only; no status was assigned.")
        else:
            c = muac.classify(months, arm, scheme)
            put("muac-status", c["status"], scheme=c["scheme"], age_group=c["age_group"],
                cutoffs_cm=c["cutoffs_cm"])

    energy = vals.get("energy-intake-kcal")
    if is_number(energy) and energy > 0:
        for source, name, factor in MACROS:
            if is_number(vals.get(source)):
                put(name, _round(vals[source] * factor * 100 / energy, 1), unit="% energy",
                    note=ATWATER, derived_from=[source, "energy-intake-kcal"])
    if is_number(w) and w > 0:
        protein = vals.get("protein-intake-g")
        if is_number(protein):
            put("protein-intake-g-per-kg", _round(protein / w, 2), unit="g/kg/d",
                derived_from=["protein-intake-g", "weight"])
        if is_number(energy):
            put("energy-intake-kcal-per-kg", _round(energy / w, 1), unit="kcal/kg/d",
                derived_from=["energy-intake-kcal", "weight"])

    if any(name in vals for name in GLIM_INPUTS):
        if adult is False:
            note("glim-status", "glim_adult_only",
                 "GLIM criteria are for adults; no status was assigned under 18 years.")
        elif vals.get("malnutrition-screen-positive") is False:
            put("glim-status", "screen-negative", note="GLIM applies after a positive screen")
        else:
            g = evaluate_glim(
                bmi=bmi, age=age, bmi_set=opts["glim_bmi_cutoffs"], loss=pct,
                loss_days=interval, muscle=vals.get("muscle-mass-reduction"),
                inflammation=vals.get("inflammation-status"),
                intake=vals.get("intake-percent-of-requirement"),
                intake_days=vals.get("intake-reduction-duration"),
                malabsorption=vals.get("malabsorption"))
            if g["diagnosed"]:
                status = f"malnutrition-{g['severity']}"
            else:
                status = "insufficient-data" if g["not_assessed"] else "criteria-not-met"
            put("glim-status", status, phenotypic=g["phenotypic"], etiologic=g["etiologic"],
                not_assessed=g["not_assessed"], bmi_cutoffs=opts["glim_bmi_cutoffs"])

    _outcomes(vals, dates, opts, put, note)
    return derived, flags


def _outcomes(vals, dates, opts, put, note):
    admitted, discharged = dates.get("admission-date"), dates.get("discharge-date")
    if not is_number(vals.get("length-of-stay")) and admitted and discharged:
        days = (discharged - admitted).days
        if days < 0:
            note("length-of-stay", "discharge_before_admission",
                 "Discharge date is before the admission date.", info=False)
        else:
            put("length-of-stay", days, unit="d",
                derived_from=["admission-date", "discharge-date"],
                note="calendar days; same-day discharge = 0")
    start = dates.get("index-date") or admitted
    death, last = dates.get("death-date"), dates.get("last-followup-date")
    if not start or not (death or last or opts["has_death"] or opts["has_follow_up"]):
        return
    for window in (28, 90):
        value, reason = None, None
        if death:
            days = (death - start).days
            if days < 0:
                note(f"mortality-{window}d", "death_before_index",
                     "Death date is before the index date.", info=False)
                continue
            value = days <= window
        elif last and (last - start).days >= window:
            value = False
        elif opts["assume_alive"]:
            value, reason = False, "assumed_alive_no_death_date"
        else:
            reason = ("follow_up_shorter_than_window" if last
                      else "no_death_date_and_no_follow_up_date")
        put(f"mortality-{window}d", value, index=start.isoformat(),
            **({"reason": reason} if reason else {}))
