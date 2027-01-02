"""The tools against the old MCP server's own answers, and connecting an assistant."""

import asyncio
import base64
import hashlib
import json
import os
import re
import urllib.parse
from pathlib import Path

import psycopg
import pytest
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.accounts import store
from cnr_api.auth import gate, keys, limits
from cnr_api.core import batch
from cnr_api.core.config import settings
from cnr_api.main import app
from cnr_api.mcp import connect, server, tools
from cnr_api.mcp.local import criteria, estimates, growth, tables
from cnr_api.mcp.results import Refused, capped
from cnr_api.mcp.schema import Wrong, checked

HERE = Path(__file__).parent
CASES = [case for name in ("mcp_tools.json", "mcp_local_tools.json")
         for case in json.loads((HERE / "fixtures" / name).read_text("utf-8"))]
TABLES = json.loads((HERE / "fixtures" / "mcp_tables.json").read_text("utf-8"))  # made up
DRI = {name for name in tools.LIST if name.startswith("dri_") and name.endswith("_reference")}
SQL = HERE.parents[2] / "infra" / "sql"
DATABASE = os.environ.get("TEST_DATABASE_URL")
BACK = "https://claude.example/callback"
VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
client = TestClient(app, follow_redirects=False)


# ── the tools ───────────────────────────────────────────────────────────────

