"""The 2020 edition of the NCP terminology: codes, malnutrition by its cause, and loading the terms."""

import os
import sys
from pathlib import Path

import psycopg
import pytest
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.auth import gate, keys, limits
from cnr_api.careplan import diagnosis, pes
from cnr_api.core.config import settings
from cnr_api.fhir import routes
from cnr_api.main import app
from cnr_api.ncp import terms
from cnr_api.research import diagnoses

ROOT = Path(__file__).parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import copy_database
import load_ncp_terms as loader

DATABASE = os.environ.get("TEST_DATABASE_URL")
client = TestClient(app)
HEAD = "code,term,class_name,class_definition,specify_required,use_with_caution,specify_options\n"
LINES = [f"{code},Made-up {word},Made-up class,,no,no," for code, word in loader.EXPECTED.items()
         if code != "NI-5.10.1"]
GOOD = HEAD + "\n".join([*LINES, "ni-5.10.1,Made-up  mineral,Made-up class,Words,YES,no,Iron; Zinc",
                         "NC-4.1.2.1,Made-up kind,Made-up class,,,yes,",
                         "NO-1.1,Made-up none,Other,,,,"])


@pytest.mark.parametrize("child, context, severe, code", [
    (False, "social", False, "NC-4.1.1.1"), (False, "social", True, "NC-4.1.1.2"),
    (False, "chronic", False, "NC-4.1.2.1"), (False, "chronic", True, "NC-4.1.2.2"),
    (False, "acute", False, "NC-4.1.3.1"), (False, "acute", True, "NC-4.1.3.2"),
    (True, "social", False, "NC-4.1.4.2"), (True, "social", True, "NC-4.1.4.3"),
    (True, "chronic", False, "NC-4.1.5.2"), (True, "acute", True, "NC-4.1.5.3"),
    (False, None, True, "NC-4.1"), (True, None, False, "NC-4.1")])
def test_malnutrition_is_named_by_its_cause_only_when_that_is_given(child, context, severe, code):
    found, term = diagnosis.malnutrition(child, context, severe)
    assert found == code and "alnutrition" in term
    assert code in diagnosis.ORDER
    assert context is None or term.startswith("Severe" if severe else "Moderate")


def test_malnutrition_comes_first_and_no_code_is_twice():
    first = [c for c in diagnosis.ORDER if c.startswith("NC-4.1")]
    assert list(diagnosis.ORDER[:len(first)]) == first
    assert len(set(diagnosis.ORDER)) == len(diagnosis.ORDER) == 20


def test_a_cause_given_for_malnutrition_explains_each_kind_of_it():
    given = pes.parse_etiologies([{"diagnosis": "nc-4.1", "text": "poor appetite",
                                   "status": "confirmed"}])["data"]
    assert pes.resolve_etiology("NC-4.1.2.2", given)["text"] == "poor appetite"
    assert pes.resolve_etiology("NC-3.1", given)["status"] == "not_established"


def test_a_code_of_the_2006_edition_says_what_it_is_now():
    says = "NI-52.1 is from the 2006 edition of the NCP terminology. In the 2020 edition it is NI-5.6.1."
    assert says in pes.parse_etiologies([{"diagnosis": "NI-52.1", "text": "x"}])["error"]
    assert says in pes.check_term("NI-52.1", None, {})["issue"]["message"]
    assert diagnoses.one({"code": "NI-52.1"}, {})["flags"][0]["message"] == says
    assert not set(pes.RENUMBERED) & set(pes.RENUMBERED.values())


def test_a_file_of_terms_is_read():
    rows, problems = loader.read(GOOD.splitlines())
    assert not problems
    by = {row[0]: dict(zip(loader.COLUMNS, row, strict=True)) for row in rows}
    assert by["NI-5.10.1"] == {
        "code": "NI-5.10.1", "term": "Made-up mineral", "domain": "intake", "domain_prefix": "NI",
        "class_number": "5.10", "class_name": "Made-up class", "class_definition": "Words",
        "parent_class_number": "5", "specify_required": True, "use_with_caution": False,
        "specify_options": ["Iron", "Zinc"], "edition": "2020"}
    assert by["NC-4.1.2.1"]["class_number"] == "4" and by["NC-4.1.2.1"]["use_with_caution"]
    assert by["NO-1.1"]["domain"] == "other"


@pytest.mark.parametrize("text, says", [
    ("code,term\n", "no column class_name"), (GOOD + "\nNC-4.1,Again malnutrition,X,,,,", "there twice"),
    (GOOD + "\nXX-1,a,b,,,,", "needs a code"), (GOOD + "\nNB-1.1,a,b,,maybe,,", "must be yes or no"),
    (GOOD.replace("NI-1.2,Made-up inadequate energy", "NI-1.2,Increased energy expenditure"),
     "NI-1.2 must be there, and say 'inadequate energy'. Is this the 2020 edition?")])
def test_a_wrong_file_is_refused(text, says):
    assert any(says in problem for problem in loader.read(text.splitlines())[1])


