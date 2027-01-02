// Made by clients/generate.py. Do not edit it by hand.

export type Value = string | number | boolean | null | undefined;
export type Query = Record<string, Value | Value[]>;
export type Body = Record<string, any> | any[] | FormData;

export declare const DEFAULT_BASE_URL: string;

export interface ChakudyaClientOptions {
  /** Every route except GET / and GET /health needs one. */
  apiKey?: string | null;
  /** The older name of apiKey. */
  adminKey?: string | null;
  /** 20000 if left out. */
  timeoutMs?: number;
}

/** Any answer that is not a success. */
export declare class ChakudyaApiError extends Error {
  /** 0 when there was no answer at all. */
  status: number;
  body: any;
  /** Seconds to wait after a 429. */
  retryAfter: number | null;
  /** Quote this when you report a problem. */
  requestId: string | null;
}

export interface ActivityEnergy {
  /** Energy spent on one or more activities `POST /activity-energy/calculate` */
  calculate(body?: Body, query?: Query): Promise<any>;
  /** Physical activity energy table (kcal per hour by body weight) `GET /activity-energy` */
  list(query?: { q?: string; activity?: string; weight_kg?: number; weight_lb?: number } & Query): Promise<any>;
}

export interface Batch {
  /** Run several sub-requests in one round trip `POST /batch` */
  create(body?: Body, query?: Query): Promise<any>;
}

export interface Biochemistry {
  /** Analytes the biochemistry endpoints know `GET /biochemistry/analytes` */
  analytes(query?: { set?: string; q?: string } & Query): Promise<any>;
  /** Interpret one or more lab results as low, normal, high or a category `POST /biochemistry/interpret` */
  interpret(body?: Body, query?: Query): Promise<any>;
  /** Reference range(s) that apply to a patient for one analyte `GET /biochemistry/lookup` */
  lookup(query: { analyte: string; age_years?: string; age_months?: string; age_days?: string; sex?: string; unit?: string; altitude?: string; method?: string; sample?: string; cvd_risk?: string; diabetes_target?: string; elderly?: string; premature?: string } & Query): Promise<any>;
  /** The stored biochemistry reference rows `GET /biochemistry/reference` */
  reference(query?: { set?: string; section?: string } & Query): Promise<any>;
}

export interface BmiForAge {
  /** Classify BMI-for-age for a child or adolescent (5y 1m to 19y 0m) `GET /bmi-for-age/classify` */
  classify(query: { sex: string; age_months: number; bmi?: number; weight_kg?: number; height_cm?: number } & Query): Promise<any>;
  /** List BMI-for-age reference rows (-3SD to +3SD cut-offs) `GET /bmi-for-age` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface BmiForAgeUnder5 {
  /** Classify BMI-for-age, birth to 5 years `GET /bmi-for-age-under-5/classify` */
  classify(query: { sex: string; age_months: number; bmi?: number; weight_kg?: number; weight_g?: number; length_cm?: number; height_cm?: number; length_mm?: number; measured?: string } & Query): Promise<any>;
  /** List WHO BMI-for-age rows, birth to 5 years (kg/m2, with L/M/S) `GET /bmi-for-age-under-5` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Burns {
  /** Burn energy requirement, Toronto (adult) or weight-only Schofield (child) `POST /burns/energy` */
  energy(body?: Body, query?: Query): Promise<any>;
  /** Burn resuscitation fluid, Parkland formula `POST /burns/fluid-resuscitation` */
  fluidResuscitation(body?: Body, query?: Query): Promise<any>;
  /** Burn carbohydrate ceiling and glucose targets `POST /burns/glycemic-targets` */
  glycemicTargets(body?: Body, query?: Query): Promise<any>;
  /** REE from indirect calorimetry, modified Weir `POST /burns/indirect-calorimetry` */
  indirectCalorimetry(body?: Body, query?: Query): Promise<any>;
  /** Paediatric maintenance fluid, Holliday-Segar `POST /burns/maintenance-fluid` */
  maintenanceFluid(body?: Body, query?: Query): Promise<any>;
  /** Burn micronutrient dosing guidance `POST /burns/micronutrients` */
  micronutrients(body?: Body, query?: Query): Promise<any>;
  /** Burn nitrogen balance `POST /burns/nitrogen-balance` */
  nitrogenBalance(body?: Body, query?: Query): Promise<any>;
  /** Paediatric burn predictive equations side by side `POST /burns/pediatric-equations` */
  pediatricEquations(body?: Body, query?: Query): Promise<any>;
  /** Burn hypermetabolism drug dosing reference `POST /burns/pharmacology` */
  pharmacology(body?: Body, query?: Query): Promise<any>;
  /** Burn protein requirement `POST /burns/protein` */
  protein(body?: Body, query?: Query): Promise<any>;
  /** Stored burn reference values `GET /burns/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface CarbCounting {
  /** Carbohydrate in a weighed portion, or the portion weight for a carbohydrate target `POST /carb-counting/carbohydrate-content` */
  carbohydrateContent(body?: Body, query?: Query): Promise<any>;
  /** Stepwise carbohydrate counting and dose adjustment `GET /carb-counting/dose-adjustment` */
  doseAdjustment(query?: { section?: string } & Query): Promise<any>;
  /** Food groups that do and do not affect blood glucose `GET /carb-counting/foods` */
  foods(query?: { list?: string } & Query): Promise<any>;
  /** Handy carbohydrate measures and weighing rules `GET /carb-counting/handy-measures` */
  handyMeasures(query?: Query): Promise<any>;
  /** Mealtime quick-acting insulin dose, carbohydrate plus optional correction `POST /carb-counting/insulin-dose` */
  insulinDose(body?: Body, query?: Query): Promise<any>;
  /** Background and quick-acting insulin types `GET /carb-counting/insulin-types` */
  insulinTypes(query?: { category?: string } & Query): Promise<any>;
  /** Stored carb counting reference values `GET /carb-counting/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface CarePlan {
  /** One call from patient data to a finished ADIME note `POST /care-plan/adime` */
  adime(body?: Body, query?: Query): Promise<any>;
  /** Care plan inputs, outputs and limits `GET /care-plan/reference` */
  reference(query?: Query): Promise<any>;
}