def same(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def replay(case, monkeypatch):
    """Runs the tool with the API's answers as they were, and checks what it asked."""
    left = list(case["calls"])

    async def call(request, method, path, query, body):
        asked = {"method": method, "path": path, "query": dict(urllib.parse.parse_qsl(query)),
                 "body": json.loads(body) if body else None}
        found = next((c for c in left if all(
            (urllib.parse.unquote(c[k]) if k == "path" else c[k]) == asked[k] for k in asked)), None)
        assert found, (asked, left)
        left.remove(found)
        said = found["said"]
        return found["status"], (said if isinstance(said, str) else json.dumps(said)).encode()

    monkeypatch.setattr(batch, "call", call)
    for module in (criteria, estimates, growth):
        monkeypatch.setattr(module, "table", TABLES.get)
    args = checked(case["args"], tools.LIST[case["tool"]]["inputSchema"])
    answer = asyncio.run(tools.run(case["tool"], tools.Api(None, "s-1"), args))
    assert not left
    return answer


# Those that answer otherwise than the old server did, on purpose, have tests of their own
CHANGED = {*DRI, "nutrition_status_classification"}


@pytest.mark.parametrize("name", sorted(set(tools.LIST) - CHANGED))
def test_a_tool_asks_and_answers_as_it_did(name, monkeypatch):
    cases = [c for c in CASES if c["tool"] == name]
    assert cases
    for case in cases:
        if case["text"].startswith("MCP error"):
            with pytest.raises(Wrong):
                checked(case["args"], tools.LIST[name]["inputSchema"])
            continue
        text, failed = replay(case, monkeypatch)
        assert failed is case["error"], (case["args"], text)
        was = re.sub(r'^Unexpected error in tool "\w+": ', "", case["text"])
        if name == "fhir_questionnaire":
            was = urllib.parse.unquote(was)
        assert same(text) == same(was), case["args"]


def call(name, **args):
    text, failed = asyncio.run(tools.run(name, tools.Api(None), args))
    return text if failed else json.loads(text)


def test_dietary_reference_intakes_come_from_our_own_table():
    """Not the old server's copy: its vitamin A was the vitamin C column, 90 for a man."""
    man = call("dri_fat_soluble_vitamin_reference", life_stage_search="males 19-30")
    assert [r["life_stage"] for r in man["data"]["results"]] == [
        "Males, 19\u201330 years", "Females, 19\u201330 years"]
    row = man["data"]["results"][0]
    assert (row["vitamin_a_ug"], row["vitamin_d_iu"], row["vitamin_k_ug"]) == (900, 600, 120)
    assert row["adequate_intakes"] == ["vitamin_k_ug"]
    for name in DRI:
        rows = call(name)["data"]["results"]
        assert len(rows) == 22
        assert all(v is not None for v in rows[7].values()), name
    infant = call("dri_macronutrient_reference", life_stage_search="0-6")["data"]["results"][0]
    assert infant["fibre_g"] is None and infant["fat_percent_of_energy"] is None
    assert call("dri_electrolyte_water_reference", life_stage_search="Lactation, 19-30")[
        "data"]["results"][0]["potassium_g"] == 2.8
    assert "Life stages: Infants" in call("dri_macronutrient_reference", life_stage_search="zz")


def test_a_printed_table_that_is_not_loaded_is_said(monkeypatch):
    def none(name):
        raise Refused("not loaded")

    for module in (criteria, estimates, growth):
        monkeypatch.setattr(module, "table", none)
    assert call("stature_from_ulna_length", sex="male", age_years=40, ulna_length_cm=25) == "not loaded"
    # A screen still goes on with what does not need the table
    child = call("under5_integrated_screen", sex="male", age_months=20, weight_kg=9, edema=True)["data"]
    assert child["anthropometry"]["weight_for_age"]["reason_unavailable"] == "not loaded"
    assert child["recommended_action"]["urgency"] == "urgent"
    woman = call("adult_integrated_screen", sex="female", age_years=40, muac_mm=180, weight_kg=40,
                 ulna_length_cm=25)["data"]
    assert woman["recommended_action"]["urgency"] == "urgent"
    assert woman["measurements"]["height_cm"] is None


def test_an_arm_at_the_cut_off_is_not_wasted():
    """As the CMAM 2017 table says. Only for pregnant women is the cut-off itself still wasted."""
    for group, limit in (("6_59_months", 12.5), ("5_9_years", 14.5), ("10_15_years", 18.5),
                         ("adult", 22), ("pregnant_lactating", 23.1)):
        words = [call("muac_cutoff_cmam_2017", age_group=group, muac_cm=cm)["data"]["classification"]
                 for cm in (limit, round(limit - 0.1, 1))]
        assert words == ["No wasting", "Moderate wasting"], group


ILL, WELL = {"has_inflammation_or_disease_process": True}, {"has_inflammation_or_disease_process": False}
CHRONIC, ACUTE = ({"inflammation_severity": s} for s in ("mild_to_moderate_chronic", "severe_acute"))
CALM = {"inflammation_severity": "none"}
LOST = {"weight_loss_percent": 8, "weight_loss_timeframe": "within_6_months"}
STEADY = {"weight_loss_percent": 0, "weight_loss_timeframe": "within_6_months"}
EATING = {"reduced_food_intake_or_assimilation": False}
HALF = {"inadequate_intake_percent_of_needs": 50, "inadequate_intake_days": 10}


def status(*parts, **more):
    return call("nutrition_status_classification", **{k: v for p in parts for k, v in p.items()}, **more)[
        "data"]


@pytest.mark.parametrize("args, expected, category", [
    # A disease, or inflammation, is not malnutrition by itself
    ([ILL], "well_nourished", "adequately_nourished"),
    ([ILL, CHRONIC], "well_nourished", "adequately_nourished"),
    ([ILL, ACUTE], "well_nourished", "adequately_nourished"),
    ([ILL, CHRONIC, EATING, STEADY, {"bmi": 23, "age_years": 50, "reduced_muscle_mass": False}],
     "well_nourished", "adequately_nourished"),
    # and neither is having none
    ([{}], "well_nourished", "adequately_nourished"),
    ([WELL], "well_nourished", "adequately_nourished"),
    ([CALM], "well_nourished", "adequately_nourished"),
    ([WELL, EATING, STEADY], "well_nourished", "adequately_nourished"),
    ([WELL, {"inadequate_intake_percent_of_needs": 100, "inadequate_intake_days": 30}],
     "well_nourished", "adequately_nourished"),
    # Risk, which is not a diagnosis
    ([ILL, HALF], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, CHRONIC, HALF], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, CHRONIC, {"no_nutrition_days": 9}], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, {"reduced_food_intake_or_assimilation": True}], "at_risk", "at_risk_for_malnutrition"),
    ([WELL, {"no_nutrition_days": 4}], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, {"at_nutritional_risk": True}], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, CHRONIC, {"weight_loss_percent": 12}], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, CHRONIC, {**LOST, "weight_loss_percent": 3}], "at_risk", "at_risk_for_malnutrition"),
    ([ILL, LOST], "at_risk", "at_risk_for_malnutrition"),  # inflammation is never assumed
    ([ILL, CALM, LOST], "at_risk", "at_risk_for_malnutrition"),
    # Diagnosed by GLIM
    ([ILL, CHRONIC, LOST], "disease_related_malnutrition", "chronic_disease_related_malnutrition"),
    ([ACUTE, LOST], "disease_related_malnutrition", "acute_disease_related_malnutrition"),
    ([ILL, LOST, HALF], "disease_related_malnutrition",
     "disease_related_malnutrition (severity unspecified)"),
    ([ILL, CALM, LOST, HALF], "disease_related_malnutrition",
     "disease_related_malnutrition (no inflammation)"),
    ([ILL, CHRONIC, {"reduced_muscle_mass": True}], "disease_related_malnutrition",
     "chronic_disease_related_malnutrition"),
    ([WELL, LOST, HALF], "starvation_related_malnutrition", "starvation_related_malnutrition"),
    ([LOST, HALF], "malnutrition_etiology_unspecified", "malnutrition (etiology unspecified)")])