def test_the_database_copy_leaves_the_2006_terms_behind():
    assert "ncp_diagnosis_terms" in copy_database.LEFT


@pytest.mark.skipif(not DATABASE, reason="needs a database")
def test_the_terms_load_and_answer(monkeypatch):
    monkeypatch.setattr(settings, "database_url", DATABASE)
    asked = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "diagnosis", "part": [{"name": n, "valueString": v} for n, v in (
            ("problemCode", "NC-4.1.2.1"), ("etiology", "poor appetite"),
            ("signsSymptoms", "8% weight loss"))]}]}
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute((ROOT / "infra/sql/clinical_reference.sql").read_text("utf-8"))
        conn.execute("delete from public.ncp_diagnosis_terms")
        empty = client.post("/fhir/Condition/$diagnose", json=asked)
        assert empty.status_code == 503 and "no terms are loaded" in empty.text
        conn.execute("insert into public.ncp_diagnosis_terms (code, term, domain, domain_prefix, "
                     "class_number, class_name, edition) values ('NI-5.2', 'Made-up old', 'intake', "
                     "'NI', '5', 'x', '2006')")
        conn.execute((ROOT / "infra/sql/clinical_reference.sql").read_text("utf-8"))
        assert conn.execute("select count(*) from public.ncp_diagnosis_terms").fetchone() == (0,)
        for _ in range(2):
            loader.load(conn, loader.read(GOOD.splitlines())[0])
        said = client.post("/fhir/Condition/$diagnose", json=asked).json()
        coding = said["entry"][0]["resource"]["code"]["coding"][0]
        assert (coding["version"], coding["display"]) == ("2020", "Made-up kind")
        assert client.get("/fhir/CodeSystem/ncp-diagnosis").json()["count"] == 12
        conn.execute("delete from public.ncp_diagnosis_terms")


@pytest.mark.parametrize("path", ["/fhir/CodeSystem/ncp-diagnosis", "/fhir/CodeSystem/ncp%2Ddiagnosis",
                                  "/fhir/CodeSystem/ncp-diagnosis/", "//fhir/CodeSystem/ncp-diagnosis"])
def test_only_admins_read_the_whole_list(monkeypatch, path):
    """The terms are licensed. The list of its kinds, which is ours, stays open."""
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(routes, "load_diagnosis_terms", lambda: [
        {"code": "NC-4.1", "term": "Made-up secret", "domain": "clinical", "class_name": "x"}])
    callers = {"consumer": keys.Caller("app", "consumer", 4), "reviewer": keys.Caller("r", "reviewer", 5),
               "scoped": keys.Caller("s", "consumer", 6, scopes=[("*", "*")]),
               "admin": keys.Caller("a", "admin", 7), "root": keys.Caller("root", "admin", is_root=True)}
    monkeypatch.setattr(gate, "resolve", callers.get)
    for who in (None, "wrong", "consumer", "reviewer", "scoped"):
        said = client.get(path, headers={"Authorization": f"Bearer {who}"} if who else {})
        assert said.status_code in (401, 403, 404) and "Made-up" not in said.text, who
    if path == "/fhir/CodeSystem/ncp-diagnosis":
        assert said.status_code == 403 and "licensed" in said.json()["issue"][0]["diagnostics"]
        for who in ("admin", "root"):
            assert client.get(path, headers={"Authorization": f"Bearer {who}"}).json()["count"] == 1
    assert client.get("/fhir/CodeSystem/ncp-diagnosis-domain").status_code == 200


OTHER = ["code,term,class_name,parent_code,anduid,specify_required",
         *(f"{p}-9.{i}.1,Made-up {p} thing,Made-up class,,{10000 + i},no"
           for i, p in enumerate(loader.OTHER_PREFIXES, 1)),
         "FH-8.1.1.1,Made-up fiber intake,Fiber intake,,20001,yes",
         "FH-8.1.1.1(2),Made-up fiber choice,Fiber intake,FH-8.1.1.1,20002,",
         *(f"PD-7.1.{i},Made-up edema {i},Edema,,{30000 + i}," for i in range(1, 15))]


def test_a_file_of_the_other_terms_is_read():
    rows, problems = loader.read_other(OTHER)
    assert not problems
    assert ("FH-8.1.1.1(2)", "Made-up fiber choice", "Fiber intake", "FH-8.1.1.1", "20002", False,
            "2020") in rows
    assert set(loader.OTHER_PREFIXES) | set(loader.DOMAINS) == set(terms.DOMAINS)
    assert all(terms.CODE.fullmatch(row[0]) for row in rows)


@pytest.mark.parametrize("line, says", [
    ("NI-1.1,a,b,,20003,", "needs a code such as FH-1.1.1.1"), ("FH-8.2,a,b,,123,", "must be 5 digits"),
    ("FH-8.2,a,b,,20001,", "is there twice"), ("FH-8.1.1.1,a,b,,20003,", "is there twice"),
    ("FH-8.2,a,b,FH-8.3,20003,", "under FH-8.3, which is not in the file")])
