"""NCP codes in the care plan, $intervene, $monitor and Goal/$evaluate. Every term here is made up."""

import itertools
import json
import re
from pathlib import Path

import psycopg
import pytest
from edition import without_codes
from fastapi.testclient import TestClient

from cnr_api.careplan import intervention as planned_texts
from cnr_api.careplan import ncst
from cnr_api.careplan import routes as plan_routes
from cnr_api.careplan.build import build_care_plan
from cnr_api.careplan.request import parse_care_plan_request
from cnr_api.fhir import intervention, monitoring, ncp_codes, routes
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.fhir.observations import ITEMS
from cnr_api.main import app
from cnr_api.ncp import mapping, terms

HERE = Path(__file__).parent
CASES = {c["name"]: c for c in json.loads((HERE / "fixtures" / "careplan_build.json").read_text())}
TERMS = {c: {"code": c, "term": f"Term of {c}"} for c in mapping.every_code()}
ALL = {**TERMS, **{c: {"code": c, "term": f"Term of {c}"} for c in (
    "ND-1.1", "ND-2.1.3", "E-1.2", "C-2.1", "RC-1.5", "RC-1.4", "CH-1.1.1")}}
BASE, NOW = "https://example.test", "2026-01-01T00:00:00.000Z"
SYSTEM = f"{BASE}/fhir/CodeSystem/ncp-terminology"
client = TestClient(app)


def plan(name, other=TERMS):
    case = CASES[name]
    said = {**(case.get("terminology") or {}), **({"other": other} if other else {})}
    return build_care_plan(parse_care_plan_request(case["body"])["data"], case.get("parts"), said,
                           case["now"])


def codes(item):
    return [x["code"] for x in item.get("ncp", [])]


@pytest.mark.parametrize("name", CASES)
def test_codes_are_added_and_nothing_else_changes(name):
    bare, coded = plan(name, None), plan(name)
    assert "ncp" not in json.dumps(bare["adime"]["intervention"]["goals"])
    assert without_codes(coded) == bare
    summary = coded["adime"]["ncp_coding"]
    found = re.findall(r'"term": "Term of ([^"]+)"', json.dumps(coded))
    assert summary["coded"] and len(found) >= summary["coded"] and set(found) <= set(TERMS)


def test_an_adults_plan():
    a = plan("adult_hiv")["adime"]
    assert {x["item"]: x["code"] for x in a["assessment"]["ncp"]}["biochemical.outside_range[0]"] == "BD-1.2.7"
    rows = {r["indicator"]: codes(r) for r in a["monitoring_evaluation"]["indicators"]}
    assert rows["Potassium, phosphate, magnesium"] == ["BD-1.2.7", "BD-1.2.11", "BD-1.2.8"]
    assert rows["Appetite rating (good, fair, poor)"] == []
    assert codes(a["intervention"]["prescription"]) == ["NP-1.1"]
    assert "monitoring: Appetite rating (good, fair, poor)" in a["ncp_coding"]["without_code"]
    gaps = plan("pregnant_nfpe")["adime"]["intervention"]
    assert codes(next(g for g in gaps["goals"] if g["indicator"] == "Micronutrient intake")) == [
        "FH-1.6.2.1(3)"]
    assert codes(next(s for s in gaps["strategies"] if s["text"].startswith("Food-first"))) == [
        "ND-1.2.11.3.1"]


@pytest.mark.parametrize("months, wanted", [(23, "AD-1.1.6.12"), (24, "AD-1.1.6.16")])
def test_length_below_two_years_and_height_after(months, wanted):
    case = json.loads(json.dumps(CASES["child_sam"]))
    case["body"]["patient"].pop("age_years", None)
    case["body"]["patient"]["age_months"] = months
    made = build_care_plan(parse_care_plan_request(case["body"])["data"], case["parts"],
                           {"edition": "2020", "error": "x", "other": TERMS}, case["now"])
    row = next(r for r in made["adime"]["monitoring_evaluation"]["indicators"]
               if r["indicator"].startswith("Weight-for-length"))
    assert codes(row) == [wanted]


def test_the_words_that_the_codes_hang_on_are_still_written():
    """If a text in the plan is reworded, its code would be lost without a sound."""
    folder = Path(planned_texts.__file__).parent
    source = "".join((folder / f"{n}.py").read_text("utf-8") for n in ("intervention", "ncst", "monitoring"))
    source = re.sub(r'"\s*\n\s*f?"', "", source)
    from cnr_api.careplan import coding
    for start in [s for s, _ in mapping.PLANNED] + [s for s, _ in coding.INDICATORS] + list(coding.GOALS):
        assert start in source, start


