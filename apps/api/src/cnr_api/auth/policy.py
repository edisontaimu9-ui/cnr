"""Who may call each route and how often, ported from routePolicy, classifyFhirRoute and
decideAccess (chakudya-api). Pure. Routes not yet ported are listed too, so each one keeps
its protection when it arrives. tests/fixtures/auth_policy.json holds the old API's answers.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    auth: str  # "key", "admin", "login" or "secret"
    limit: int  # requests per minute
    role: str = "admin"  # the least role that passes an "admin" route


def _key(limit):
    return Policy("key", limit)


def _admin(limit, role="admin"):
    return Policy("admin", limit, role)


FHIR_OPERATIONS = frozenset(["Observation/$evaluate-growth", "Observation/$screen", "Observation/$assess-nutrition", "Condition/$diagnose", "CarePlan/$intervene", "CarePlan/$monitor", "Goal/$evaluate", "Bundle/$nutrition-assessment", "Bundle/$ncp-document", "Bundle/$validate-document", "Bundle/$care-context", "QuestionnaireResponse/$validate", "ConceptMap/$translate", "$validate/"])
FHIR_READ_OPERATIONS = frozenset(("QuestionnaireResponse/$validate", "Bundle/$validate-document",
                                  "$validate/", "ConceptMap/$translate"))
CONFORMANCE = frozenset(("CodeSystem", "OperationDefinition", "StructureDefinition",
                         "ConceptMap", "Questionnaire"))
BULK = frozenset(["foods", "exchange", "renal", "formulas", "drug-interactions", "glycaemic-index", "bmi-for-age", "hc-velocity", "length-velocity", "weight-velocity", "muac-for-age", "length-height-for-age", "weight-for-age", "weight-for-length-height", "bmi-for-age-under-5", "hc-for-age", "fenton-preterm", "activity-energy"])
ADMIN_AREAS = frozenset(("keys", "overview", "activity", "monitoring", "usage",
                         "health-history", "summary", "feedback", "contributions",
                         "food-changes",
                         "routes"))
# The NCP terms are the Academy's, under a licence. Each answer names the ones it uses, but only
# admins may read the whole list.
LICENSED = ("CodeSystem", "ncp-diagnosis")
# What the website's pages may send to /p without a key: requests per minute for one visitor, and
# for all of them together, so that nobody can use up the AI providers' limits from outside.
WEBSITE = {("POST", "rag/ask"): (15, 45), ("POST", "memory/write"): (15, 45),
           ("POST", "feedback"): (20, 120), ("GET", "numbers"): (30, 600),
           ("GET", "support"): (30, 600), ("POST", "support/pay"): (5, 30),
           ("POST", "support/check"): (20, 120),
           ("GET", "foods/lookup"): (20, 120), ("POST", "packaged/submit"): (10, 60),
           ("POST", "packaged/scan"): (5, 20), ("GET", "foods"): (20, 120),
           ("GET", "foods/compare"): (20, 120), ("POST", "meals/analyze"): (15, 60)}
# Of these, the ones that are the API's own route and need nothing more.
FORWARDED = frozenset((("GET", "foods"), ("GET", "foods/lookup"), ("GET", "foods/compare"),
                       ("POST", "meals/analyze")))


def _rows(text):
    """"METHOD resource param limit" lines, one route or a comma list of params each."""
    table = {}
    for line in text.strip().splitlines():
        method, resource, params, limit = line.split()
        for param in params.split(","):
            table[method, resource, "" if param == "-" else param] = _key(int(limit))
    return table


ROUTES = _rows("""
GET foods lookup 20
GET foods search,by-category,local-categories,baby-foods,autocomplete 60
GET foods categories,substitutes 30
GET foods compare 20
GET growth assess 60
POST energy requirements,food-energy 100
GET energy factors 100
POST dietary-assessment - 10
GET dietary-assessment reference 100
POST care-plan adime 30
GET care-plan reference 30
POST meal-plan generate 60
GET meal-plan reference 60
POST research harmonise 30
POST export dataset 20
POST malnutrition analyse 20
POST data-quality audit 20
POST epidemiology analyse 30
POST longitudinal analyse 60
POST longitudinal cohort 20
GET fenton-preterm chart 60
POST packaged submit 10
POST packaged scan 5
POST rag retrieve,- 20
POST rag ask 15
POST memory write,recall 30
GET memory recall 30
POST recipes calculate 15
POST meals analyze 15
POST ingredients parse 20
GET drug-interactions search 30
GET ncp search 30
""")
# Calculators at the common limit: (POST names, GET names).
for _resource, _posts, _gets in (
    ("pregnancy", "gestational-age weight-gain plan assess", "reference"),
    ("paediatric", "energy protein fluid preterm growth-velocity catch-up enteral-feeds plan",
     "reference"),
    ("research", "convert", "variables reference"),
    ("export", "verify", "reference"),
    ("malnutrition", "", "reference"),
    ("data-quality", "", "reference"),
    ("epidemiology", "counts", "reference"),
    ("longitudinal", "", "reference"),
    ("micronutrients", "assess", "requirements reference"),
    ("enteral-nutrition", "calculate", "reference"),
    ("nfpe", "interpret", "sites systems findings aspen reference"),
    ("biochemistry", "interpret", "lookup analytes reference"),
    ("carb-counting", "carbohydrate-content insulin-dose",
     "foods handy-measures insulin-types dose-adjustment reference"),
    ("stress-factors", "harris-benedict fever", "conditions adjustments reference"),
    ("refeeding", "risk-adult risk-pediatric severity initiation", "reference"),
    ("burns", "", "reference"),
    ("critical-care", ("protein-by-stress npe-nitrogen-ratio nitrogen-balance carbohydrate "
     "propofol-fat electrolytes potassium-deficit fluid"), "fat cho-fat-ratio reference"),
    ("renal-nutrition", "stage requirements labs adequacy plan food-plan",
     "reference emergency-diet"),
    ("diabetes", ("status glucose-targets carb-plan carb-count exchange-plan glycemic-load "
     "insulin hypoglycemia exercise plan"), "reference"),
    ("weight-management", "assess loss-plan gain-plan progress diet-pattern",
     "reference bariatric"),
    ("sports", "energy macros fuel-timing hydration body-composition supplement-dose plan",
     "reference"),
    ("activity-energy", "calculate", ""),
    ("fenton-preterm", "profile growth velocity", "references"),
):
    for _method, _names in (("POST", _posts), ("GET", _gets)):
        for _name in _names.split():
            ROUTES[_method, _resource, _name] = _key(100)
BURN_POSTS = ["fluid-resuscitation", "energy", "protein", "nitrogen-balance", "micronutrients", "glycemic-targets", "maintenance-fluid", "indirect-calorimetry", "pediatric-equations", "pharmacology"]
for _name in BURN_POSTS:
    ROUTES["POST", "burns", _name] = _key(100)


def route_policy(resource, method, param="", action=""):
    if resource == "pediatric":
        resource = "paediatric"
    if resource == "auth":
        # New: sign-in routes, open to people without an API key.
        return Policy("login", 10 if method == "POST" else 30)
    if resource == "developer":
        return Policy("login", 10 if method == "POST" else 30)
    if resource == "mcp":
        return _key(60)
    if resource in ("connect", ".well-known"):
        # Connecting an assistant. Each of these looks at what was signed or who signed in
        return Policy("login", 30)
    if resource == "batch" and method == "POST":
        return _key(10)
    if resource in ("favorites", "history", "log"):
        return _key(30 if method != "GET" else 100)
    if resource == "openmrs":
        return _admin(20)
    if resource == "surveillance":
        if (method, param) in (("POST", "records"), ("GET", "reference")):
            return _key(60)
        return _admin(30)
    if resource == "admin" and param in ADMIN_AREAS:
        return _admin(30)
    if resource in BULK and param == "bulk" and method == "POST":
        return _admin(10)
    if resource == "health" and method == "GET":
        return _key(20)
    if (resource == "foods" and method == "GET" and param != "lookup"
            and "convert" in (param, action)):
        return _key(30)
    if resource == "measures" and method == "GET":
        return _key(100)
    if (method, resource, param) in ROUTES:
        return ROUTES[method, resource, param]
    if resource == "ncp" and param == "terms":
        return _key(60) if action else _admin(60)  # one term, or every term
    if resource == "fhir":
        if (param, action) == LICENSED:
            return _admin(60)
        if (method == "GET" and (param in ("metadata", "Questionnaire", "AuditEvent")
                                 or (action and param in CONFORMANCE))):
            return _key(100)
        if method == "POST" and f"{param}/{action}" in FHIR_OPERATIONS:
            return _key(100)
    if resource == "packaged":
        if param == "pending" and method == "GET":
            return _admin(60, "reviewer")
        if action in ("approve", "reject") and method == "POST":
            return _admin(60, "reviewer")
    if resource == "rag":
        if param == "ingest" and method == "POST":
            return _admin(300)
        if param in ("upload", "enqueue") and method == "POST":
            return _admin(20)
        if param == "webhook" and method == "POST":
            return Policy("secret", 60)
        if param == "jobs" and method in ("GET", "DELETE"):
            return _admin(60 if method == "GET" else 30)
        if param == "source" and method == "DELETE":
            return _admin(30)
    if resource == "hooks" and method == "POST" and param in ("signup", "ml-lab", "paychangu"):
        return Policy("secret", 60)
    if resource == "ml":
        return _admin(30)
    if resource == "memory" and param == "consolidate" and method == "POST":
        return _admin(60)
    if resource == "dri":
        return _key(100)
    return _admin(60) if method != "GET" else _key(100)


def is_open(resource, method, param="", action=""):
    """Routes that work with no key at all. /ready is new: the stack's health checks use it."""
    if method == "GET" and resource in ("", "health", "ready"):
        return True
    return (resource == "fhir" and method == "GET"
            and (param == "metadata" or param in CONFORMANCE) and (param, action) != LICENSED)