def test_risk_disease_and_malnutrition_are_kept_apart(args, expected, category):
    said = status(*args)
    assert (said["status"], said["category"]) == (expected, category)
    assert said["glim"]["criteria_met"] is ("malnutrition" in expected)


@pytest.mark.parametrize("bmi, years, region, expected", [
    (17, 50, None, "disease_related_malnutrition"), (19.9, 69, None, "disease_related_malnutrition"),
    (20, 69, None, "well_nourished"), (21.9, 70, None, "disease_related_malnutrition"),
    (22, 70, None, "well_nourished"), (19, 50, "asia", "well_nourished"),
    (18.4, 50, "asia", "disease_related_malnutrition")])
def test_low_bmi_with_inflammation_goes_by_the_glim_cut_offs(bmi, years, region, expected):
    assert status(ILL, CHRONIC, bmi=bmi, age_years=years, bmi_region=region)["status"] == expected


def test_the_glim_limits_themselves_are_not_met():
    for percent, time, met in ((5, "within_6_months", False), (5.1, "within_6_months", True),
                               (10, "beyond_6_months", False), (10.1, "beyond_6_months", True)):
        said = status(CHRONIC, weight_loss_percent=percent, weight_loss_timeframe=time)
        assert said["glim"]["criteria_met"] is met, percent
    for percent, days, met in ((50, 7, False), (50, 8, True), (51, 8, False), (99, 14, False),
                               (99, 15, True)):
        said = status(WELL, LOST, inadequate_intake_percent_of_needs=percent, inadequate_intake_days=days)
        assert said["glim"]["criteria_met"] is met, (percent, days)


@pytest.mark.parametrize("percent, time, met, stage", [
    (4.9, "within_6_months", False, "not_graded_no_phenotypic_criterion_met"),
    (5, "within_6_months", False, "stage_1_moderate"), (5.1, "within_6_months", True, "stage_1_moderate"),
    (10, "beyond_6_months", False, "stage_1_moderate"),
    (10.1, "beyond_6_months", True, "stage_1_moderate"), (10.1, "within_6_months", True, "stage_2_severe")])
def test_glim_diagnoses_above_the_limit_and_grades_from_it(percent, time, met, stage):
    """Table 3 says more than 5% or 10%; Table 4 grades 5-10% and 10-20% as stage 1."""
    loss = {"weight_loss_percent": percent, "weight_loss_timeframe": time}
    said = call("glim_malnutrition_diagnosis", **loss, inflammation_or_disease_burden=True)["data"]
    assert said["meetsGlimCriteriaForMalnutrition"] is met
    assert said["phenotypicCriteria"][0]["met"] is met
    assert call("glim_malnutrition_severity", **loss)["data"]["severity"] == stage