def planned_foods():
    """{text: entries} for each thing that the plan can write about a food that is given or enriched."""
    written = {}
    for name in CASES:
        for item in plan(name)["adime"]["intervention"]["strategies"]:
            written[item["text"]] = item.get("ncp", [])
    for classification, maternal in itertools.product(("severe_undernutrition", "moderate_undernutrition"),
                                                      (True, False)):
        strategies = []
        ncst.add_intervention(
            {"patient": {"sex": "male", "ageYears": 30}, "provided": {"intentional": True}},
            {"classification": classification, "maternal": maternal, "reasons": []}, False, [], strategies,
            [], planned_texts._add)
        for item in strategies:
            written.setdefault(item["text"], [{"code": c, "for": mapping.meant(item["text"])}
                                              for c in mapping.planned(item["text"])])
    return written


def test_a_packaged_food_is_commercial_and_a_home_enriched_one_is_modified():
    foods = planned_foods()
    given = {t: e for t, e in foods.items() if re.search(r"RUTF|likuni phala|RUSF", t)
             and not t.startswith(("Refeeding risk", "Manage severe"))}
    home = {t: e for t, e in foods.items() if t.startswith("Fortify nsima")}
    assert len(given) >= 4 and len(home) == 1
    for text, entries in given.items():
        assert [e["code"] for e in entries] == ["ND-3.1.2"], text
        assert re.search("RUTF|packaged", entries[0]["for"]), text
    for text, entries in home.items():
        assert [e["code"] for e in entries] == ["ND-3.1.4"], text
        assert "home-cooked" in entries[0]["for"]


def test_the_packet_and_the_meal_are_told_apart():
    for start, codes in mapping.PLANNED:
        assert not {mapping.COMMERCIAL_FOOD, mapping.MODIFIED_FOOD} <= set(codes), start
        if {mapping.COMMERCIAL_FOOD, mapping.MODIFIED_FOOD} & set(codes):
            assert mapping.meant(start), f"{start}: say what exactly the code is for"
    assert set(mapping.MEANT) <= {start for start, _ in mapping.PLANNED}
    assert "not the porridge made from it" in mapping.meant("Supplementary food: 300 g likuni phala (CSB+)")


def test_a_choice_between_a_drink_and_a_food_has_no_code():
    assert mapping.planned("Add oral nutritional supplements or a locally available fortified blended food") == ()


def test_every_code_is_one_and_urea_is_not_taken_for_bun():
    assert all(terms.CODE.fullmatch(c) for c in mapping.every_code())
    assert set(mapping.MEASUREMENTS) <= set(ITEMS)
    assert mapping.lab("Urea") is None and mapping.lab("Hb") == mapping.lab("haemoglobin") == "BD-1.10.1"
    assert mapping.symptom("Diarrhoea ") == "PD-1.1.5.11" and mapping.symptom("tired") is None


def test_a_plan_says_when_the_terms_could_not_be_read(monkeypatch):
    def fail():
        raise psycopg.OperationalError

    monkeypatch.setattr(plan_routes, "database", fail)
    said = plan_routes.load_terminology()
    case = CASES["healthy"]
    made = build_care_plan(parse_care_plan_request(case["body"])["data"], case["parts"], said, case["now"])
    assert made["adime"]["ncp_coding"] == {
        "edition": "2020", "status": "not_available", "reason": "the NCP terms could not be read"}


# ── FHIR ─────────────────────────────────────────────────────────────────────

def part(name, **values):
    return {"name": name, "part": [{"name": k, "valueString" if isinstance(v, str) else "valueQuantity": v}
                                   for k, one in values.items()
                                   for v in (one if isinstance(one, list) else [one])]}


def body(*parts):
    return {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"}, {"name": "encounter", "valueString": "Encounter/1"},
        *parts]}


def run(function, sent, known=ALL):
    count = itertools.count()
    try:
        return function(sent, BASE, NOW, new_uuid=lambda: f"u{next(count)}", terms=known)
    except Refused as error:
        return getattr(error, "outcome", None) or outcome(error.message)


def kg(value):
    return {"value": value, "unit": "kg", "code": "kg"}


GOAL = part("goal", description="Reach 50 kg", measure="Weight", measureCode="ad-1.1.2", direction="increase",
            baseline=kg(45), target=kg(50), dueDate="2026-03-01")


def resources(bundle, kind):
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == kind]


def problems(answer):
    assert answer["resourceType"] == "OperationOutcome", answer
    return " ".join(i["diagnostics"] for i in answer["issue"])


def test_an_intervention_carries_its_codes():
    made = run(intervention.intervene, body(
        GOAL, part("nutritionOrder", kind="enteral-formula", baseFormulaType="Polymeric", ncpCode="ND-2.1.3"),
        part("education", topic="Fortification", ncpCode=["E-1.2", "E-2.2", "e-1.2"]),
        part("referral", to="HIV clinic", reason="Screening", ncpCode="RC-1.5"),
        part("counseling", topic="No code")))
    term = resources(made, "Goal")[0]["target"][0]["measure"]
    assert term == {"text": "Weight", "coding": [
        {"system": SYSTEM, "version": "2020", "code": "AD-1.1.2", "display": "Term of AD-1.1.2"}]}
    assert resources(made, "NutritionOrder")[0]["extension"] == [{
        "url": f"{BASE}/fhir/StructureDefinition/ncp-intervention", "valueCodeableConcept": {"coding": [
            {"system": SYSTEM, "version": "2020", "code": "ND-2.1.3", "display": "Term of ND-2.1.3"}]}}]
    requests = {r["code"]["text"]: [c["code"] for c in r["code"].get("coding", [])]
                for r in resources(made, "ServiceRequest")}
    assert requests == {"Fortification": ["E-1.2", "E-2.2"], "No code": [], "Referral to HIV clinic": ["RC-1.5"]}