def _scopes_for(role, is_root):
    if is_root or role in ("admin", "consumer"):
        return [("*", "*")]
    return [("*", "read")] if role == "reviewer" else []


def fhir_refusal(method, param, action, caller):
    """None, or (status, code, message) for a /fhir request the caller may not make."""
    if (param, action) == LICENSED:
        if caller and (caller.is_root or caller.role == "admin"):
            return None
        return (403 if caller else 401, "forbidden" if caller else "login", (
            "The list of NCP diagnosis terms is licensed and only for admins. Condition/$diagnose and "
            "the care plan still name the terms that they use."))
    if method == "GET" and (param == "metadata" or param in CONFORMANCE):
        return None
    if param == "AuditEvent":
        if method != "GET":
            return None
        if not caller:
            return 401, "login", "A credential is required to read AuditEvents."
        explicit = any(kind == "AuditEvent" and level in ("read", "*")
                       for kind, level in caller.scopes)
        if caller.is_root or caller.role == "admin" or explicit:
            return None
        return (403, "forbidden", ("Reading AuditEvents needs the admin role or an explicit "
                "system/AuditEvent.read scope."))
    if method != "POST":
        return None
    if not caller:
        return (401, "login", ("This FHIR facade requires authentication (Authorization: "
                "Bearer <token>)."))
    wanted = "Resource" if param.startswith("$") else param
    level = "read" if f"{param}/{action}" in FHIR_READ_OPERATIONS else "write"
    for kind, granted in caller.scopes or _scopes_for(caller.role, caller.is_root):
        if (kind == wanted or (kind == "*" and wanted != "AuditEvent")) and granted in (level, "*"):
            return None
    path = f"/fhir/{param}/{action}" if action else f"/fhir/{param}"
    return (403, "forbidden",
            f"The credential lacks the system/{wanted}.{level} scope needed for {method} {path}.")