def test_a_status_says_what_it_rests_on():
    said = status(ILL, HALF, no_nutrition_days=2)
    assert said["risk_factors"] == ["reduced_food_intake"]
    assert said["glim"]["etiologic_criteria_met"] == ["reduced_food_intake_or_assimilation"]
    assert said["glim"]["not_assessed"] == ["weight_loss", "low_bmi", "reduced_muscle_mass",
                                            "inflammation_or_disease_burden"]
    assert said["inadequate_intake_flags"] == [
        "No nutrition for 2 day(s)", "Intake <50% of estimated needs for 10 day(s)"]
    assert {"category", "basis", "inadequate_intake_flags", "note"} <= set(said)  # as it always had
    assert "phenotypic" in said["next_step"] and "alone is not malnutrition" in status(ILL)["basis"]
    full = status(ILL, CHRONIC, EATING, STEADY, bmi=23, age_years=50, reduced_muscle_mass=False)
    assert full["glim"]["not_assessed"] == []
    assert "age_years is needed" in call("nutrition_status_classification", bmi=16)
    assert "for adults" in call("nutrition_status_classification", bmi=15, age_years=9)


def test_the_whole_body_is_never_amputated():
    assert call("amputation_weight_adjustment_calculator", percent_amputation=100,
                current_weight_kg=60) == "percent_amputation must be less than 100."


@pytest.mark.skipif(not DATABASE, reason="needs a database")
def test_printed_tables_are_private_rows(monkeypatch):
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute((SQL / "clinical_reference.sql").read_text("utf-8"))
        conn.execute("delete from public.clinical_reference_values where condition = 'bedside_tools'")
        with pytest.raises(Refused, match="not loaded"):
            tables.table("oedema")
        conn.execute("insert into public.clinical_reference_values (condition, topic, item_key, value, "
                     "source) values ('bedside_tools', 'oedema', 'table', '{\"mild\": 2}', 'Made up')")
        assert tables.table("oedema") == {"mild": 2}
        conn.execute("delete from public.clinical_reference_values where condition = 'bedside_tools'")
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@localhost:1/none")
    with pytest.raises(Refused, match="cannot be read"):
        tables.table("oedema")


def test_every_tool_has_its_work_and_its_words():
    assert set(tools.LIST) == set(tools.HANDLERS)
    for name, tool in tools.LIST.items():
        assert tool["description"] and tool["inputSchema"]["type"] == "object", name
    words = json.dumps(tools.LIST)
    assert "Cloudflare" not in words and "CHAKUDYA_" not in words


def test_an_id_is_never_more_of_an_address():
    for name, args in (("get_food_details", {"food_id": "../admin/keys"}),
                       ("fhir_questionnaire", {"id": "a/b"}),
                       ("delete_food_log_entry", {"entry_id": "1/x", "user_id": "u"})):
        assert asyncio.run(tools.run(name, tools.Api(None), args)) == (
            f'"{next(iter(args.values()))}" is not an id.', True)


def test_arguments_are_checked_and_tidied():
    schema = {"type": "object", "required": ["kg"], "properties": {
        "kg": {"type": "number", "exclusiveMinimum": 0}, "n": {"type": "integer", "default": 5},
        "who": {"type": "array", "maxItems": 1, "items": {"type": "string", "minLength": 2}}}}
    assert checked({"kg": 5.0, "n": None, "odd": 1}, schema) == {"kg": 5, "n": 5}
    for wrong, says in (({}, "kg is required"), ({"kg": 0}, "kg must be more than 0"),
                        ({"kg": True}, "kg must be a number"), ({"kg": 1, "n": 1.5}, "an integer"),
                        ({"kg": 1, "who": ["a"]}, r"who\[0\] is too short"),
                        ({"kg": 1, "who": ["aa", "bb"]}, "too many"), ([], "an object"),
                        ({"kg": float("nan")}, "kg must be a number")):
        with pytest.raises(Wrong, match=says):
            checked(wrong, schema)