@pytest.mark.parametrize("sent, says", [
    (part("education", topic="x", ncpCode="C-2.1"), "education[0].ncpCode: C-2.1 does not belong here"),
    (part("education", topic="x", ncpCode="fortify"), '"fortify" is not an NCP code. One looks like E-1.1.'),
    (part("education", topic="x", ncpCode="E-9.9"), "E-9.9 is not in the 2020 edition"),
    (part("goal", description="x", measure="x", measureCode="CH-1.1.1"), "CH-1.1.1 does not belong here"),
    (part("goal", description="x", measure="x", measureCode="NI-52.1"), "In the 2020 edition it is NI-5.6.1"),
    (part("goal", description="x", measureCode="AD-1.1.2"), "measureCode needs 'measure'")])
def test_a_wrong_code_is_refused(sent, says):
    assert says in problems(run(intervention.intervene, body(sent)))


def test_a_callers_own_codes_are_left_alone():
    for extra, system in (({"measureCode": "weight"}, f"{BASE}/fhir/CodeSystem/ncp-indicator"),
                          ({"measureCode": "AD-1.1.2", "measureSystem": "urn:mine"}, "urn:mine")):
        sent = body(part("goal", description="x", measure="Weight", **extra))
        assert ncp_codes.sent(sent) == set()
        coding = resources(run(intervention.intervene, sent, None), "Goal")[0]["target"][0]["measure"]["coding"]
        assert coding == [{"system": system, "code": extra["measureCode"], "display": "Weight"}]


def test_a_visit_finds_the_weight_for_a_coded_goal():
    made = run(intervention.intervene, body(GOAL))
    visit = run(monitoring.monitor, body(
        {"name": "resource", "resource": made}, part("observation", code="weight", value=kg(47.5))), None)
    goal = resources(visit, "Goal")[0]
    assert goal["achievementStatus"]["coding"][0]["code"] == "improving"
    assert goal["target"][0]["measure"]["coding"][0]["display"] == "Term of AD-1.1.2"


@pytest.mark.parametrize("function", [monitoring.monitor, monitoring.evaluate_goals])
def test_a_goal_of_the_visit_has_its_code_checked(function):
    values = {"description": "Reach 50 kg", "direction": "increase", "current": kg(48), "target": kg(50),
              "measure": "Weight"}
    made = run(function, body(part("goal", **values, measureCode="AD-1.1.2")))
    assert resources(made, "Observation")[0]["code"] == {"text": "Weight", "coding": [
        {"system": SYSTEM, "version": "2020", "code": "AD-1.1.2", "display": "Term of AD-1.1.2"}]}
    assert "does not belong here" in problems(run(function, body(part("goal", **values, measureCode="E-1.2"))))


def test_the_endpoints_look_the_codes_up(monkeypatch):
    asked = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def cursor(self, **_):
            return self

    def known(cursor, wanted):
        asked.append(set(wanted))
        return {c: ALL[c] for c in wanted if c in ALL} if loaded else {}

    monkeypatch.setattr(routes, "database", Cursor)
    monkeypatch.setattr(routes.ncp_terms, "get", known)
    monkeypatch.setattr(routes.ncp_terms, "loaded", lambda cursor: loaded)
    sent = body(part("education", topic="Fortification", ncpCode="E-1.2"))
    loaded = True
    answer = client.post("/fhir/CarePlan/$intervene", json=sent)
    assert answer.status_code == 200 and asked == [{"E-1.2"}]
    checked = client.post("/fhir/$validate", json={"resourceType": "Parameters", "parameter": [
        {"name": "resource", "resource": answer.json()}]})
    assert checked.status_code == 200
    assert not {"error", "fatal"} & {i["severity"] for i in checked.json()["issue"]}
    loaded = False
    for path in ("CarePlan/$intervene", "CarePlan/$monitor", "Goal/$evaluate"):
        refused = client.post(f"/fhir/{path}", json=body(part("goal", measureCode="AD-1.1.2")))
        assert refused.status_code == 503 and "not loaded" in refused.text
    assert client.post("/fhir/CarePlan/$intervene", json=body(
        part("education", topic="No codes"))).status_code == 200
    assert client.get("/fhir/CodeSystem/ncp-terminology").json()["content"] == "not-present"
    assert client.get("/fhir/StructureDefinition/ncp-intervention").status_code == 200


def test_the_document_for_the_dietitian_has_every_code():
    text = (HERE.parents[2] / "docs" / "ncp-codes.md").read_text("utf-8")
    assert not [c for c in mapping.every_code() if not re.search(rf"{re.escape(c)}(?![\d.(])", text)]
