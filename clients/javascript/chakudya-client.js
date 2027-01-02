// Made by clients/generate.py. Do not edit it by hand.
// For a <script> tag: it gives window.ChakudyaClient.
(function (root) {
const DEFAULT_BASE_URL = "https://api.chakudya.xyz";

/** Any answer that is not a success. `status` is 0 when there was no answer at all. */
class ChakudyaApiError extends Error {
  constructor(message, status = 0, body = null, { retryAfter = null, requestId = null } = {}) {
    super(message);
    this.name = "ChakudyaApiError";
    this.status = status;
    this.body = body;
    this.retryAfter = retryAfter; // seconds to wait after a 429
    this.requestId = requestId; // quote this when you report a problem
  }
}

// group: { method: "VERB /path/{param}" }
const ROUTES = {
  "activityEnergy": {
    "calculate": "POST /activity-energy/calculate",
    "list": "GET /activity-energy"
  },
  "batch": {
    "create": "POST /batch"
  },
  "biochemistry": {
    "analytes": "GET /biochemistry/analytes",
    "interpret": "POST /biochemistry/interpret",
    "lookup": "GET /biochemistry/lookup",
    "reference": "GET /biochemistry/reference"
  },
  "bmiForAge": {
    "classify": "GET /bmi-for-age/classify",
    "list": "GET /bmi-for-age"
  },
  "bmiForAgeUnder5": {
    "classify": "GET /bmi-for-age-under-5/classify",
    "list": "GET /bmi-for-age-under-5"
  },
  "burns": {
    "energy": "POST /burns/energy",
    "fluidResuscitation": "POST /burns/fluid-resuscitation",
    "glycemicTargets": "POST /burns/glycemic-targets",
    "indirectCalorimetry": "POST /burns/indirect-calorimetry",
    "maintenanceFluid": "POST /burns/maintenance-fluid",
    "micronutrients": "POST /burns/micronutrients",
    "nitrogenBalance": "POST /burns/nitrogen-balance",
    "pediatricEquations": "POST /burns/pediatric-equations",
    "pharmacology": "POST /burns/pharmacology",
    "protein": "POST /burns/protein",
    "reference": "GET /burns/reference"
  },
  "carbCounting": {
    "carbohydrateContent": "POST /carb-counting/carbohydrate-content",
    "doseAdjustment": "GET /carb-counting/dose-adjustment",
    "foods": "GET /carb-counting/foods",
    "handyMeasures": "GET /carb-counting/handy-measures",
    "insulinDose": "POST /carb-counting/insulin-dose",
    "insulinTypes": "GET /carb-counting/insulin-types",
    "reference": "GET /carb-counting/reference"
  },
  "carePlan": {
    "adime": "POST /care-plan/adime",
    "reference": "GET /care-plan/reference"
  },
  "criticalCare": {
    "carbohydrate": "POST /critical-care/carbohydrate",
    "choFatRatio": "GET /critical-care/cho-fat-ratio",
    "electrolytes": "POST /critical-care/electrolytes",
    "fat": "GET /critical-care/fat",
    "fluid": "POST /critical-care/fluid",
    "nitrogenBalance": "POST /critical-care/nitrogen-balance",
    "npeNitrogenRatio": "POST /critical-care/npe-nitrogen-ratio",
    "potassiumDeficit": "POST /critical-care/potassium-deficit",
    "propofolFat": "POST /critical-care/propofol-fat",
    "proteinByStress": "POST /critical-care/protein-by-stress",
    "reference": "GET /critical-care/reference"
  },
  "dataQuality": {
    "audit": "POST /data-quality/audit",
    "reference": "GET /data-quality/reference"
  },
  "diabetes": {
    "carbCount": "POST /diabetes/carb-count",
    "carbPlan": "POST /diabetes/carb-plan",
    "exchangePlan": "POST /diabetes/exchange-plan",
    "exercise": "POST /diabetes/exercise",
    "glucoseTargets": "POST /diabetes/glucose-targets",
    "glycemicLoad": "POST /diabetes/glycemic-load",
    "hypoglycemia": "POST /diabetes/hypoglycemia",
    "insulin": "POST /diabetes/insulin",
    "plan": "POST /diabetes/plan",
    "reference": "GET /diabetes/reference",
    "status": "POST /diabetes/status"
  },
  "dietaryAssessment": {
    "create": "POST /dietary-assessment",
    "reference": "GET /dietary-assessment/reference"
  },
  "dri": {
    "compare": "POST /dri/compare",
    "lifeStages": "GET /dri/life-stages",
    "list": "GET /dri"
  },
  "drugInteractions": {
    "get": "GET /drug-interactions/{id}",
    "list": "GET /drug-interactions",
    "search": "GET /drug-interactions/search"
  },
  "energy": {
    "factors": "GET /energy/factors",
    "foodEnergy": "POST /energy/food-energy",
    "requirements": "POST /energy/requirements"
  },
  "enteralNutrition": {
    "calculate": "POST /enteral-nutrition/calculate",
    "reference": "GET /enteral-nutrition/reference"
  },
  "epidemiology": {
    "analyse": "POST /epidemiology/analyse",
    "counts": "POST /epidemiology/counts",
    "reference": "GET /epidemiology/reference"
  },
  "exchange": {
    "get": "GET /exchange/{id}",
    "list": "GET /exchange"
  },
  "export": {
    "dataset": "POST /export/dataset",
    "reference": "GET /export/reference",
    "verify": "POST /export/verify"
  },
  "favorites": {
    "create": "POST /favorites",
    "list": "GET /favorites",
    "remove": "DELETE /favorites"
  },
  "fentonPreterm": {
    "chart": "GET /fenton-preterm/chart",
    "classify": "GET /fenton-preterm/classify",
    "growth": "POST /fenton-preterm/growth",
    "profile": "POST /fenton-preterm/profile",
    "references": "GET /fenton-preterm/references",
    "velocity": "POST /fenton-preterm/velocity"
  },
  "fhir": {
    "bundleCareContext": "POST /fhir/Bundle/$care-context",
    "bundleNcpDocument": "POST /fhir/Bundle/$ncp-document",
    "bundleNutritionAssessment": "POST /fhir/Bundle/$nutrition-assessment",
    "bundleValidateDocument": "POST /fhir/Bundle/$validate-document",
    "carePlanIntervene": "POST /fhir/CarePlan/$intervene",
    "carePlanMonitor": "POST /fhir/CarePlan/$monitor",
    "codeSystem": "GET /fhir/CodeSystem/{name}",
    "conceptMap": "GET /fhir/ConceptMap/{id}",
    "conceptMapTranslate": "POST /fhir/ConceptMap/$translate",
    "conditionDiagnose": "POST /fhir/Condition/$diagnose",
    "getQuestionnaire": "GET /fhir/Questionnaire",
    "getQuestionnaireById": "GET /fhir/Questionnaire/{id}",
    "goalEvaluate": "POST /fhir/Goal/$evaluate",
    "metadata": "GET /fhir/metadata",
    "observationAssessNutrition": "POST /fhir/Observation/$assess-nutrition",
    "observationEvaluateGrowth": "POST /fhir/Observation/$evaluate-growth",
    "observationScreen": "POST /fhir/Observation/$screen",
    "operationDefinition": "GET /fhir/OperationDefinition/{id}",
    "questionnaireResponseValidate": "POST /fhir/QuestionnaireResponse/$validate",
    "structureDefinition": "GET /fhir/StructureDefinition/{name}",
    "validate": "POST /fhir/$validate"
  },
  "foods": {
    "autocomplete": "GET /foods/autocomplete",
    "babyFoods": "GET /foods/baby-foods",
    "byCategory": "GET /foods/by-category",
    "categories": "GET /foods/categories",
    "compare": "GET /foods/compare",
    "get": "GET /foods/{id}",
    "getConvert": "GET /foods/convert",
    "getConvertById": "GET /foods/{id}/convert",
    "label": "GET /foods/{id}/label",
    "list": "GET /foods",
    "localCategories": "GET /foods/local-categories",
    "lookup": "GET /foods/lookup",
    "search": "GET /foods/search",
    "substitutes": "GET /foods/substitutes"
  },
  "formulas": {
    "get": "GET /formulas/{id}",
    "list": "GET /formulas"
  },
  "glycaemicIndex": {
    "get": "GET /glycaemic-index/{id}",
    "list": "GET /glycaemic-index"
  },
  "growth": {
    "assess": "GET /growth/assess"
  },
  "hcForAge": {
    "classify": "GET /hc-for-age/classify",
    "list": "GET /hc-for-age"
  },
  "hcVelocity": {
    "classify": "GET /hc-velocity/classify",
    "list": "GET /hc-velocity"
  },
  "health": {
    "list": "GET /health"
  },
  "history": {
    "create": "POST /history",
    "list": "GET /history"
  },
  "ingredients": {
    "parse": "POST /ingredients/parse"
  },
  "lengthHeightForAge": {
    "classify": "GET /length-height-for-age/classify",
    "list": "GET /length-height-for-age"
  },
  "lengthVelocity": {
    "classify": "GET /length-velocity/classify",
    "list": "GET /length-velocity"
  },
  "log": {
    "create": "POST /log",
    "get": "GET /log/{id}",
    "list": "GET /log",
    "remove": "DELETE /log/{id}",
    "summary": "GET /log/summary"
  },
  "longitudinal": {
    "analyse": "POST /longitudinal/analyse",
    "cohort": "POST /longitudinal/cohort",
    "reference": "GET /longitudinal/reference"
  },
  "malnutrition": {
    "analyse": "POST /malnutrition/analyse",
    "reference": "GET /malnutrition/reference"
  },
  "mealPlan": {
    "generate": "POST /meal-plan/generate",
    "reference": "GET /meal-plan/reference"
  },
  "meals": {
    "analyze": "POST /meals/analyze"
  },
  "measures": {
    "convert": "GET /measures/convert",
    "list": "GET /measures"
  },
  "memory": {
    "getRecall": "GET /memory/recall",
    "recall": "POST /memory/recall",
    "write": "POST /memory/write"
  },
  "micronutrients": {
    "assess": "POST /micronutrients/assess",
    "reference": "GET /micronutrients/reference",
    "requirements": "GET /micronutrients/requirements"
  },
  "muac": {
    "classify": "GET /muac/classify"
  },
  "muacForAge": {
    "classify": "GET /muac-for-age/classify",
    "list": "GET /muac-for-age"
  },
  "ncp": {
    "search": "GET /ncp/search",
    "term": "GET /ncp/terms/{code}"
  },
  "nfpe": {
    "aspen": "GET /nfpe/aspen",
    "findings": "GET /nfpe/findings",
    "interpret": "POST /nfpe/interpret",
    "reference": "GET /nfpe/reference",
    "sites": "GET /nfpe/sites",
    "systems": "GET /nfpe/systems"
  },
  "packaged": {
    "get": "GET /packaged/{id}",
    "list": "GET /packaged",
    "scan": "POST /packaged/scan",
    "submit": "POST /packaged/submit"
  },
  "paediatric": {
    "catchUp": "POST /paediatric/catch-up",
    "energy": "POST /paediatric/energy",
    "enteralFeeds": "POST /paediatric/enteral-feeds",
    "fluid": "POST /paediatric/fluid",
    "growthVelocity": "POST /paediatric/growth-velocity",
    "plan": "POST /paediatric/plan",
    "preterm": "POST /paediatric/preterm",
    "protein": "POST /paediatric/protein",
    "reference": "GET /paediatric/reference"
  },
  "pregnancy": {
    "assess": "POST /pregnancy/assess",
    "gestationalAge": "POST /pregnancy/gestational-age",
    "plan": "POST /pregnancy/plan",
    "reference": "GET /pregnancy/reference",
    "weightGain": "POST /pregnancy/weight-gain"
  },
  "rag": {
    "ask": "POST /rag/ask",
    "retrieve": "POST /rag/retrieve"
  },
  "recipes": {
    "calculate": "POST /recipes/calculate"
  },
  "refeeding": {
    "initiation": "POST /refeeding/initiation",
    "reference": "GET /refeeding/reference",
    "riskAdult": "POST /refeeding/risk-adult",
    "riskPediatric": "POST /refeeding/risk-pediatric",
    "severity": "POST /refeeding/severity"
  },
  "renal": {
    "get": "GET /renal/{id}",
    "list": "GET /renal"
  },
  "renalNutrition": {
    "adequacy": "POST /renal-nutrition/adequacy",
    "emergencyDiet": "GET /renal-nutrition/emergency-diet",
    "foodPlan": "POST /renal-nutrition/food-plan",
    "labs": "POST /renal-nutrition/labs",
    "plan": "POST /renal-nutrition/plan",
    "reference": "GET /renal-nutrition/reference",
    "requirements": "POST /renal-nutrition/requirements",
    "stage": "POST /renal-nutrition/stage"
  },
  "research": {
    "convert": "POST /research/convert",
    "harmonise": "POST /research/harmonise",
    "reference": "GET /research/reference",
    "variables": "GET /research/variables"
  },
  "sports": {
    "bodyComposition": "POST /sports/body-composition",
    "energy": "POST /sports/energy",
    "fuelTiming": "POST /sports/fuel-timing",
    "hydration": "POST /sports/hydration",
    "macros": "POST /sports/macros",
    "plan": "POST /sports/plan",
    "reference": "GET /sports/reference",
    "supplementDose": "POST /sports/supplement-dose"
  },
  "stressFactors": {
    "adjustments": "GET /stress-factors/adjustments",
    "conditions": "GET /stress-factors/conditions",
    "fever": "POST /stress-factors/fever",
    "harrisBenedict": "POST /stress-factors/harris-benedict",
    "reference": "GET /stress-factors/reference"
  },
  "weightForAge": {
    "classify": "GET /weight-for-age/classify",
    "list": "GET /weight-for-age"
  },
  "weightForLengthHeight": {
    "classify": "GET /weight-for-length-height/classify",
    "list": "GET /weight-for-length-height"
  },
  "weightManagement": {
    "assess": "POST /weight-management/assess",
    "bariatric": "GET /weight-management/bariatric",
    "dietPattern": "POST /weight-management/diet-pattern",
    "gainPlan": "POST /weight-management/gain-plan",
    "lossPlan": "POST /weight-management/loss-plan",
    "progress": "POST /weight-management/progress",
    "reference": "GET /weight-management/reference"
  },
  "weightVelocity": {
    "classify": "GET /weight-velocity/classify",
    "list": "GET /weight-velocity"
  }
};

class ChakudyaClient {
  constructor(baseUrl = DEFAULT_BASE_URL, { apiKey = null, adminKey = null, timeoutMs = 20000 } = {}) {
    if (!baseUrl) throw new Error("ChakudyaClient requires a baseUrl");
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.apiKey = apiKey || adminKey; // adminKey is the older name
    this.timeoutMs = timeoutMs;
    for (const [group, methods] of Object.entries(ROUTES)) {
      this[group] = {};
      for (const [name, route] of Object.entries(methods)) this[group][name] = this._route(route);
    }
    this.foods.autocomplete = (q, { maxResults = 4 } = {}) =>
      this.request("GET", "/foods/autocomplete", { query: { q, max_results: maxResults } });
    this.packaged.scan = (images) =>
      this.request("POST", "/packaged/scan", { body: { images } });
    this.rag.retrieve = (query, { context = "both", topK = 5 } = {}) =>
      this.request("POST", "/rag/retrieve", { body: { query, context, top_k: topK } });
    this.memory.write = (sessionId, content, { kind = "fact", patientLabel } = {}) =>
      this.request("POST", "/memory/write", {
        body: { session_id: sessionId, content, kind, patient_label: patientLabel },
      });
    this.memory.recall = (sessionId, query, { topK = 5 } = {}) =>
      this.request("POST", "/memory/recall", { body: { session_id: sessionId, query, top_k: topK } });
    this.pediatric = this.paediatric; // the API takes both spellings
  }

  /** What the API is and where its routes are. Needs no key. */
  root() {
    return this.request("GET", "/");
  }

  // The path's parameters come first. Then GET and DELETE take a query, and the others a body
  // and after it a query.
  _route(route) {
    const [method, path] = route.split(" ");
    const count = (path.match(/\{\w+\}/g) || []).length;
    const sends = method !== "GET" && method !== "DELETE";
    return (...args) => {
      const values = args.slice(0, count);
      const url = path.replace(/\{\w+\}/g, () => {
        const value = values.shift();
        if (value === undefined || value === null || value === "") {
          throw new Error(`${route}: missing path parameter`);
        }
        return encodeURIComponent(value);
      });
      const [first, second] = args.slice(count);
      return this.request(method, url, sends ? { body: first, query: second } : { query: first });
    };
  }

  /** One request to any route. Gives the answer's `data`, or its text for a CSV file. */
  async request(method, path, { query, body } = {}) {
    const url = new URL(this.baseUrl + path);
    for (const [name, value] of Object.entries(query || {})) {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(name, value);
    }
    const form = typeof FormData !== "undefined" && body instanceof FormData;
    const headers = { Accept: "application/json" };
    if (body !== undefined && !form) headers["Content-Type"] = "application/json";
    if (this.apiKey) headers.Authorization = `Bearer ${this.apiKey}`;

    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), this.timeoutMs);
    let res, text;
    try {
      res = await fetch(url.toString(), {
        method, headers, signal: stop.signal,
        body: body === undefined ? undefined : form ? body : JSON.stringify(body),
      });
      text = await res.text();
    } catch (error) {
      throw new ChakudyaApiError(stop.signal.aborted
        ? `Request timed out after ${this.timeoutMs / 1000}s` : `Network error: ${error.message}`);
    } finally {
      clearTimeout(timer);
    }

    let said = null;
    if ((res.headers.get("content-type") || "").includes("json") || /^\s*[[{]/.test(text)) {
      try { said = JSON.parse(text); } catch { /* not JSON after all */ }
    }
    if (!res.ok || said?.status === "error") {
      const wait = res.headers.get("retry-after");
      throw new ChakudyaApiError(
        said?.message || said?.error || said?.issue?.[0]?.diagnostics || `Request failed (${res.status})`,
        res.status, said ?? text,
        { retryAfter: wait ? Number(wait) : null, requestId: res.headers.get("x-request-id") });
    }
    if (said === null) return text;
    return said.data !== undefined ? said.data : said;
  }
}

root.ChakudyaClient = ChakudyaClient;
root.ChakudyaApiError = ChakudyaApiError;
})(typeof window === "undefined" ? globalThis : window);