def test_a_long_answer_is_cut_and_says_so():
    rows = [{"n": n, "text": "x" * 50} for n in range(1000)]
    for data in (rows, {"total": 1000, "rows": rows}):
        text = capped(data, {"count": 1000})
        said = json.loads(text)
        assert len(text) <= 30_000 and said["truncated"]["total"] == 1000
        kept = said["data"] if data is rows else said["data"]["rows"]
        assert len(kept) == said["truncated"]["returned"] > 200
    assert json.loads(capped("y" * 40_000))["preview"]


# ── the messages ────────────────────────────────────────────────────────────

@pytest.fixture
def guarded(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(settings, "admin_api_key", "root-secret")
    monkeypatch.setattr(settings, "account_url", "https://example.org/account/")
    monkeypatch.setattr(limits, "retry_after", lambda bucket, limit: None)


ROOT = {"Authorization": "Bearer root-secret"}


def rpc(method, params=None, ident=1, headers=ROOT, query=""):
    return client.post(f"/mcp{query}", headers=headers, json={
        "jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}})


def test_without_a_key_an_assistant_learns_where_to_sign_in(guarded):
    refused = rpc("initialize", headers={"Host": "mcp.example.org", "X-Forwarded-Proto": "https"})
    assert refused.status_code == 401
    where = "https://mcp.example.org/.well-known/oauth-protected-resource"
    assert f'resource_metadata="{where}"' in refused.headers["WWW-Authenticate"]
    told = client.get("/.well-known/oauth-protected-resource", headers={
        "Host": "mcp.example.org", "X-Forwarded-Proto": "https"}).json()
    assert told["resource"] == "https://mcp.example.org/mcp"
    assert "resource_metadata" not in client.get("/foods").headers["WWW-Authenticate"]


def test_a_connection_begins_lists_and_ends(guarded):
    begun = rpc("initialize", {"protocolVersion": "2025-03-26"})
    result = begun.json()["result"]
    assert result["protocolVersion"] == "2025-03-26" and "tools" in result["capabilities"]
    assert len(begun.headers["Mcp-Session-Id"]) == 36
    assert rpc("initialize", {"protocolVersion": "1999"}).json()["result"][
        "protocolVersion"] == server.VERSIONS[0]
    assert rpc("notifications/initialized", ident=None).status_code == 202
    assert rpc("ping").json()["result"] == {}
    names = {t["name"] for t in rpc("tools/list").json()["result"]["tools"]}
    assert names == set(tools.LIST)
    burns = rpc("tools/list", query="?toolset=burns,%20Food").json()["result"]["tools"]
    assert {tools.LIST[t["name"]]["set"] for t in burns} == {"burns", "food"}
    assert set(burns[0]) == {"name", "title", "description", "inputSchema", "annotations"}
    assert "Valid: all, food" in rpc("tools/list", query="?toolset=fod").json()["error"]["message"]
    assert rpc("resources/list").json()["error"]["code"] == -32601
    assert client.get("/mcp", headers=ROOT).status_code == 405
    for body in (b"{", b"[]", b'[{"method": "ping"}]', b'{"id": 1, "result": {}}'):
        assert client.post("/mcp", content=body, headers=ROOT).status_code == 400


def test_a_tool_is_called_with_the_callers_own_key(guarded):
    """Through the whole API: a calculator, a refusal of it, and wrong arguments."""
    def call(name, args, **more):
        return rpc("tools/call", {"name": name, "arguments": args}, **more).json()["result"]

    done = call("pediatric_fluid_requirements", {"weight_kg": 8})
    assert "isError" not in done and "800" in done["content"][0]["text"]
    wrong = call("pediatric_fluid_requirements", {"weight_kg": "8"})
    assert wrong["isError"] and "weight_kg must be a number" in wrong["content"][0]["text"]
    assert rpc("tools/call", {"name": "nope"}).json()["error"]["message"] == "Unknown tool: nope"


def test_tools_for_admins_are_hidden_from_others(guarded, monkeypatch):
    monkeypatch.setattr(gate, "resolve", lambda token: keys.Caller("app", "consumer", 4))
    monkeypatch.setattr(limits, "count_use", lambda key: None)
    names = {t["name"] for t in rpc("tools/list").json()["result"]["tools"]}
    assert set(tools.LIST) - names == {
        "ingest_document", "list_pending_packaged_foods", "memory_consolidate",
        "fhir_ncp_diagnosis_codes"}
    assert "error" in rpc("tools/call", {"name": "ingest_document", "arguments": {}}).json()


# ── connecting ──────────────────────────────────────────────────────────────

class Valkey(dict):
    def set(self, key, value, ex):
        assert ex == 60
        self[key] = value

    def getdel(self, key):
        return self.pop(key, None)


@pytest.fixture
def person(guarded, monkeypatch):
    """Somebody who is signed in. Gives their session token."""
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    monkeypatch.setattr(limits, "count_use", lambda key: None)
    held = Valkey()
    monkeypatch.setattr(limits, "client", lambda: held)
    monkeypatch.setattr(limits, "usage", lambda key: {"today": 0, "last_7_days": 0})
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists api_keys, cnr_sessions, cnr_email_links, cnr_login_codes, "
                     "cnr_users cascade")
        for name in ("api_keys", "accounts"):
            conn.execute((SQL / f"{name}.sql").read_text("utf-8"))
        user = conn.execute("insert into cnr_users (email, confirmed_at) values ('me@example.org', "
                            "now()) returning id").fetchone()[0]
        made = store.new_session(conn, user)
        yield made if isinstance(made, str) else made[0]


def register(*back, name="Claude"):
    return client.post("/connect/register", json={"redirect_uris": list(back), "client_name": name})


def ask(ident, back=BACK, **more):
    return client.get("/connect/authorize", params={
        "client_id": ident, "redirect_uri": back, "response_type": "code", "state": "s&1",
        "code_challenge": CHALLENGE, "code_challenge_method": "S256"} | more)


def query(address):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(address).query))