def test_a_wrong_line_is_refused(line, says):
    assert any(says in problem for problem in loader.read_other([*OTHER, line])[1])
    assert "no term at all for AD" in loader.read_other(
        [x for x in OTHER if not x.startswith("AD")])[1][0]


@pytest.mark.parametrize("text, found", [
    ("Fibre intakes", ["fiber", "intake"]), ("oedema, anaemia", ["edema", "anemia"]),
    ("loss", ["loss"]), ("MUAC", ["mid", "upper", "arm", "circumference"]), ("(.*)", []), ("B6", ["b6"])])
def test_the_words_of_a_search(text, found):
    assert terms.words(text) == found


@pytest.mark.parametrize("path, status", [
    ("/ncp/search", 400), ("/ncp/search?q=a", 400), ("/ncp/search?q=" + "a" * 101, 400),
    ("/ncp/search?q=weight&step=screening", 400), ("/ncp/terms/weight", 400), ("/ncp/terms?prefix=XX", 400),
    ("/ncp/search?q=weight", 503)])
def test_what_a_search_refuses(monkeypatch, path, status):
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/nothing")
    assert client.get(path).status_code == status


def test_who_may_see_how_much(monkeypatch):
    """Everybody needs a key, and only an admin's gives every term."""
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/nothing")
    callers = {"consumer": keys.Caller("app", "consumer", 4), "reviewer": keys.Caller("r", "reviewer", 5),
               "admin": keys.Caller("a", "admin", 7)}
    monkeypatch.setattr(gate, "resolve", callers.get)
    monkeypatch.setattr(limits, "retry_after", lambda *_: None)
    monkeypatch.setattr(limits, "count_use", lambda *_: None)
    def asked(path, who=None):
        return client.get(path, headers={"Authorization": f"Bearer {who}"} if who else {}).status_code
    for path in ("/ncp/search?q=weight", "/ncp/terms/FH-1.1.1"):
        assert [asked(path), asked(path, "consumer")] == [401, 503]
    assert [asked("/ncp/terms", w) for w in (None, "consumer", "reviewer", "admin")] == [401, 401, 401, 503]


@pytest.mark.skipif(not DATABASE, reason="needs a database")
def test_terms_are_found(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_url", DATABASE)
    monkeypatch.setenv("DATABASE_URL", DATABASE)
    def ask(path, **params):
        return client.get(f"/ncp/{path}", params=params)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        for name in ("clinical_reference", "ncp_terms"):
            conn.execute((ROOT / f"infra/sql/{name}.sql").read_text("utf-8"))
        conn.execute("delete from public.ncp_diagnosis_terms; delete from public.ncp_terms")
        assert ask("search", q="fiber").status_code == 503
        first, second = tmp_path / "a.csv", tmp_path / "b.csv"
        first.write_text(GOOD)
        second.write_text("\n".join(OTHER) + "\nFH-1.1,a,b,,1,")
        monkeypatch.setattr(sys, "argv", ["x", str(first), str(second), "--load"])
        with pytest.raises(SystemExit, match="Nothing was changed"):
            loader.main()
        assert conn.execute("select count(*) from public.ncp_diagnosis_terms").fetchone() == (0,)
        second.write_text("\n".join(OTHER))
        for _ in range(2):
            loader.main()

        said = ask("search", q="fibre intake").json()
        assert said["count"] == 2 and not said["more"]
        assert said["data"][0] == {
            "code": "FH-8.1.1.1", "term": "Made-up fiber intake", "steps": ["assessment", "monitoring"],
            "domain": "Food and nutrition related history", "class": "Fiber intake", "specify_required": True}
        assert "anduid" not in said["data"][0]
        many = ask("search", q="oedema").json()
        assert many["count"] == 10 and many["more"] and "narrow" in many["message"]
        assert ask("search", q="edema", step="intervention").json()["count"] == 0
        assert ask("search", q="CH thing", step="monitoring").json()["count"] == 0
        assert ask("search", q="CH thing", step="assessment").json()["data"][0]["code"] == "CH-9.5.1"
        assert ask("search", q="nc-4.1").json()["data"][0]["steps"] == ["diagnosis"]
        one = ask("terms/FH-8.1.1.1(2)").json()["data"]
        assert (one["parent_code"], one["anduid"]) == ("FH-8.1.1.1", "20002")
        assert ask("terms/FH-1.1.1").status_code == 404
        assert "it is NI-5.6.1" in ask("terms/NI-52.1").json()["message"]
        every = [r["code"] for r in ask("terms").json()["data"]]
        assert len(every) == 12 + len(OTHER) - 1
        assert every.index("PD-7.1.2") < every.index("PD-7.1.10")
        assert {c[:2] for c in (r["code"] for r in ask("terms", prefix="fh").json()["data"])} == {"FH"}
        conn.execute("delete from public.ncp_diagnosis_terms; delete from public.ncp_terms")
