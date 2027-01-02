"""The Nutrition Care Process terminology (2020 edition): what a code belongs to, and finding terms.

The terms are the Academy's, under a licence. They are only in the database: the diagnoses in
ncp_diagnosis_terms and all the others in ncp_terms.
"""

import re

ASSESS, MONITOR = ("assessment", "monitoring"), ("monitoring",)
DIAGNOSE, INTERVENE = ("diagnosis",), ("intervention",)
# What a code starts with -> (the steps of the process that use it, its name). Client history is for
# assessment and never for monitoring
DOMAINS = {
    "FH": (ASSESS, "Food and nutrition related history"), "AD": (ASSESS, "Anthropometric measurements"),
    "BD": (ASSESS, "Biochemical data, medical tests and procedures"),
    "PD": (ASSESS, "Nutrition-focused physical findings"), "CH": (("assessment",), "Client history"),
    "AT": (ASSESS, "Assessment, monitoring and evaluation tools"), "CS": (ASSESS, "Comparative standards"),
    "NI": (DIAGNOSE, "Intake"), "NC": (DIAGNOSE, "Clinical"),
    "NB": (DIAGNOSE, "Behavioral-environmental"), "NO": (DIAGNOSE, "Other"),
    "EY": (DIAGNOSE, "Etiology category"),
    "CG": (INTERVENE, "Intervention goals"), "NP": (INTERVENE, "Nutrition prescription"),
    "ND": (INTERVENE, "Food and nutrient delivery"), "E": (INTERVENE, "Nutrition education"),
    "C": (INTERVENE, "Nutrition counseling"), "RC": (INTERVENE, "Coordination of nutrition care"),
    "P": (INTERVENE, "Population based nutrition action"), "EV": (MONITOR, "Progress evaluation"),
}
STEPS = ("assessment", "diagnosis", "intervention", "monitoring")
DIAGNOSES = ("NI", "NC", "NB", "NO")
# FH-1.6.1.1(3) is the third choice under FH-1.6.1.1, where the book prints only the (3)
CODE = re.compile(rf"({'|'.join(sorted(DOMAINS, key=len, reverse=True))})"
                  r"-\d{1,2}(?:\.\d{1,3}){1,7}(?:\(\d{1,2}\))?", re.ASCII)
MOST = 10
# The terms are spelled the American way, and in full
SPELLED = (("fibre", "fiber"), ("oedema", "edema"), ("anaemia", "anemia"), ("diarrhoea", "diarrhea"),
           ("haemo", "hemo"), ("haema", "hema"), ("oesoph", "esoph"), ("paediatric", "pediatric"),
           ("counselling", "counseling"), ("behaviour", "behavior"), ("colour", "color"),
           ("odour", "odor"), ("dyspnoea", "dyspnea"), ("glycaem", "glycem"), ("litre", "liter"),
           ("muac", "mid upper arm circumference"), ("foetal", "fetal"), ("amenorrhoea", "amenorrhea"), ("tumour", "tumor"))
EVERY = """(select code, term, class_name, specify_required, null as parent_code, null as anduid, edition
            from ncp_diagnosis_terms union all
            select code, term, class_name, specify_required, parent_code, anduid, edition
            from ncp_terms) as t"""


def prefix(code):
    return code.split("-", 1)[0]


def american(text):
    """Small letters, and the spelling that the terms have."""
    text = text.lower()
    for british, there in SPELLED:
        text = text.replace(british, there)
    return text


def words(text):
    """The words to look for, each of which a term must have the start of."""
    found = re.findall(r"[^\W_]+", american(text))
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in found]


def shown(row):
    """A row for the answer, with the step and the domain that its code says."""
    steps, domain = DOMAINS[prefix(row["code"])]
    return {"code": row["code"], "term": row["term"], "steps": list(steps), "domain": domain,
            "class": row["class_name"], "specify_required": row["specify_required"]}


def find(cursor, text, step=None):
    """At most MOST + 1 rows: the last only says that there are more."""
    allowed = [p for p, (steps, _) in DOMAINS.items() if step is None or step in steps]
    if CODE.fullmatch(text.upper()):
        cursor.execute(f"select * from {EVERY} where code = %s and split_part(code, '-', 1) = any(%s)",
                       (text.upper(), allowed))
        return cursor.fetchall()
    wanted = words(text)
    starts = [rf"\m{w}" for w in wanted]
    cursor.execute(
        f"select * from {EVERY} where (term || ' ' || class_name) ~* all(%(starts)s) "
        "and split_part(code, '-', 1) = any(%(allowed)s) "
        "order by lower(term) = lower(%(text)s) desc, term ~* all(%(starts)s) desc, length(term), code "
        "limit %(most)s",
        {"starts": starts, "allowed": allowed, "text": " ".join(text.split()), "most": MOST + 1})
    return cursor.fetchall()


def loaded(cursor):
    """Whether both lists are there."""
    cursor.execute("select exists (select from ncp_diagnosis_terms) and exists (select from ncp_terms) as ok")
    return cursor.fetchone()["ok"]


def get(cursor, codes):
    """{code: row} of those that exist."""
    cursor.execute(f"select * from {EVERY} where code = any(%s)", (list(codes),))
    return {row["code"]: row for row in cursor.fetchall()}


def listed(cursor, start=None):
    """Every term, or those whose code starts with one prefix. Only for admins."""
    cursor.execute(f"select * from {EVERY} where %(p)s::text is null or split_part(code, '-', 1) = %(p)s",
                   {"p": start})
    return sorted(cursor.fetchall(), key=lambda row: (
        list(DOMAINS).index(prefix(row["code"])), [int(n) for n in re.findall(r"\d+", row["code"])]))