def trade(code, ident, **more):
    return client.post("/connect/token", data={
        "grant_type": "authorization_code", "code": code, "client_id": ident, "redirect_uri": BACK,
        "code_verifier": VERIFIER} | more)


def test_somebody_allows_an_assistant_and_can_remove_it(person):
    ident = register(BACK, name="Claude <b>").json()["client_id"]
    sent = ask(ident)
    assert sent.status_code == 302 and sent.headers["Location"].startswith(
        "https://example.org/account/?connect=")
    request = query(sent.headers["Location"])["connect"]
    shown = client.post("/connect/ask", json={"request": request}).json()["data"]
    assert shown == {"name": "Claude b", "goes_to": "claude.example"}

    mine = {"Authorization": f"Bearer {person}"}
    body = {"request": request, "allow": True}
    assert client.post("/connect/answer", json=body).status_code == 401
    assert client.post("/connect/answer", json=body, headers=ROOT).status_code == 401
    back = query(client.post("/connect/answer", json=body, headers=mine).json()["data"]["to"])
    assert back["state"] == "s&1" and back["iss"] == "http://testserver"

    other = register(BACK).json()["client_id"] + "x"
    assert trade(back["code"], other).json()["error"] == "invalid_grant"
    assert trade(back["code"], ident).json()["error"] == "invalid_grant"  # a try uses it up
    back = query(client.post("/connect/answer", json=body, headers=mine).json()["data"]["to"])
    got = trade(back["code"], ident).json()
    assert got["token_type"] == "Bearer"
    assert trade(back["code"], ident).status_code == 400

    its = {"Authorization": f"Bearer {got['access_token']}"}
    assert rpc("tools/list", headers=its).status_code == 200
    assert client.get("/admin/overview", headers=its).status_code == 401
    kept = client.get("/developer/keys", headers=mine).json()["data"]
    assert [(k["label"], k["connected"]) for k in kept] == [("Claude b", True)]
    for n in range(3):  # a connected app does not use up the keys they can make
        made = client.post("/developer/keys", json={"label": f"k{n}"}, headers=mine)
        assert made.status_code == 200
    client.delete(f"/developer/keys/{kept[0]['id']}", headers=mine)
    assert rpc("tools/list", headers=its).status_code == 401