export interface CriticalCare {
  /** Carbohydrate requirement reference `POST /critical-care/carbohydrate` */
  carbohydrate(body?: Body, query?: Query): Promise<any>;
  /** CHO:fat ratio of non-protein energy `GET /critical-care/cho-fat-ratio` */
  choFatRatio(query?: Query): Promise<any>;
  /** Phosphate, potassium and magnesium replacement reference `POST /critical-care/electrolytes` */
  electrolytes(body?: Body, query?: Query): Promise<any>;
  /** Fat requirement reference `GET /critical-care/fat` */
  fat(query?: Query): Promise<any>;
  /** Adult ICU fluid reference range `POST /critical-care/fluid` */
  fluid(body?: Body, query?: Query): Promise<any>;
  /** Nitrogen output and stress grade (general ICU) `POST /critical-care/nitrogen-balance` */
  nitrogenBalance(body?: Body, query?: Query): Promise<any>;
  /** Non-protein energy to nitrogen ratio `POST /critical-care/npe-nitrogen-ratio` */
  npeNitrogenRatio(body?: Body, query?: Query): Promise<any>;
  /** Total potassium deficit band from serum potassium `POST /critical-care/potassium-deficit` */
  potassiumDeficit(body?: Body, query?: Query): Promise<any>;
  /** Propofol dose and fat delivered `POST /critical-care/propofol-fat` */
  propofolFat(body?: Body, query?: Query): Promise<any>;
  /** Protein by metabolic stress level `POST /critical-care/protein-by-stress` */
  proteinByStress(body?: Body, query?: Query): Promise<any>;
  /** Critical care reference tables and known issues `GET /critical-care/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface DataQuality {
  /** Audit a nutrition dataset for unit errors, implausible measurements and inconsistencies `POST /data-quality/audit` */
  audit(body?: Body, query?: Query): Promise<any>;
  /** What each check means, the screening bands and the limits `GET /data-quality/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface Diabetes {
  /** Carbohydrate counting from a food label `POST /diabetes/carb-count` */
  carbCount(body?: Body, query?: Query): Promise<any>;
  /** Carbohydrate prescription and distribution `POST /diabetes/carb-plan` */
  carbPlan(body?: Body, query?: Query): Promise<any>;
  /** Carbohydrate targets linked to the exchange list `POST /diabetes/exchange-plan` */
  exchangePlan(body?: Body, query?: Query): Promise<any>;
  /** Extra carbohydrate for exercise `POST /diabetes/exercise` */
  exercise(body?: Body, query?: Query): Promise<any>;
  /** Glucose targets `POST /diabetes/glucose-targets` */
  glucoseTargets(body?: Body, query?: Query): Promise<any>;
  /** Glycaemic load of foods and a meal `POST /diabetes/glycemic-load` */
  glycemicLoad(body?: Body, query?: Query): Promise<any>;
  /** Hypoglycaemia level and treatment steps `POST /diabetes/hypoglycemia` */
  hypoglycemia(body?: Body, query?: Query): Promise<any>;
  /** Insulin-to-carbohydrate ratio, correction factor and dose `POST /diabetes/insulin` */
  insulin(body?: Body, query?: Query): Promise<any>;
  /** Glycaemic status, targets and carbohydrate plan `POST /diabetes/plan` */
  plan(body?: Body, query?: Query): Promise<any>;
  /** Diabetes nutrition reference tables `GET /diabetes/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Diagnosis category and estimated average glucose `POST /diabetes/status` */
  status(body?: Body, query?: Query): Promise<any>;
}

export interface DietaryAssessment {
  /** Dietary assessment - intake analysis, comparison with requirements, dietary gaps `POST /dietary-assessment` */
  create(body?: Body, query?: Query): Promise<any>;
  /** Assessable nutrients, status definitions, accepted input and method notes `GET /dietary-assessment/reference` */
  reference(query?: Query): Promise<any>;
}

export interface Dri {
  /** Compare an actual day's intake against a life stage's RDA/AI targets `POST /dri/compare` */
  compare(body?: Body, query?: Query): Promise<any>;
  /** List every DRI life-stage group `GET /dri/life-stages` */
  lifeStages(query?: Query): Promise<any>;
  /** Look up EAR/RDA/AI/UL by life stage or age+sex `GET /dri` */
  list(query?: { life_stage?: string; age?: number; sex?: string; life_stage_type?: string; nutrient?: string } & Query): Promise<any>;
}

export interface DrugInteractions {
  /** Get a drug-nutrient interaction entry by id `GET /drug-interactions/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List drug-nutrient interaction entries `GET /drug-interactions` */
  list(query?: { category?: string; severity?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
  /** Keyword search across drug-nutrient interactions `GET /drug-interactions/search` */
  search(query: { q: string; scan_limit?: number } & Query): Promise<any>;
}

export interface Energy {
  /** Energy engine factors and reference tables `GET /energy/factors` */
  factors(query?: Query): Promise<any>;
  /** Food energy from macronutrients or an alcoholic drink `POST /energy/food-energy` */
  foodEnergy(body?: Body, query?: Query): Promise<any>;
  /** Energy requirement estimate (REE, stress, activity, IOM equations) `POST /energy/requirements` */
  requirements(body?: Body, query?: Query): Promise<any>;
}

export interface EnteralNutrition {
  /** Tube feeding prescription calculator `POST /enteral-nutrition/calculate` */
  calculate(body?: Body, query?: Query): Promise<any>;
  /** Enteral nutrition steps, limits and request fields `GET /enteral-nutrition/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface Epidemiology {
  /** Prevalence, incidence, risk and odds ratios with confidence intervals from a research dataset `POST /epidemiology/analyse` */
  analyse(body?: Body, query?: Query): Promise<any>;
  /** The same estimators from published or tabulated counts `POST /epidemiology/counts` */
  counts(body?: Body, query?: Query): Promise<any>;
  /** Design rules, measure definitions, methods and limits `GET /epidemiology/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface Exchange {
  /** One exchange list item by its id `GET /exchange/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List diabetes/renal exchange list entries `GET /exchange` */
  list(query?: { type?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Export {
  /** De-identified, analysis-ready dataset files with dictionary, provenance and loaders `POST /export/dataset` */
  dataset(body?: Body, query?: Query): Promise<any>;
  /** Request fields, de-identification rules, file layouts, naming, provenance and limits `GET /export/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Check files against the SHA-256 hashes in a provenance file `POST /export/verify` */
  verify(body?: Body, query?: Query): Promise<any>;
}

export interface Favorites {
  /** Save a favorite `POST /favorites` */
  create(body?: Body, query?: Query): Promise<any>;
  /** List a user's favorites `GET /favorites` */
  list(query: { user_id: string; resource_type?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
  /** Remove a favorite `DELETE /favorites` */
  remove(query?: Query): Promise<any>;
}

export interface FentonPreterm {
  /** Server-rendered SVG growth chart (P3/P10/P50/P90/P97 curves) `GET /fenton-preterm/chart` */
  chart(query: { sex: string; metric: string; reference_year?: number; points?: string } & Query): Promise<any>;
  /** Classify a preterm infant measurement (weight, length, or head circumference) `GET /fenton-preterm/classify` */
  classify(query: { sex: string; metric: string; gest_age_weeks: number; day?: number; value: number; reference_year?: number } & Query): Promise<any>;
  /** Classify a series of same-metric measurements over time (trajectory + trend) `POST /fenton-preterm/growth` */
  growth(body?: Body, query?: Query): Promise<any>;
  /** Classify weight, length, and head circumference together at one timepoint `POST /fenton-preterm/profile` */
  profile(body?: Body, query?: Query): Promise<any>;
  /** Static reference metadata (years, sexes, metrics, valid age ranges, citations, license) `GET /fenton-preterm/references` */
  references(query?: Query): Promise<any>;
  /** Growth velocity between consecutive same-metric measurements `POST /fenton-preterm/velocity` */
  velocity(body?: Body, query?: Query): Promise<any>;
}

export interface Fhir {
  /** NCP Step 6 - professional and institutional context `POST /fhir/Bundle/$care-context` */
  bundleCareContext(body?: Body, query?: Query): Promise<any>;
  /** NCP Step 5 - complete ADIME document Bundle `POST /fhir/Bundle/$ncp-document` */
  bundleNcpDocument(body?: Body, query?: Query): Promise<any>;
  /** Structured nutrition assessment (NCP step 1 foundation) `POST /fhir/Bundle/$nutrition-assessment` */
  bundleNutritionAssessment(body?: Body, query?: Query): Promise<any>;
  /** Validate an ADIME document Bundle `POST /fhir/Bundle/$validate-document` */
  bundleValidateDocument(body?: Body, query?: Query): Promise<any>;
  /** NCP Step 3: nutrition intervention `POST /fhir/CarePlan/$intervene` */
  carePlanIntervene(body?: Body, query?: Query): Promise<any>;
  /** NCP Step 4 - monitoring and evaluation of a follow-up visit `POST /fhir/CarePlan/$monitor` */
  carePlanMonitor(body?: Body, query?: Query): Promise<any>;
  /** FHIR CodeSystem used by the facade `GET /fhir/CodeSystem/{name}` */
  codeSystem(name: string | number, query?: Query): Promise<any>;
  /** Published terminology mapping `GET /fhir/ConceptMap/{id}` */
  conceptMap(id: string | number, query?: Query): Promise<any>;
  /** Translate a Chakudya code (LOINC, HL7 practitioner-role, v3 ObservationInterpretation) `POST /fhir/ConceptMap/$translate` */
  conceptMapTranslate(body?: Body, query?: Query): Promise<any>;
  /** NCP Step 2: nutrition diagnosis (PES statement) `POST /fhir/Condition/$diagnose` */
  conditionDiagnose(body?: Body, query?: Query): Promise<any>;
  /** List the built-in assessment forms `GET /fhir/Questionnaire` */
  getQuestionnaire(query?: Query): Promise<any>;
  /** One built-in assessment form `GET /fhir/Questionnaire/{id}` */
  getQuestionnaireById(id: string | number, query?: Query): Promise<any>;
  /** NCP Step 4: monitoring and evaluation `POST /fhir/Goal/$evaluate` */
  goalEvaluate(body?: Body, query?: Query): Promise<any>;
  /** FHIR R4 CapabilityStatement `GET /fhir/metadata` */
  metadata(query?: Query): Promise<any>;
  /** NCP Step 1: nutrition assessment (adults) `POST /fhir/Observation/$assess-nutrition` */
  observationAssessNutrition(body?: Body, query?: Query): Promise<any>;
  /** Evaluate a growth/anthropometry measurement, FHIR-shaped `POST /fhir/Observation/$evaluate-growth` */
  observationEvaluateGrowth(body?: Body, query?: Query): Promise<any>;
  /** NCP screening (MUST, NRS-2002, MNA, SGA, PG-SGA or NACS classification) `POST /fhir/Observation/$screen` */
  observationScreen(body?: Body, query?: Query): Promise<any>;
  /** FHIR OperationDefinition `GET /fhir/OperationDefinition/{id}` */
  operationDefinition(id: string | number, query?: Query): Promise<any>;
  /** Validate a QuestionnaireResponse against a built-in form `POST /fhir/QuestionnaireResponse/$validate` */
  questionnaireResponseValidate(body?: Body, query?: Query): Promise<any>;
  /** FHIR Extension StructureDefinition `GET /fhir/StructureDefinition/{name}` */
  structureDefinition(name: string | number, query?: Query): Promise<any>;
  /** Structural R4 check of one resource or Bundle `POST /fhir/$validate` */
  validate(body?: Body, query?: Query): Promise<any>;
}

export interface Foods {
  /** Search-as-you-type suggestions `GET /foods/autocomplete` */
  autocomplete(q: string, options?: { maxResults?: number }): Promise<any>;
  /** Baby and infant foods `GET /foods/baby-foods` */
  babyFoods(query?: { search?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
  /** Browse foods by category `GET /foods/by-category` */
  byCategory(query: { category: string; max_results?: number } & Query): Promise<any>;
  /** Food category list `GET /foods/categories` */
  categories(query?: Query): Promise<any>;
  /** Side-by-side nutrient comparison of 2-6 foods `GET /foods/compare` */
  compare(query: { foods: string } & Query): Promise<any>;
  /** Get a food by id `GET /foods/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** Household and standard measures for one food, either way round `GET /foods/convert` */
  getConvert(query?: { q?: string; id?: number; amount?: string; unit?: string } & Query): Promise<any>;
  /** Household and standard measures for the food with this id `GET /foods/{id}/convert` */
  getConvertById(id: string | number, query?: { amount?: string; unit?: string } & Query): Promise<any>;
  /** Codex-oriented nutrition label for one food `GET /foods/{id}/label` */
  label(id: string | number, query?: { serving?: string } & Query): Promise<any>;
  /** List foods `GET /foods` */
  list(query?: { search?: string; category?: string; include_baby_foods?: boolean; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
  /** Categories used by the local food table `GET /foods/local-categories` */
  localCategories(query?: Query): Promise<any>;
  /** External food lookup cascade `GET /foods/lookup` */
  lookup(query?: { q?: string; barcode?: string; offset?: number } & Query): Promise<any>;
  /** Typo-tolerant fuzzy search over foods `GET /foods/search` */
  search(query: { q: string; max_results?: number; min_similarity?: number } & Query): Promise<any>;
  /** Nutritionally close substitutes for a food `GET /foods/substitutes` */
  substitutes(query: { food_name: string; limit?: number } & Query): Promise<any>;
}

export interface Formulas {
  /** One enteral formula by its id `GET /formulas/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List enteral formulas `GET /formulas` */
  list(query?: { route?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface GlycaemicIndex {
  /** Get a glycaemic index entry by id `GET /glycaemic-index/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List glycaemic index/load reference entries `GET /glycaemic-index` */
  list(query?: { search?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Growth {
  /** Combined WHO growth assessment (every applicable indicator in one call) `GET /growth/assess` */
  assess(query: { sex: string; age_months: number; weight_kg?: number; weight_g?: number; length_cm?: number; height_cm?: number; hc_cm?: number; muac_cm?: number; measured?: string; muac_scheme?: string } & Query): Promise<any>;
}

export interface HcForAge {
  /** Classify head circumference-for-age, birth to 5 years `GET /hc-for-age/classify` */
  classify(query: { sex: string; age_months: number; hc_cm?: number; hc_mm?: number } & Query): Promise<any>;
  /** List WHO head circumference-for-age rows (cm, with L/M/S) `GET /hc-for-age` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface HcVelocity {
  /** Classify a 6-month head circumference increment (birth to 24 months) `GET /hc-velocity/classify` */
  classify(query: { sex: string; start_age_months: number; end_age_months?: number; increment_cm?: number; hc_start_cm?: number; hc_end_cm?: number } & Query): Promise<any>;
  /** List WHO 6-month head circumference increment rows (-3SD to +3SD, cm) `GET /hc-velocity` */
  list(query?: { sex?: string; start_age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Health {
  /** Upstream service health check `GET /health` */
  list(query?: Query): Promise<any>;
}

export interface History {
  /** Log a view `POST /history` */
  create(body?: Body, query?: Query): Promise<any>;
  /** Recently viewed, most recent first `GET /history` */
  list(query: { user_id: string; resource_type?: string; limit?: number; offset?: number } & Query): Promise<any>;
}

export interface Ingredients {
  /** Parse free-text ingredients into structured items `POST /ingredients/parse` */
  parse(body?: Body, query?: Query): Promise<any>;
}

export interface LengthHeightForAge {
  /** Classify length/height-for-age (stunting), birth to 19 years `GET /length-height-for-age/classify` */
  classify(query: { sex: string; age_months: number; length_cm?: number; height_cm?: number; length_mm?: number; measured?: string } & Query): Promise<any>;
  /** List WHO length/height-for-age rows (cm, with L/M/S) `GET /length-height-for-age` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface LengthVelocity {
  /** Classify a 6-month length increment (birth to 24 months) `GET /length-velocity/classify` */
  classify(query: { sex: string; start_age_months: number; end_age_months?: number; increment_cm?: number; length_start_cm?: number; length_end_cm?: number } & Query): Promise<any>;
  /** List WHO 6-month length increment rows (-3SD to +3SD, cm) `GET /length-velocity` */
  list(query?: { sex?: string; start_age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Log {
  /** Log a food diary entry `POST /log` */
  create(body?: Body, query?: Query): Promise<any>;
  /** Get a food log entry by id `GET /log/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List nutrition diary entries `GET /log` */
  list(query: { user_id: string; date?: string; limit?: number; offset?: number } & Query): Promise<any>;
  /** Delete a food log entry `DELETE /log/{id}` */
  remove(id: string | number, query: { user_id: string } & Query): Promise<any>;
  /** Daily or weekly calorie totals for a user `GET /log/summary` */
  summary(query: { user_id: string; period?: string; date?: string } & Query): Promise<any>;
}

export interface Longitudinal {
  /** Follow one participant's nutrition outcomes over repeated visits `POST /longitudinal/analyse` */
  analyse(body?: Body, query?: Query): Promise<any>;
  /** Analyse a cohort's nutrition outcomes over follow-up `POST /longitudinal/cohort` */
  cohort(body?: Body, query?: Query): Promise<any>;
  /** Request fields, variables, condition definitions, pattern rules, thresholds and limits `GET /longitudinal/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface Malnutrition {
  /** Population-level malnutrition indicators from survey or study records `POST /malnutrition/analyse` */
  analyse(body?: Body, query?: Query): Promise<any>;
  /** Case definitions, thresholds and limits `GET /malnutrition/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface MealPlan {
  /** Generate a Malawian meal plan sized to energy and macronutrient targets `POST /meal-plan/generate` */
  generate(body?: Body, query?: Query): Promise<any>;
  /** Meal plan inputs, portion limits, meal patterns and food selection rules `GET /meal-plan/reference` */
  reference(query?: Query): Promise<any>;
}

export interface Meals {
  /** Analyze a meal's macro split, food groups, and (optionally) targets `POST /meals/analyze` */
  analyze(body?: Body, query?: Query): Promise<any>;
}

export interface Measures {
  /** Unit to unit, no food `GET /measures/convert` */
  convert(query: { amount?: string; from: string; to?: string } & Query): Promise<any>;
  /** Every unit, the printed reference tables and the scoop sizes `GET /measures` */
  list(query?: { section?: string } & Query): Promise<any>;
}

export interface Memory {
  /** Recall (deprecated - use POST, same params as query string) `GET /memory/recall` */
  getRecall(query: { session_id: string; query: string; top_k?: number } & Query): Promise<any>;
  /** Recall top-K relevant memory rows for a session `POST /memory/recall` */
  recall(sessionId: string, query: string, options?: { topK?: number }): Promise<any>;
  /** Write a raw memory fact `POST /memory/write` */
  write(sessionId: string, content: string, options?: { kind?: string; patientLabel?: string }): Promise<any>;
}

export interface Micronutrients {
  /** Micronutrient intake assessment against the DRI `POST /micronutrients/assess` */
  assess(body?: Body, query?: Query): Promise<any>;
  /** Micronutrients covered and the adequacy rules `GET /micronutrients/reference` */
  reference(query?: Query): Promise<any>;
  /** Vitamin and mineral requirements by life stage `GET /micronutrients/requirements` */
  requirements(query?: { age?: number; sex?: string; life_stage?: string; life_stage_type?: string; group?: string } & Query): Promise<any>;
}

export interface Muac {
  /** Classify MUAC with fixed age-group cut-offs (6 months to adult) `GET /muac/classify` */
  classify(query: { age_months: number; muac_cm?: number; muac_mm?: number; scheme?: string } & Query): Promise<any>;
}

export interface MuacForAge {
  /** Classify arm circumference (MUAC) for age, 3 to 60 months `GET /muac-for-age/classify` */
  classify(query: { sex: string; age_months: number; muac_cm?: number; muac_mm?: number } & Query): Promise<any>;
  /** List WHO arm circumference-for-age rows (cm, with L/M/S) `GET /muac-for-age` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface Ncp {
  /** Find a Nutrition Care Process term by its words or its code `GET /ncp/search` */
  search(query: { q: string; step?: string } & Query): Promise<any>;
  /** One Nutrition Care Process term by its code `GET /ncp/terms/{code}` */
  term(code: string | number, query?: Query): Promise<any>;
}

export interface Nfpe {
  /** The six Academy/ASPEN malnutrition characteristics `GET /nfpe/aspen` */
  aspen(query?: { context?: string } & Query): Promise<any>;
  /** Abnormal findings by body system with possible etiologies `GET /nfpe/findings` */
  findings(query?: { system?: string; q?: string; etiology?: string } & Query): Promise<any>;
  /** Interpret NFPE site gradings, Academy/ASPEN characteristics and observed findings `POST /nfpe/interpret` */
  interpret(body?: Body, query?: Query): Promise<any>;
  /** The stored NFPE reference rows, summarised `GET /nfpe/reference` */
  reference(query?: Query): Promise<any>;
  /** How to examine and grade each fat, muscle and fluid site `GET /nfpe/sites` */
  sites(query?: { domain?: string } & Query): Promise<any>;
  /** Normal findings for each body system `GET /nfpe/systems` */
  systems(query?: Query): Promise<any>;
}

export interface Packaged {
  /** One packaged food by its id `GET /packaged/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List packaged/branded foods `GET /packaged` */
  list(query?: { barcode?: string; search?: string; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
  /** Submit a packaged food via photo `POST /packaged/scan` */
  scan(images: string[]): Promise<any>;
  /** Submit a packaged food `POST /packaged/submit` */
  submit(body?: Body, query?: Query): Promise<any>;
}

export interface Paediatric {
  /** Catch-up growth energy and protein `POST /paediatric/catch-up` */
  catchUp(body?: Body, query?: Query): Promise<any>;
  /** Paediatric energy requirements `POST /paediatric/energy` */
  energy(body?: Body, query?: Query): Promise<any>;
  /** Age-specific enteral feed calculations `POST /paediatric/enteral-feeds` */
  enteralFeeds(body?: Body, query?: Query): Promise<any>;
  /** Paediatric maintenance fluid, Holliday-Segar `POST /paediatric/fluid` */
  fluid(body?: Body, query?: Query): Promise<any>;
  /** Growth velocity against the reference `POST /paediatric/growth-velocity` */
  growthVelocity(body?: Body, query?: Query): Promise<any>;
  /** Paediatric nutrition plan in one call `POST /paediatric/plan` */
  plan(body?: Body, query?: Query): Promise<any>;
  /** Preterm infant requirements and growth monitoring `POST /paediatric/preterm` */
  preterm(body?: Body, query?: Query): Promise<any>;
  /** Paediatric protein requirements `POST /paediatric/protein` */
  protein(body?: Body, query?: Query): Promise<any>;
  /** Paediatric reference tables and their sources `GET /paediatric/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface Pregnancy {
  /** Pregnancy lab and clinical screens `POST /pregnancy/assess` */
  assess(body?: Body, query?: Query): Promise<any>;
  /** Gestational age, trimester and due date `POST /pregnancy/gestational-age` */
  gestationalAge(body?: Body, query?: Query): Promise<any>;
  /** Pregnancy or lactation nutrition plan `POST /pregnancy/plan` */
  plan(body?: Body, query?: Query): Promise<any>;
  /** Pregnancy and lactation reference tables `GET /pregnancy/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Pre-pregnancy BMI category and gestational weight gain `POST /pregnancy/weight-gain` */
  weightGain(body?: Body, query?: Query): Promise<any>;
}

export interface Rag {
  /** RAG Search Orchestrator `POST /rag/ask` */
  ask(body?: Body, query?: Query): Promise<any>;
  /** Raw semantic retrieval `POST /rag/retrieve` */
  retrieve(query: string, options?: { context?: "both" | "clinical" | "general"; topK?: number }): Promise<any>;
}

export interface Recipes {
  /** Compute total and per-serving nutrition for a recipe `POST /recipes/calculate` */
  calculate(body?: Body, query?: Query): Promise<any>;
}

export interface Refeeding {
  /** Refeeding initiation and advancement (ASPEN Tables 6 and 7) `POST /refeeding/initiation` */
  initiation(body?: Body, query?: Query): Promise<any>;
  /** Stored refeeding reference values `GET /refeeding/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Refeeding risk, adults (ASPEN Table 3) `POST /refeeding/risk-adult` */
  riskAdult(body?: Body, query?: Query): Promise<any>;
  /** Refeeding risk, paediatric (ASPEN Table 5) `POST /refeeding/risk-pediatric` */
  riskPediatric(body?: Body, query?: Query): Promise<any>;
  /** Refeeding syndrome severity (ASPEN definition) `POST /refeeding/severity` */
  severity(body?: Body, query?: Query): Promise<any>;
}

export interface Renal {
  /** One renal food by its id `GET /renal/{id}` */
  get(id: string | number, query?: Query): Promise<any>;
  /** List renal foods `GET /renal` */
  list(query?: { limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface RenalNutrition {
  /** Dialysis adequacy `POST /renal-nutrition/adequacy` */
  adequacy(body?: Body, query?: Query): Promise<any>;
  /** Emergency dialysis diet plan `GET /renal-nutrition/emergency-diet` */
  emergencyDiet(query?: Query): Promise<any>;
  /** Renal targets linked to the food exchange list `POST /renal-nutrition/food-plan` */
  foodPlan(body?: Body, query?: Query): Promise<any>;
  /** Blood values with diet actions `POST /renal-nutrition/labs` */
  labs(body?: Body, query?: Query): Promise<any>;
  /** Renal nutrition plan in one call `POST /renal-nutrition/plan` */
  plan(body?: Body, query?: Query): Promise<any>;
  /** Renal nutrition reference tables `GET /renal-nutrition/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Nutrient targets by CKD status `POST /renal-nutrition/requirements` */
  requirements(body?: Body, query?: Query): Promise<any>;
  /** eGFR and CKD stage `POST /renal-nutrition/stage` */
  stage(body?: Body, query?: Query): Promise<any>;
}

export interface Research {
  /** Convert one nutrition value between units, with a plausibility check `POST /research/convert` */
  convert(body?: Body, query?: Query): Promise<any>;
  /** Standardise nutrition variables across one or several clinical studies `POST /research/harmonise` */
  harmonise(body?: Body, query?: Query): Promise<any>;
  /** Matching rules, unit factors, diagnosis concepts and outcome definitions `GET /research/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
  /** Data dictionary of standardised variables `GET /research/variables` */
  variables(query?: { domain?: string; q?: string; name?: string } & Query): Promise<any>;
}

export interface Sports {
  /** Fat mass, lean mass, lowest safe weight and weekly rates `POST /sports/body-composition` */
  bodyComposition(body?: Body, query?: Query): Promise<any>;
  /** Athlete energy requirement (Cunningham REE, Box 23.2) `POST /sports/energy` */
  energy(body?: Body, query?: Query): Promise<any>;
  /** Carbohydrate before, during and after exercise `POST /sports/fuel-timing` */
  fuelTiming(body?: Body, query?: Query): Promise<any>;
  /** Hydration: body-mass loss, rehydration, in-exercise fluid and sodium `POST /sports/hydration` */
  hydration(body?: Body, query?: Query): Promise<any>;
  /** Athlete macronutrient targets (g/kg by training profile) `POST /sports/macros` */
  macros(body?: Body, query?: Query): Promise<any>;
  /** One-athlete sports nutrition plan `POST /sports/plan` */
  plan(body?: Body, query?: Query): Promise<any>;
  /** Sports nutrition reference tables and known chapter issues `GET /sports/reference` */
  reference(query?: Query): Promise<any>;
  /** Weight-based supplement doses from Table 23.4 `POST /sports/supplement-dose` */
  supplementDose(body?: Body, query?: Query): Promise<any>;
}

export interface StressFactors {
  /** 24-hour energy expenditure adjustment factors `GET /stress-factors/adjustments` */
  adjustments(query?: Query): Promise<any>;
  /** Clinical stress factors (Barak et al, 2002) `GET /stress-factors/conditions` */
  conditions(query?: { condition_key?: string } & Query): Promise<any>;
  /** Fever adjustment of a baseline REE `POST /stress-factors/fever` */
  fever(body?: Body, query?: Query): Promise<any>;
  /** Harris-Benedict BEE with optional stress, adjustment and temperature factors `POST /stress-factors/harris-benedict` */
  harrisBenedict(body?: Body, query?: Query): Promise<any>;
  /** Stored stress factor reference values `GET /stress-factors/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface WeightForAge {
  /** Classify weight-for-age (underweight), birth to 10 years `GET /weight-for-age/classify` */
  classify(query: { sex: string; age_months: number; weight_kg?: number; weight_g?: number } & Query): Promise<any>;
  /** List WHO weight-for-age rows (kg, with L/M/S) `GET /weight-for-age` */
  list(query?: { sex?: string; age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface WeightForLengthHeight {
  /** Classify weight-for-length/height (wasting), birth to 5 years `GET /weight-for-length-height/classify` */
  classify(query: { sex: string; age_months: number; weight_kg?: number; weight_g?: number; length_cm?: number; height_cm?: number; length_mm?: number; measured?: string } & Query): Promise<any>;
  /** List WHO weight-for-length/height rows (kg, with L/M/S) `GET /weight-for-length-height` */
  list(query?: { sex?: string; measured?: string; length_height_cm?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export interface WeightManagement {
  /** Assess weight status: BMI class, disease risk, metabolic syndrome, treatment options `POST /weight-management/assess` */
  assess(body?: Body, query?: Query): Promise<any>;
  /** Bariatric diet stages and supplementation (Tables 21.9 and 21.10) `GET /weight-management/bariatric` */
  bariatric(query: { procedure: string; sex?: string; childbearing_age?: boolean; pregnant?: boolean } & Query): Promise<any>;
  /** Classify a daily macronutrient pattern `POST /weight-management/diet-pattern` */
  dietPattern(body?: Body, query?: Query): Promise<any>;
  /** Weight-gain plan for underweight adults `POST /weight-management/gain-plan` */
  gainPlan(body?: Body, query?: Query): Promise<any>;
  /** Weight-loss plan: intake, expected rate, goal weights `POST /weight-management/loss-plan` */
  lossPlan(body?: Body, query?: Query): Promise<any>;
  /** Track progress from weigh-ins `POST /weight-management/progress` */
  progress(body?: Body, query?: Query): Promise<any>;
  /** Weight management reference tables `GET /weight-management/reference` */
  reference(query?: { section?: string } & Query): Promise<any>;
}

export interface WeightVelocity {
  /** Classify a 6-month weight increment (birth to 24 months) `GET /weight-velocity/classify` */
  classify(query: { sex: string; start_age_months: number; end_age_months?: number; increment_g?: number; weight_start_kg?: number; weight_end_kg?: number } & Query): Promise<any>;
  /** List WHO 6-month weight increment rows (grams, with L/M/S/Delta) `GET /weight-velocity` */
  list(query?: { sex?: string; start_age_months?: number; limit?: number; offset?: number; cursor?: string } & Query): Promise<any>;
}

export declare class ChakudyaClient {
  constructor(baseUrl?: string, options?: ChakudyaClientOptions);
  baseUrl: string;
  apiKey: string | null;
  timeoutMs: number;
  activityEnergy: ActivityEnergy;
  batch: Batch;
  biochemistry: Biochemistry;
  bmiForAge: BmiForAge;
  bmiForAgeUnder5: BmiForAgeUnder5;
  burns: Burns;
  carbCounting: CarbCounting;
  carePlan: CarePlan;
  criticalCare: CriticalCare;
  dataQuality: DataQuality;
  diabetes: Diabetes;
  dietaryAssessment: DietaryAssessment;
  dri: Dri;
  drugInteractions: DrugInteractions;
  energy: Energy;
  enteralNutrition: EnteralNutrition;
  epidemiology: Epidemiology;
  exchange: Exchange;
  export: Export;
  favorites: Favorites;
  fentonPreterm: FentonPreterm;
  fhir: Fhir;
  foods: Foods;
  formulas: Formulas;
  glycaemicIndex: GlycaemicIndex;
  growth: Growth;
  hcForAge: HcForAge;
  hcVelocity: HcVelocity;
  health: Health;
  history: History;
  ingredients: Ingredients;
  lengthHeightForAge: LengthHeightForAge;
  lengthVelocity: LengthVelocity;
  log: Log;
  longitudinal: Longitudinal;
  malnutrition: Malnutrition;
  mealPlan: MealPlan;
  meals: Meals;
  measures: Measures;
  memory: Memory;
  micronutrients: Micronutrients;
  muac: Muac;
  muacForAge: MuacForAge;
  ncp: Ncp;
  nfpe: Nfpe;
  packaged: Packaged;
  paediatric: Paediatric;
  pregnancy: Pregnancy;
  rag: Rag;
  recipes: Recipes;
  refeeding: Refeeding;
  renal: Renal;
  renalNutrition: RenalNutrition;
  research: Research;
  sports: Sports;
  stressFactors: StressFactors;
  weightForAge: WeightForAge;
  weightForLengthHeight: WeightForLengthHeight;
  weightManagement: WeightManagement;
  weightVelocity: WeightVelocity;
  /** The same as paediatric. */
  pediatric: Paediatric;
  /** What the API is and where its routes are. Needs no key. */
  root(): Promise<any>;
  /** One request to any route. */
  request(method: string, path: string, options?: { query?: Query; body?: Body }): Promise<any>;
}

export declare const chakudya: ChakudyaClient;
export default chakudya;