def test_a_refusal_goes_back_without_a_code(person):
    request = query(ask(register(BACK).json()["client_id"]).headers["Location"])["connect"]
    for allow in (False, None, "true"):
        said = client.post("/connect/answer", json={"request": request, "allow": allow},
                           headers={"Authorization": f"Bearer {person}"}).json()
        assert query(said["data"]["to"]) == {"error": "access_denied", "state": "s&1",
                                             "iss": "http://testserver"}


@pytest.mark.parametrize("more", [
    {"code_verifier": "w" * 50}, {"code_verifier": ""}, {"redirect_uri": "https://evil.example"},
    {"client_id": "made-up"}])
def test_a_stolen_code_is_worth_nothing(more, person):
    ident = register(BACK).json()["client_id"]
    request = query(ask(ident).headers["Location"])["connect"]
    said = client.post("/connect/answer", json={"request": request, "allow": True},
                       headers={"Authorization": f"Bearer {person}"}).json()
    assert trade(query(said["data"]["to"])["code"], ident, **more).status_code == 400


def test_there_is_an_end_to_how_many_apps(person, monkeypatch):
    monkeypatch.setattr(connect, "MOST_APPS", 0)
    request = query(ask(register(BACK).json()["client_id"]).headers["Location"])["connect"]
    said = client.post("/connect/answer", json={"request": request, "allow": True},
                       headers={"Authorization": f"Bearer {person}"})
    assert said.status_code == 409


def test_nobody_is_sent_to_an_address_that_was_not_registered(guarded):
    ident = register(BACK, "http://localhost:3000/cb").json()["client_id"]
    for wrong in ("https://evil.example/callback", BACK + "/x", BACK + "?x=1", ""):
        assert ask(ident, wrong).status_code == 400
    assert ask(ident + "0").status_code == ask("").status_code == 400
    assert ask(ident, "http://localhost:49152/cb").status_code == 302  # its port changes
    assert ask(ident, "http://localhost:49152/other").status_code == 400
    for more in ({"code_challenge_method": "plain"}, {"code_challenge": "short"},
                 {"response_type": "token"}):
        back = ask(ident, **more).headers["Location"]
        assert back.startswith(BACK) and "error" in query(back)


@pytest.mark.parametrize(("address", "right"), [
    (BACK, True), ("http://127.0.0.1:5/x", True), ("cursor://app/oauth", True),
    ("http://example.org/x", False), ("javascript://x/%0aalert(1)", False),
    ("JavaScript://x", False), ("data://x", False), ("https://a@evil.example", False),
    ("https://x/#frag", False), ("https:/x", False), ("https://x y", False), ("//x", False),
    ("https://x\\@evil", False), ("https://x:port/", False), (None, False), ("", False)])
def test_where_an_app_may_send_people(address, right, guarded):
    assert register(address).status_code == (201 if right else 400)


def test_what_we_signed_cannot_be_changed_or_used_for_something_else(guarded, monkeypatch):
    ident = register(BACK).json()["client_id"]
    assert connect.opened("client", ident)["name"] == "Claude"
    assert connect.opened("ask", ident) is None
    assert connect.opened("client", "A" + ident[1:]) is None
    old = connect.signed("ask", {"until": 1})
    assert connect.opened("ask", old) is None
    for odd in (None, "", ".", "a.b", 5, "é.é"):
        assert connect.opened("ask", odd) is None
    assert client.post("/connect/ask", json={"request": old}).status_code == 400
    monkeypatch.setattr(settings, "admin_api_key", "")
    assert connect.opened("client", ident) is None
    assert register(BACK).status_code == 503
