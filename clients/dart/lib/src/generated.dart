// Made by clients/generate.py. Do not edit it by hand.

import 'client.dart';

String _inPath(Object value) => Uri.encodeComponent('$value');

/// The `activityEnergy` routes.
class ActivityEnergyApi {
  ActivityEnergyApi(this._client);
  final ChakudyaClient _client;

  /// Energy spent on one or more activities
  ///
  /// `POST /activity-energy/calculate`
  Future<dynamic> calculate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/activity-energy/calculate', body: body, query: query);

  /// Physical activity energy table (kcal per hour by body weight)
  ///
  /// `GET /activity-energy`
  ///
  /// Query: `q`, `activity`, `weight_kg`, `weight_lb`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/activity-energy', query: query);

}

/// The `batch` routes.
class BatchApi {
  BatchApi(this._client);
  final ChakudyaClient _client;

  /// Run several sub-requests in one round trip
  ///
  /// `POST /batch`
  Future<dynamic> create({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/batch', body: body, query: query);

}

/// The `biochemistry` routes.
class BiochemistryApi {
  BiochemistryApi(this._client);
  final ChakudyaClient _client;

  /// Analytes the biochemistry endpoints know
  ///
  /// `GET /biochemistry/analytes`
  ///
  /// Query: `set`, `q`
  Future<dynamic> analytes({Map<String, dynamic>? query}) =>
      _client.request('GET', '/biochemistry/analytes', query: query);

  /// Interpret one or more lab results as low, normal, high or a category
  ///
  /// `POST /biochemistry/interpret`
  Future<dynamic> interpret({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/biochemistry/interpret', body: body, query: query);

  /// Reference range(s) that apply to a patient for one analyte
  ///
  /// `GET /biochemistry/lookup`
  ///
  /// Query: `analyte` (needed), `age_years`, `age_months`, `age_days`, `sex`, `unit`, `altitude`, `method`, `sample`, `cvd_risk`, `diabetes_target`, `elderly`, `premature`
  Future<dynamic> lookup({Map<String, dynamic>? query}) =>
      _client.request('GET', '/biochemistry/lookup', query: query);

  /// The stored biochemistry reference rows
  ///
  /// `GET /biochemistry/reference`
  ///
  /// Query: `set`, `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/biochemistry/reference', query: query);

}

/// The `bmiForAge` routes.
class BmiForAgeApi {
  BmiForAgeApi(this._client);
  final ChakudyaClient _client;

  /// Classify BMI-for-age for a child or adolescent (5y 1m to 19y 0m)
  ///
  /// `GET /bmi-for-age/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `bmi`, `weight_kg`, `height_cm`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/bmi-for-age/classify', query: query);

  /// List BMI-for-age reference rows (-3SD to +3SD cut-offs)
  ///
  /// `GET /bmi-for-age`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/bmi-for-age', query: query);

}

/// The `bmiForAgeUnder5` routes.
class BmiForAgeUnder5Api {
  BmiForAgeUnder5Api(this._client);
  final ChakudyaClient _client;

  /// Classify BMI-for-age, birth to 5 years
  ///
  /// `GET /bmi-for-age-under-5/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `bmi`, `weight_kg`, `weight_g`, `length_cm`, `height_cm`, `length_mm`, `measured`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/bmi-for-age-under-5/classify', query: query);

  /// List WHO BMI-for-age rows, birth to 5 years (kg/m2, with L/M/S)
  ///
  /// `GET /bmi-for-age-under-5`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/bmi-for-age-under-5', query: query);

}

/// The `burns` routes.
class BurnsApi {
  BurnsApi(this._client);
  final ChakudyaClient _client;

  /// Burn energy requirement, Toronto (adult) or weight-only Schofield (child)
  ///
  /// `POST /burns/energy`
  Future<dynamic> energy({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/energy', body: body, query: query);

  /// Burn resuscitation fluid, Parkland formula
  ///
  /// `POST /burns/fluid-resuscitation`
  Future<dynamic> fluidResuscitation({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/fluid-resuscitation', body: body, query: query);

  /// Burn carbohydrate ceiling and glucose targets
  ///
  /// `POST /burns/glycemic-targets`
  Future<dynamic> glycemicTargets({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/glycemic-targets', body: body, query: query);

  /// REE from indirect calorimetry, modified Weir
  ///
  /// `POST /burns/indirect-calorimetry`
  Future<dynamic> indirectCalorimetry({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/indirect-calorimetry', body: body, query: query);

  /// Paediatric maintenance fluid, Holliday-Segar
  ///
  /// `POST /burns/maintenance-fluid`
  Future<dynamic> maintenanceFluid({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/maintenance-fluid', body: body, query: query);

  /// Burn micronutrient dosing guidance
  ///
  /// `POST /burns/micronutrients`
  Future<dynamic> micronutrients({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/micronutrients', body: body, query: query);

  /// Burn nitrogen balance
  ///
  /// `POST /burns/nitrogen-balance`
  Future<dynamic> nitrogenBalance({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/nitrogen-balance', body: body, query: query);

  /// Paediatric burn predictive equations side by side
  ///
  /// `POST /burns/pediatric-equations`
  Future<dynamic> pediatricEquations({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/pediatric-equations', body: body, query: query);

  /// Burn hypermetabolism drug dosing reference
  ///
  /// `POST /burns/pharmacology`
  Future<dynamic> pharmacology({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/pharmacology', body: body, query: query);

  /// Burn protein requirement
  ///
  /// `POST /burns/protein`
  Future<dynamic> protein({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/burns/protein', body: body, query: query);

  /// Stored burn reference values
  ///
  /// `GET /burns/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/burns/reference', query: query);

}

/// The `carbCounting` routes.
class CarbCountingApi {
  CarbCountingApi(this._client);
  final ChakudyaClient _client;

  /// Carbohydrate in a weighed portion, or the portion weight for a carbohydrate target
  ///
  /// `POST /carb-counting/carbohydrate-content`
  Future<dynamic> carbohydrateContent({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/carb-counting/carbohydrate-content', body: body, query: query);

  /// Stepwise carbohydrate counting and dose adjustment
  ///
  /// `GET /carb-counting/dose-adjustment`
  ///
  /// Query: `section`
  Future<dynamic> doseAdjustment({Map<String, dynamic>? query}) =>
      _client.request('GET', '/carb-counting/dose-adjustment', query: query);

  /// Food groups that do and do not affect blood glucose
  ///
  /// `GET /carb-counting/foods`
  ///
  /// Query: `list`
  Future<dynamic> foods({Map<String, dynamic>? query}) =>
      _client.request('GET', '/carb-counting/foods', query: query);

  /// Handy carbohydrate measures and weighing rules
  ///
  /// `GET /carb-counting/handy-measures`
  Future<dynamic> handyMeasures({Map<String, dynamic>? query}) =>
      _client.request('GET', '/carb-counting/handy-measures', query: query);

  /// Mealtime quick-acting insulin dose, carbohydrate plus optional correction
  ///
  /// `POST /carb-counting/insulin-dose`
  Future<dynamic> insulinDose({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/carb-counting/insulin-dose', body: body, query: query);

  /// Background and quick-acting insulin types
  ///
  /// `GET /carb-counting/insulin-types`
  ///
  /// Query: `category`
  Future<dynamic> insulinTypes({Map<String, dynamic>? query}) =>
      _client.request('GET', '/carb-counting/insulin-types', query: query);

  /// Stored carb counting reference values
  ///
  /// `GET /carb-counting/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/carb-counting/reference', query: query);

}

/// The `carePlan` routes.
class CarePlanApi {
  CarePlanApi(this._client);
  final ChakudyaClient _client;

  /// One call from patient data to a finished ADIME note
  ///
  /// `POST /care-plan/adime`
  Future<dynamic> adime({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/care-plan/adime', body: body, query: query);

  /// Care plan inputs, outputs and limits
  ///
  /// `GET /care-plan/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/care-plan/reference', query: query);

}

/// The `criticalCare` routes.
class CriticalCareApi {
  CriticalCareApi(this._client);
  final ChakudyaClient _client;

  /// Carbohydrate requirement reference
  ///
  /// `POST /critical-care/carbohydrate`
  Future<dynamic> carbohydrate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/carbohydrate', body: body, query: query);

  /// CHO:fat ratio of non-protein energy
  ///
  /// `GET /critical-care/cho-fat-ratio`
  Future<dynamic> choFatRatio({Map<String, dynamic>? query}) =>
      _client.request('GET', '/critical-care/cho-fat-ratio', query: query);

  /// Phosphate, potassium and magnesium replacement reference
  ///
  /// `POST /critical-care/electrolytes`
  Future<dynamic> electrolytes({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/electrolytes', body: body, query: query);

  /// Fat requirement reference
  ///
  /// `GET /critical-care/fat`
  Future<dynamic> fat({Map<String, dynamic>? query}) =>
      _client.request('GET', '/critical-care/fat', query: query);

  /// Adult ICU fluid reference range
  ///
  /// `POST /critical-care/fluid`
  Future<dynamic> fluid({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/fluid', body: body, query: query);

  /// Nitrogen output and stress grade (general ICU)
  ///
  /// `POST /critical-care/nitrogen-balance`
  Future<dynamic> nitrogenBalance({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/nitrogen-balance', body: body, query: query);

  /// Non-protein energy to nitrogen ratio
  ///
  /// `POST /critical-care/npe-nitrogen-ratio`
  Future<dynamic> npeNitrogenRatio({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/npe-nitrogen-ratio', body: body, query: query);

  /// Total potassium deficit band from serum potassium
  ///
  /// `POST /critical-care/potassium-deficit`
  Future<dynamic> potassiumDeficit({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/potassium-deficit', body: body, query: query);

  /// Propofol dose and fat delivered
  ///
  /// `POST /critical-care/propofol-fat`
  Future<dynamic> propofolFat({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/propofol-fat', body: body, query: query);

  /// Protein by metabolic stress level
  ///
  /// `POST /critical-care/protein-by-stress`
  Future<dynamic> proteinByStress({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/critical-care/protein-by-stress', body: body, query: query);

  /// Critical care reference tables and known issues
  ///
  /// `GET /critical-care/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/critical-care/reference', query: query);

}

/// The `dataQuality` routes.
class DataQualityApi {
  DataQualityApi(this._client);
  final ChakudyaClient _client;

  /// Audit a nutrition dataset for unit errors, implausible measurements and inconsistencies
  ///
  /// `POST /data-quality/audit`
  Future<dynamic> audit({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/data-quality/audit', body: body, query: query);

  /// What each check means, the screening bands and the limits
  ///
  /// `GET /data-quality/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/data-quality/reference', query: query);

}

/// The `diabetes` routes.
class DiabetesApi {
  DiabetesApi(this._client);
  final ChakudyaClient _client;

  /// Carbohydrate counting from a food label
  ///
  /// `POST /diabetes/carb-count`
  Future<dynamic> carbCount({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/carb-count', body: body, query: query);

  /// Carbohydrate prescription and distribution
  ///
  /// `POST /diabetes/carb-plan`
  Future<dynamic> carbPlan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/carb-plan', body: body, query: query);

  /// Carbohydrate targets linked to the exchange list
  ///
  /// `POST /diabetes/exchange-plan`
  Future<dynamic> exchangePlan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/exchange-plan', body: body, query: query);

  /// Extra carbohydrate for exercise
  ///
  /// `POST /diabetes/exercise`
  Future<dynamic> exercise({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/exercise', body: body, query: query);

  /// Glucose targets
  ///
  /// `POST /diabetes/glucose-targets`
  Future<dynamic> glucoseTargets({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/glucose-targets', body: body, query: query);

  /// Glycaemic load of foods and a meal
  ///
  /// `POST /diabetes/glycemic-load`
  Future<dynamic> glycemicLoad({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/glycemic-load', body: body, query: query);

  /// Hypoglycaemia level and treatment steps
  ///
  /// `POST /diabetes/hypoglycemia`
  Future<dynamic> hypoglycemia({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/hypoglycemia', body: body, query: query);

  /// Insulin-to-carbohydrate ratio, correction factor and dose
  ///
  /// `POST /diabetes/insulin`
  Future<dynamic> insulin({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/insulin', body: body, query: query);

  /// Glycaemic status, targets and carbohydrate plan
  ///
  /// `POST /diabetes/plan`
  Future<dynamic> plan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/plan', body: body, query: query);

  /// Diabetes nutrition reference tables
  ///
  /// `GET /diabetes/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/diabetes/reference', query: query);

  /// Diagnosis category and estimated average glucose
  ///
  /// `POST /diabetes/status`
  Future<dynamic> status({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/diabetes/status', body: body, query: query);

}

/// The `dietaryAssessment` routes.
class DietaryAssessmentApi {
  DietaryAssessmentApi(this._client);
  final ChakudyaClient _client;

  /// Dietary assessment - intake analysis, comparison with requirements, dietary gaps
  ///
  /// `POST /dietary-assessment`
  Future<dynamic> create({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/dietary-assessment', body: body, query: query);

  /// Assessable nutrients, status definitions, accepted input and method notes
  ///
  /// `GET /dietary-assessment/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/dietary-assessment/reference', query: query);

}

/// The `dri` routes.
class DriApi {
  DriApi(this._client);
  final ChakudyaClient _client;

  /// Compare an actual day's intake against a life stage's RDA/AI targets
  ///
  /// `POST /dri/compare`
  Future<dynamic> compare({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/dri/compare', body: body, query: query);

  /// List every DRI life-stage group
  ///
  /// `GET /dri/life-stages`
  Future<dynamic> lifeStages({Map<String, dynamic>? query}) =>
      _client.request('GET', '/dri/life-stages', query: query);

  /// Look up EAR/RDA/AI/UL by life stage or age+sex
  ///
  /// `GET /dri`
  ///
  /// Query: `life_stage`, `age`, `sex`, `life_stage_type`, `nutrient`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/dri', query: query);

}

/// The `drugInteractions` routes.
class DrugInteractionsApi {
  DrugInteractionsApi(this._client);
  final ChakudyaClient _client;

  /// Get a drug-nutrient interaction entry by id
  ///
  /// `GET /drug-interactions/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/drug-interactions/${_inPath(id)}', query: query);

  /// List drug-nutrient interaction entries
  ///
  /// `GET /drug-interactions`
  ///
  /// Query: `category`, `severity`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/drug-interactions', query: query);

  /// Keyword search across drug-nutrient interactions
  ///
  /// `GET /drug-interactions/search`
  ///
  /// Query: `q` (needed), `scan_limit`
  Future<dynamic> search({Map<String, dynamic>? query}) =>
      _client.request('GET', '/drug-interactions/search', query: query);

}

/// The `energy` routes.
class EnergyApi {
  EnergyApi(this._client);
  final ChakudyaClient _client;

  /// Energy engine factors and reference tables
  ///
  /// `GET /energy/factors`
  Future<dynamic> factors({Map<String, dynamic>? query}) =>
      _client.request('GET', '/energy/factors', query: query);

  /// Food energy from macronutrients or an alcoholic drink
  ///
  /// `POST /energy/food-energy`
  Future<dynamic> foodEnergy({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/energy/food-energy', body: body, query: query);

  /// Energy requirement estimate (REE, stress, activity, IOM equations)
  ///
  /// `POST /energy/requirements`
  Future<dynamic> requirements({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/energy/requirements', body: body, query: query);

}

/// The `enteralNutrition` routes.
class EnteralNutritionApi {
  EnteralNutritionApi(this._client);
  final ChakudyaClient _client;

  /// Tube feeding prescription calculator
  ///
  /// `POST /enteral-nutrition/calculate`
  Future<dynamic> calculate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/enteral-nutrition/calculate', body: body, query: query);

  /// Enteral nutrition steps, limits and request fields
  ///
  /// `GET /enteral-nutrition/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/enteral-nutrition/reference', query: query);

}

/// The `epidemiology` routes.
class EpidemiologyApi {
  EpidemiologyApi(this._client);
  final ChakudyaClient _client;

  /// Prevalence, incidence, risk and odds ratios with confidence intervals from a research dataset
  ///
  /// `POST /epidemiology/analyse`
  Future<dynamic> analyse({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/epidemiology/analyse', body: body, query: query);

  /// The same estimators from published or tabulated counts
  ///
  /// `POST /epidemiology/counts`
  Future<dynamic> counts({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/epidemiology/counts', body: body, query: query);

  /// Design rules, measure definitions, methods and limits
  ///
  /// `GET /epidemiology/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/epidemiology/reference', query: query);

}

/// The `exchange` routes.
class ExchangeApi {
  ExchangeApi(this._client);
  final ChakudyaClient _client;

  /// One exchange list item by its id
  ///
  /// `GET /exchange/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/exchange/${_inPath(id)}', query: query);

  /// List diabetes/renal exchange list entries
  ///
  /// `GET /exchange`
  ///
  /// Query: `type`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/exchange', query: query);

}

/// The `export` routes.
class ExportApi {
  ExportApi(this._client);
  final ChakudyaClient _client;

  /// De-identified, analysis-ready dataset files with dictionary, provenance and loaders
  ///
  /// `POST /export/dataset`
  Future<dynamic> dataset({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/export/dataset', body: body, query: query);

  /// Request fields, de-identification rules, file layouts, naming, provenance and limits
  ///
  /// `GET /export/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/export/reference', query: query);

  /// Check files against the SHA-256 hashes in a provenance file
  ///
  /// `POST /export/verify`
  Future<dynamic> verify({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/export/verify', body: body, query: query);

}

/// The `favorites` routes.
class FavoritesApi {
  FavoritesApi(this._client);
  final ChakudyaClient _client;

  /// Save a favorite
  ///
  /// `POST /favorites`
  Future<dynamic> create({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/favorites', body: body, query: query);

  /// List a user's favorites
  ///
  /// `GET /favorites`
  ///
  /// Query: `user_id` (needed), `resource_type`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/favorites', query: query);

  /// Remove a favorite
  ///
  /// `DELETE /favorites`
  Future<dynamic> remove({Map<String, dynamic>? query}) =>
      _client.request('DELETE', '/favorites', query: query);

}

/// The `fentonPreterm` routes.
class FentonPretermApi {
  FentonPretermApi(this._client);
  final ChakudyaClient _client;

  /// Server-rendered SVG growth chart (P3/P10/P50/P90/P97 curves)
  ///
  /// `GET /fenton-preterm/chart`
  ///
  /// Query: `sex` (needed), `metric` (needed), `reference_year`, `points`
  Future<dynamic> chart({Map<String, dynamic>? query}) =>
      _client.request('GET', '/fenton-preterm/chart', query: query);

  /// Classify a preterm infant measurement (weight, length, or head circumference)
  ///
  /// `GET /fenton-preterm/classify`
  ///
  /// Query: `sex` (needed), `metric` (needed), `gest_age_weeks` (needed), `day`, `value` (needed), `reference_year`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/fenton-preterm/classify', query: query);

  /// Classify a series of same-metric measurements over time (trajectory + trend)
  ///
  /// `POST /fenton-preterm/growth`
  Future<dynamic> growth({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fenton-preterm/growth', body: body, query: query);

  /// Classify weight, length, and head circumference together at one timepoint
  ///
  /// `POST /fenton-preterm/profile`
  Future<dynamic> profile({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fenton-preterm/profile', body: body, query: query);

  /// Static reference metadata (years, sexes, metrics, valid age ranges, citations, license)
  ///
  /// `GET /fenton-preterm/references`
  Future<dynamic> references({Map<String, dynamic>? query}) =>
      _client.request('GET', '/fenton-preterm/references', query: query);

  /// Growth velocity between consecutive same-metric measurements
  ///
  /// `POST /fenton-preterm/velocity`
  Future<dynamic> velocity({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fenton-preterm/velocity', body: body, query: query);

}

/// The `fhir` routes.
class FhirApi {
  FhirApi(this._client);
  final ChakudyaClient _client;

  /// NCP Step 6 - professional and institutional context
  ///
  /// `POST /fhir/Bundle/$care-context`
  Future<dynamic> bundleCareContext({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Bundle/\$care-context', body: body, query: query);

  /// NCP Step 5 - complete ADIME document Bundle
  ///
  /// `POST /fhir/Bundle/$ncp-document`
  Future<dynamic> bundleNcpDocument({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Bundle/\$ncp-document', body: body, query: query);

  /// Structured nutrition assessment (NCP step 1 foundation)
  ///
  /// `POST /fhir/Bundle/$nutrition-assessment`
  Future<dynamic> bundleNutritionAssessment({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Bundle/\$nutrition-assessment', body: body, query: query);

  /// Validate an ADIME document Bundle
  ///
  /// `POST /fhir/Bundle/$validate-document`
  Future<dynamic> bundleValidateDocument({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Bundle/\$validate-document', body: body, query: query);

  /// NCP Step 3: nutrition intervention
  ///
  /// `POST /fhir/CarePlan/$intervene`
  Future<dynamic> carePlanIntervene({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/CarePlan/\$intervene', body: body, query: query);

  /// NCP Step 4 - monitoring and evaluation of a follow-up visit
  ///
  /// `POST /fhir/CarePlan/$monitor`
  Future<dynamic> carePlanMonitor({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/CarePlan/\$monitor', body: body, query: query);

  /// FHIR CodeSystem used by the facade
  ///
  /// `GET /fhir/CodeSystem/{name}`
  Future<dynamic> codeSystem(Object name, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/CodeSystem/${_inPath(name)}', query: query);

  /// Published terminology mapping
  ///
  /// `GET /fhir/ConceptMap/{id}`
  Future<dynamic> conceptMap(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/ConceptMap/${_inPath(id)}', query: query);

  /// Translate a Chakudya code (LOINC, HL7 practitioner-role, v3 ObservationInterpretation)
  ///
  /// `POST /fhir/ConceptMap/$translate`
  Future<dynamic> conceptMapTranslate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/ConceptMap/\$translate', body: body, query: query);

  /// NCP Step 2: nutrition diagnosis (PES statement)
  ///
  /// `POST /fhir/Condition/$diagnose`
  Future<dynamic> conditionDiagnose({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Condition/\$diagnose', body: body, query: query);

  /// List the built-in assessment forms
  ///
  /// `GET /fhir/Questionnaire`
  Future<dynamic> getQuestionnaire({Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/Questionnaire', query: query);

  /// One built-in assessment form
  ///
  /// `GET /fhir/Questionnaire/{id}`
  Future<dynamic> getQuestionnaireById(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/Questionnaire/${_inPath(id)}', query: query);

  /// NCP Step 4: monitoring and evaluation
  ///
  /// `POST /fhir/Goal/$evaluate`
  Future<dynamic> goalEvaluate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Goal/\$evaluate', body: body, query: query);

  /// FHIR R4 CapabilityStatement
  ///
  /// `GET /fhir/metadata`
  Future<dynamic> metadata({Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/metadata', query: query);

  /// NCP Step 1: nutrition assessment (adults)
  ///
  /// `POST /fhir/Observation/$assess-nutrition`
  Future<dynamic> observationAssessNutrition({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Observation/\$assess-nutrition', body: body, query: query);

  /// Evaluate a growth/anthropometry measurement, FHIR-shaped
  ///
  /// `POST /fhir/Observation/$evaluate-growth`
  Future<dynamic> observationEvaluateGrowth({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Observation/\$evaluate-growth', body: body, query: query);

  /// NCP screening (MUST, NRS-2002, MNA, SGA, PG-SGA or NACS classification)
  ///
  /// `POST /fhir/Observation/$screen`
  Future<dynamic> observationScreen({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/Observation/\$screen', body: body, query: query);

  /// FHIR OperationDefinition
  ///
  /// `GET /fhir/OperationDefinition/{id}`
  Future<dynamic> operationDefinition(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/OperationDefinition/${_inPath(id)}', query: query);

  /// Validate a QuestionnaireResponse against a built-in form
  ///
  /// `POST /fhir/QuestionnaireResponse/$validate`
  Future<dynamic> questionnaireResponseValidate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/QuestionnaireResponse/\$validate', body: body, query: query);

  /// FHIR Extension StructureDefinition
  ///
  /// `GET /fhir/StructureDefinition/{name}`
  Future<dynamic> structureDefinition(Object name, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/fhir/StructureDefinition/${_inPath(name)}', query: query);

  /// Structural R4 check of one resource or Bundle
  ///
  /// `POST /fhir/$validate`
  Future<dynamic> validate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/fhir/\$validate', body: body, query: query);

}

/// The `foods` routes.
class FoodsApi {
  FoodsApi(this._client);
  final ChakudyaClient _client;

  /// Search-as-you-type suggestions
  ///
  /// `GET /foods/autocomplete`
  ///
  /// Query: `q` (needed), `max_results`
  Future<dynamic> autocomplete(String q, {int maxResults = 4}) =>
      _client.get('/foods/autocomplete', query: {'q': q, 'max_results': maxResults});

  /// Baby and infant foods
  ///
  /// `GET /foods/baby-foods`
  ///
  /// Query: `search`, `limit`, `offset`, `cursor`
  Future<dynamic> babyFoods({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/baby-foods', query: query);

  /// Browse foods by category
  ///
  /// `GET /foods/by-category`
  ///
  /// Query: `category` (needed), `max_results`
  Future<dynamic> byCategory({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/by-category', query: query);

  /// Food category list
  ///
  /// `GET /foods/categories`
  Future<dynamic> categories({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/categories', query: query);

  /// Side-by-side nutrient comparison of 2-6 foods
  ///
  /// `GET /foods/compare`
  ///
  /// Query: `foods` (needed)
  Future<dynamic> compare({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/compare', query: query);

  /// Get a food by id
  ///
  /// `GET /foods/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/${_inPath(id)}', query: query);

  /// Household and standard measures for one food, either way round
  ///
  /// `GET /foods/convert`
  ///
  /// Query: `q`, `id`, `amount`, `unit`
  Future<dynamic> getConvert({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/convert', query: query);

  /// Household and standard measures for the food with this id
  ///
  /// `GET /foods/{id}/convert`
  ///
  /// Query: `amount`, `unit`
  Future<dynamic> getConvertById(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/${_inPath(id)}/convert', query: query);

  /// Codex-oriented nutrition label for one food
  ///
  /// `GET /foods/{id}/label`
  ///
  /// Query: `serving`
  Future<dynamic> label(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/${_inPath(id)}/label', query: query);

  /// List foods
  ///
  /// `GET /foods`
  ///
  /// Query: `search`, `category`, `include_baby_foods`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods', query: query);

  /// Categories used by the local food table
  ///
  /// `GET /foods/local-categories`
  Future<dynamic> localCategories({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/local-categories', query: query);

  /// External food lookup cascade
  ///
  /// `GET /foods/lookup`
  ///
  /// Query: `q`, `barcode`, `offset`
  Future<dynamic> lookup([Map<String, dynamic>? query]) =>
      _client.get('/foods/lookup', query: query);

  /// Typo-tolerant fuzzy search over foods
  ///
  /// `GET /foods/search`
  ///
  /// Query: `q` (needed), `max_results`, `min_similarity`
  Future<dynamic> search({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/search', query: query);

  /// Nutritionally close substitutes for a food
  ///
  /// `GET /foods/substitutes`
  ///
  /// Query: `food_name` (needed), `limit`
  Future<dynamic> substitutes({Map<String, dynamic>? query}) =>
      _client.request('GET', '/foods/substitutes', query: query);

}

/// The `formulas` routes.
class FormulasApi {
  FormulasApi(this._client);
  final ChakudyaClient _client;

  /// One enteral formula by its id
  ///
  /// `GET /formulas/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/formulas/${_inPath(id)}', query: query);

  /// List enteral formulas
  ///
  /// `GET /formulas`
  ///
  /// Query: `route`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/formulas', query: query);

}

/// The `glycaemicIndex` routes.
class GlycaemicIndexApi {
  GlycaemicIndexApi(this._client);
  final ChakudyaClient _client;

  /// Get a glycaemic index entry by id
  ///
  /// `GET /glycaemic-index/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/glycaemic-index/${_inPath(id)}', query: query);

  /// List glycaemic index/load reference entries
  ///
  /// `GET /glycaemic-index`
  ///
  /// Query: `search`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/glycaemic-index', query: query);

}

/// The `growth` routes.
class GrowthApi {
  GrowthApi(this._client);
  final ChakudyaClient _client;

  /// Combined WHO growth assessment (every applicable indicator in one call)
  ///
  /// `GET /growth/assess`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `weight_kg`, `weight_g`, `length_cm`, `height_cm`, `hc_cm`, `muac_cm`, `measured`, `muac_scheme`
  Future<dynamic> assess({Map<String, dynamic>? query}) =>
      _client.request('GET', '/growth/assess', query: query);

}

/// The `hcForAge` routes.
class HcForAgeApi {
  HcForAgeApi(this._client);
  final ChakudyaClient _client;

  /// Classify head circumference-for-age, birth to 5 years
  ///
  /// `GET /hc-for-age/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `hc_cm`, `hc_mm`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/hc-for-age/classify', query: query);

  /// List WHO head circumference-for-age rows (cm, with L/M/S)
  ///
  /// `GET /hc-for-age`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/hc-for-age', query: query);

}

/// The `hcVelocity` routes.
class HcVelocityApi {
  HcVelocityApi(this._client);
  final ChakudyaClient _client;

  /// Classify a 6-month head circumference increment (birth to 24 months)
  ///
  /// `GET /hc-velocity/classify`
  ///
  /// Query: `sex` (needed), `start_age_months` (needed), `end_age_months`, `increment_cm`, `hc_start_cm`, `hc_end_cm`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/hc-velocity/classify', query: query);

  /// List WHO 6-month head circumference increment rows (-3SD to +3SD, cm)
  ///
  /// `GET /hc-velocity`
  ///
  /// Query: `sex`, `start_age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/hc-velocity', query: query);

}

/// The `health` routes.
class HealthApi {
  HealthApi(this._client);
  final ChakudyaClient _client;

  /// Upstream service health check
  ///
  /// `GET /health`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/health', query: query);

}

/// The `history` routes.
class HistoryApi {
  HistoryApi(this._client);
  final ChakudyaClient _client;

  /// Log a view
  ///
  /// `POST /history`
  Future<dynamic> create({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/history', body: body, query: query);

  /// Recently viewed, most recent first
  ///
  /// `GET /history`
  ///
  /// Query: `user_id` (needed), `resource_type`, `limit`, `offset`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/history', query: query);

}

/// The `ingredients` routes.
class IngredientsApi {
  IngredientsApi(this._client);
  final ChakudyaClient _client;

  /// Parse free-text ingredients into structured items
  ///
  /// `POST /ingredients/parse`
  Future<dynamic> parse({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/ingredients/parse', body: body, query: query);

}

/// The `lengthHeightForAge` routes.
class LengthHeightForAgeApi {
  LengthHeightForAgeApi(this._client);
  final ChakudyaClient _client;

  /// Classify length/height-for-age (stunting), birth to 19 years
  ///
  /// `GET /length-height-for-age/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `length_cm`, `height_cm`, `length_mm`, `measured`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/length-height-for-age/classify', query: query);

  /// List WHO length/height-for-age rows (cm, with L/M/S)
  ///
  /// `GET /length-height-for-age`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/length-height-for-age', query: query);

}

/// The `lengthVelocity` routes.
class LengthVelocityApi {
  LengthVelocityApi(this._client);
  final ChakudyaClient _client;

  /// Classify a 6-month length increment (birth to 24 months)
  ///
  /// `GET /length-velocity/classify`
  ///
  /// Query: `sex` (needed), `start_age_months` (needed), `end_age_months`, `increment_cm`, `length_start_cm`, `length_end_cm`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/length-velocity/classify', query: query);

  /// List WHO 6-month length increment rows (-3SD to +3SD, cm)
  ///
  /// `GET /length-velocity`
  ///
  /// Query: `sex`, `start_age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/length-velocity', query: query);

}

/// The `log` routes.
class LogApi {
  LogApi(this._client);
  final ChakudyaClient _client;

  /// Log a food diary entry
  ///
  /// `POST /log`
  Future<dynamic> create({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/log', body: body, query: query);

  /// Get a food log entry by id
  ///
  /// `GET /log/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/log/${_inPath(id)}', query: query);

  /// List nutrition diary entries
  ///
  /// `GET /log`
  ///
  /// Query: `user_id` (needed), `date`, `limit`, `offset`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/log', query: query);

  /// Delete a food log entry
  ///
  /// `DELETE /log/{id}`
  ///
  /// Query: `user_id` (needed)
  Future<dynamic> remove(Object id, {Map<String, dynamic>? query}) =>
      _client.request('DELETE', '/log/${_inPath(id)}', query: query);

  /// Daily or weekly calorie totals for a user
  ///
  /// `GET /log/summary`
  ///
  /// Query: `user_id` (needed), `period`, `date`
  Future<dynamic> summary({Map<String, dynamic>? query}) =>
      _client.request('GET', '/log/summary', query: query);

}

/// The `longitudinal` routes.
class LongitudinalApi {
  LongitudinalApi(this._client);
  final ChakudyaClient _client;

  /// Follow one participant's nutrition outcomes over repeated visits
  ///
  /// `POST /longitudinal/analyse`
  Future<dynamic> analyse({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/longitudinal/analyse', body: body, query: query);

  /// Analyse a cohort's nutrition outcomes over follow-up
  ///
  /// `POST /longitudinal/cohort`
  Future<dynamic> cohort({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/longitudinal/cohort', body: body, query: query);

  /// Request fields, variables, condition definitions, pattern rules, thresholds and limits
  ///
  /// `GET /longitudinal/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/longitudinal/reference', query: query);

}

/// The `malnutrition` routes.
class MalnutritionApi {
  MalnutritionApi(this._client);
  final ChakudyaClient _client;

  /// Population-level malnutrition indicators from survey or study records
  ///
  /// `POST /malnutrition/analyse`
  Future<dynamic> analyse({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/malnutrition/analyse', body: body, query: query);

  /// Case definitions, thresholds and limits
  ///
  /// `GET /malnutrition/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/malnutrition/reference', query: query);

}

/// The `mealPlan` routes.
class MealPlanApi {
  MealPlanApi(this._client);
  final ChakudyaClient _client;

  /// Generate a Malawian meal plan sized to energy and macronutrient targets
  ///
  /// `POST /meal-plan/generate`
  Future<dynamic> generate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/meal-plan/generate', body: body, query: query);

  /// Meal plan inputs, portion limits, meal patterns and food selection rules
  ///
  /// `GET /meal-plan/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/meal-plan/reference', query: query);

}

/// The `meals` routes.
class MealsApi {
  MealsApi(this._client);
  final ChakudyaClient _client;

  /// Analyze a meal's macro split, food groups, and (optionally) targets
  ///
  /// `POST /meals/analyze`
  Future<dynamic> analyze({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/meals/analyze', body: body, query: query);

}

/// The `measures` routes.
class MeasuresApi {
  MeasuresApi(this._client);
  final ChakudyaClient _client;

  /// Unit to unit, no food
  ///
  /// `GET /measures/convert`
  ///
  /// Query: `amount`, `from` (needed), `to`
  Future<dynamic> convert({Map<String, dynamic>? query}) =>
      _client.request('GET', '/measures/convert', query: query);

  /// Every unit, the printed reference tables and the scoop sizes
  ///
  /// `GET /measures`
  ///
  /// Query: `section`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/measures', query: query);

}

/// The `memory` routes.
class MemoryApi {
  MemoryApi(this._client);
  final ChakudyaClient _client;

  /// Recall (deprecated - use POST, same params as query string)
  ///
  /// `GET /memory/recall`
  ///
  /// Query: `session_id` (needed), `query` (needed), `top_k`
  Future<dynamic> getRecall({Map<String, dynamic>? query}) =>
      _client.request('GET', '/memory/recall', query: query);

  /// Recall top-K relevant memory rows for a session
  ///
  /// `POST /memory/recall`
  Future<dynamic> recall(String sessionId, String query, {int topK = 5}) =>
      _client.post('/memory/recall',
          body: {'session_id': sessionId, 'query': query, 'top_k': topK});

  /// Write a raw memory fact
  ///
  /// `POST /memory/write`
  Future<dynamic> write(String sessionId, String content,
          {String kind = 'fact', String? patientLabel}) =>
      _client.post('/memory/write', body: {
        'session_id': sessionId,
        'content': content,
        'kind': kind,
        if (patientLabel != null) 'patient_label': patientLabel,
      });

}

/// The `micronutrients` routes.
class MicronutrientsApi {
  MicronutrientsApi(this._client);
  final ChakudyaClient _client;

  /// Micronutrient intake assessment against the DRI
  ///
  /// `POST /micronutrients/assess`
  Future<dynamic> assess({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/micronutrients/assess', body: body, query: query);

  /// Micronutrients covered and the adequacy rules
  ///
  /// `GET /micronutrients/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/micronutrients/reference', query: query);

  /// Vitamin and mineral requirements by life stage
  ///
  /// `GET /micronutrients/requirements`
  ///
  /// Query: `age`, `sex`, `life_stage`, `life_stage_type`, `group`
  Future<dynamic> requirements({Map<String, dynamic>? query}) =>
      _client.request('GET', '/micronutrients/requirements', query: query);

}

/// The `muac` routes.
class MuacApi {
  MuacApi(this._client);
  final ChakudyaClient _client;

  /// Classify MUAC with fixed age-group cut-offs (6 months to adult)
  ///
  /// `GET /muac/classify`
  ///
  /// Query: `age_months` (needed), `muac_cm`, `muac_mm`, `scheme`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/muac/classify', query: query);

}

/// The `muacForAge` routes.
class MuacForAgeApi {
  MuacForAgeApi(this._client);
  final ChakudyaClient _client;

  /// Classify arm circumference (MUAC) for age, 3 to 60 months
  ///
  /// `GET /muac-for-age/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `muac_cm`, `muac_mm`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/muac-for-age/classify', query: query);

  /// List WHO arm circumference-for-age rows (cm, with L/M/S)
  ///
  /// `GET /muac-for-age`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/muac-for-age', query: query);

}

/// The `ncp` routes.
class NcpApi {
  NcpApi(this._client);
  final ChakudyaClient _client;

  /// Find a Nutrition Care Process term by its words or its code
  ///
  /// `GET /ncp/search`
  ///
  /// Query: `q` (needed), `step`
  Future<dynamic> search({Map<String, dynamic>? query}) =>
      _client.request('GET', '/ncp/search', query: query);

  /// One Nutrition Care Process term by its code
  ///
  /// `GET /ncp/terms/{code}`
  Future<dynamic> term(Object code, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/ncp/terms/${_inPath(code)}', query: query);

}

/// The `nfpe` routes.
class NfpeApi {
  NfpeApi(this._client);
  final ChakudyaClient _client;

  /// The six Academy/ASPEN malnutrition characteristics
  ///
  /// `GET /nfpe/aspen`
  ///
  /// Query: `context`
  Future<dynamic> aspen({Map<String, dynamic>? query}) =>
      _client.request('GET', '/nfpe/aspen', query: query);

  /// Abnormal findings by body system with possible etiologies
  ///
  /// `GET /nfpe/findings`
  ///
  /// Query: `system`, `q`, `etiology`
  Future<dynamic> findings({Map<String, dynamic>? query}) =>
      _client.request('GET', '/nfpe/findings', query: query);

  /// Interpret NFPE site gradings, Academy/ASPEN characteristics and observed findings
  ///
  /// `POST /nfpe/interpret`
  Future<dynamic> interpret({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/nfpe/interpret', body: body, query: query);

  /// The stored NFPE reference rows, summarised
  ///
  /// `GET /nfpe/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/nfpe/reference', query: query);

  /// How to examine and grade each fat, muscle and fluid site
  ///
  /// `GET /nfpe/sites`
  ///
  /// Query: `domain`
  Future<dynamic> sites({Map<String, dynamic>? query}) =>
      _client.request('GET', '/nfpe/sites', query: query);

  /// Normal findings for each body system
  ///
  /// `GET /nfpe/systems`
  Future<dynamic> systems({Map<String, dynamic>? query}) =>
      _client.request('GET', '/nfpe/systems', query: query);

}

/// The `packaged` routes.
class PackagedApi {
  PackagedApi(this._client);
  final ChakudyaClient _client;

  /// One packaged food by its id
  ///
  /// `GET /packaged/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/packaged/${_inPath(id)}', query: query);

  /// List packaged/branded foods
  ///
  /// `GET /packaged`
  ///
  /// Query: `barcode`, `search`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/packaged', query: query);

  /// Submit a packaged food via photo
  ///
  /// `POST /packaged/scan`
  Future<dynamic> scan(List<String> images) =>
      _client.post('/packaged/scan', body: {'images': images});

  /// Submit a packaged food
  ///
  /// `POST /packaged/submit`
  Future<dynamic> submit(Map<String, dynamic> body) =>
      _client.post('/packaged/submit', body: body);

}

/// The `paediatric` routes.
class PaediatricApi {
  PaediatricApi(this._client);
  final ChakudyaClient _client;

  /// Catch-up growth energy and protein
  ///
  /// `POST /paediatric/catch-up`
  Future<dynamic> catchUp({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/catch-up', body: body, query: query);

  /// Paediatric energy requirements
  ///
  /// `POST /paediatric/energy`
  Future<dynamic> energy({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/energy', body: body, query: query);

  /// Age-specific enteral feed calculations
  ///
  /// `POST /paediatric/enteral-feeds`
  Future<dynamic> enteralFeeds({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/enteral-feeds', body: body, query: query);

  /// Paediatric maintenance fluid, Holliday-Segar
  ///
  /// `POST /paediatric/fluid`
  Future<dynamic> fluid({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/fluid', body: body, query: query);

  /// Growth velocity against the reference
  ///
  /// `POST /paediatric/growth-velocity`
  Future<dynamic> growthVelocity({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/growth-velocity', body: body, query: query);

  /// Paediatric nutrition plan in one call
  ///
  /// `POST /paediatric/plan`
  Future<dynamic> plan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/plan', body: body, query: query);

  /// Preterm infant requirements and growth monitoring
  ///
  /// `POST /paediatric/preterm`
  Future<dynamic> preterm({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/preterm', body: body, query: query);

  /// Paediatric protein requirements
  ///
  /// `POST /paediatric/protein`
  Future<dynamic> protein({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/paediatric/protein', body: body, query: query);

  /// Paediatric reference tables and their sources
  ///
  /// `GET /paediatric/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/paediatric/reference', query: query);

}

/// The `pregnancy` routes.
class PregnancyApi {
  PregnancyApi(this._client);
  final ChakudyaClient _client;

  /// Pregnancy lab and clinical screens
  ///
  /// `POST /pregnancy/assess`
  Future<dynamic> assess({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/pregnancy/assess', body: body, query: query);

  /// Gestational age, trimester and due date
  ///
  /// `POST /pregnancy/gestational-age`
  Future<dynamic> gestationalAge({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/pregnancy/gestational-age', body: body, query: query);

  /// Pregnancy or lactation nutrition plan
  ///
  /// `POST /pregnancy/plan`
  Future<dynamic> plan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/pregnancy/plan', body: body, query: query);

  /// Pregnancy and lactation reference tables
  ///
  /// `GET /pregnancy/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/pregnancy/reference', query: query);

  /// Pre-pregnancy BMI category and gestational weight gain
  ///
  /// `POST /pregnancy/weight-gain`
  Future<dynamic> weightGain({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/pregnancy/weight-gain', body: body, query: query);

}

/// The `rag` routes.
class RagApi {
  RagApi(this._client);
  final ChakudyaClient _client;

  /// RAG Search Orchestrator
  ///
  /// `POST /rag/ask`
  Future<dynamic> ask({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/rag/ask', body: body, query: query);

  /// Raw semantic retrieval
  ///
  /// `POST /rag/retrieve`
  Future<dynamic> retrieve(String query, {String context = 'both', int topK = 5}) =>
      _client.post('/rag/retrieve', body: {'query': query, 'context': context, 'top_k': topK});

}

/// The `recipes` routes.
class RecipesApi {
  RecipesApi(this._client);
  final ChakudyaClient _client;

  /// Compute total and per-serving nutrition for a recipe
  ///
  /// `POST /recipes/calculate`
  Future<dynamic> calculate({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/recipes/calculate', body: body, query: query);

}

/// The `refeeding` routes.
class RefeedingApi {
  RefeedingApi(this._client);
  final ChakudyaClient _client;

  /// Refeeding initiation and advancement (ASPEN Tables 6 and 7)
  ///
  /// `POST /refeeding/initiation`
  Future<dynamic> initiation({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/refeeding/initiation', body: body, query: query);

  /// Stored refeeding reference values
  ///
  /// `GET /refeeding/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/refeeding/reference', query: query);

  /// Refeeding risk, adults (ASPEN Table 3)
  ///
  /// `POST /refeeding/risk-adult`
  Future<dynamic> riskAdult({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/refeeding/risk-adult', body: body, query: query);

  /// Refeeding risk, paediatric (ASPEN Table 5)
  ///
  /// `POST /refeeding/risk-pediatric`
  Future<dynamic> riskPediatric({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/refeeding/risk-pediatric', body: body, query: query);

  /// Refeeding syndrome severity (ASPEN definition)
  ///
  /// `POST /refeeding/severity`
  Future<dynamic> severity({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/refeeding/severity', body: body, query: query);

}

/// The `renal` routes.
class RenalApi {
  RenalApi(this._client);
  final ChakudyaClient _client;

  /// One renal food by its id
  ///
  /// `GET /renal/{id}`
  Future<dynamic> get(Object id, {Map<String, dynamic>? query}) =>
      _client.request('GET', '/renal/${_inPath(id)}', query: query);

  /// List renal foods
  ///
  /// `GET /renal`
  ///
  /// Query: `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/renal', query: query);

}

/// The `renalNutrition` routes.
class RenalNutritionApi {
  RenalNutritionApi(this._client);
  final ChakudyaClient _client;

  /// Dialysis adequacy
  ///
  /// `POST /renal-nutrition/adequacy`
  Future<dynamic> adequacy({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/adequacy', body: body, query: query);

  /// Emergency dialysis diet plan
  ///
  /// `GET /renal-nutrition/emergency-diet`
  Future<dynamic> emergencyDiet({Map<String, dynamic>? query}) =>
      _client.request('GET', '/renal-nutrition/emergency-diet', query: query);

  /// Renal targets linked to the food exchange list
  ///
  /// `POST /renal-nutrition/food-plan`
  Future<dynamic> foodPlan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/food-plan', body: body, query: query);

  /// Blood values with diet actions
  ///
  /// `POST /renal-nutrition/labs`
  Future<dynamic> labs({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/labs', body: body, query: query);

  /// Renal nutrition plan in one call
  ///
  /// `POST /renal-nutrition/plan`
  Future<dynamic> plan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/plan', body: body, query: query);

  /// Renal nutrition reference tables
  ///
  /// `GET /renal-nutrition/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/renal-nutrition/reference', query: query);

  /// Nutrient targets by CKD status
  ///
  /// `POST /renal-nutrition/requirements`
  Future<dynamic> requirements({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/requirements', body: body, query: query);

  /// eGFR and CKD stage
  ///
  /// `POST /renal-nutrition/stage`
  Future<dynamic> stage({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/renal-nutrition/stage', body: body, query: query);

}

/// The `research` routes.
class ResearchApi {
  ResearchApi(this._client);
  final ChakudyaClient _client;

  /// Convert one nutrition value between units, with a plausibility check
  ///
  /// `POST /research/convert`
  Future<dynamic> convert({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/research/convert', body: body, query: query);

  /// Standardise nutrition variables across one or several clinical studies
  ///
  /// `POST /research/harmonise`
  Future<dynamic> harmonise({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/research/harmonise', body: body, query: query);

  /// Matching rules, unit factors, diagnosis concepts and outcome definitions
  ///
  /// `GET /research/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/research/reference', query: query);

  /// Data dictionary of standardised variables
  ///
  /// `GET /research/variables`
  ///
  /// Query: `domain`, `q`, `name`
  Future<dynamic> variables({Map<String, dynamic>? query}) =>
      _client.request('GET', '/research/variables', query: query);

}

/// The `sports` routes.
class SportsApi {
  SportsApi(this._client);
  final ChakudyaClient _client;

  /// Fat mass, lean mass, lowest safe weight and weekly rates
  ///
  /// `POST /sports/body-composition`
  Future<dynamic> bodyComposition({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/body-composition', body: body, query: query);

  /// Athlete energy requirement (Cunningham REE, Box 23.2)
  ///
  /// `POST /sports/energy`
  Future<dynamic> energy({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/energy', body: body, query: query);

  /// Carbohydrate before, during and after exercise
  ///
  /// `POST /sports/fuel-timing`
  Future<dynamic> fuelTiming({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/fuel-timing', body: body, query: query);

  /// Hydration: body-mass loss, rehydration, in-exercise fluid and sodium
  ///
  /// `POST /sports/hydration`
  Future<dynamic> hydration({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/hydration', body: body, query: query);

  /// Athlete macronutrient targets (g/kg by training profile)
  ///
  /// `POST /sports/macros`
  Future<dynamic> macros({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/macros', body: body, query: query);

  /// One-athlete sports nutrition plan
  ///
  /// `POST /sports/plan`
  Future<dynamic> plan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/plan', body: body, query: query);

  /// Sports nutrition reference tables and known chapter issues
  ///
  /// `GET /sports/reference`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/sports/reference', query: query);

  /// Weight-based supplement doses from Table 23.4
  ///
  /// `POST /sports/supplement-dose`
  Future<dynamic> supplementDose({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/sports/supplement-dose', body: body, query: query);

}

/// The `stressFactors` routes.
class StressFactorsApi {
  StressFactorsApi(this._client);
  final ChakudyaClient _client;

  /// 24-hour energy expenditure adjustment factors
  ///
  /// `GET /stress-factors/adjustments`
  Future<dynamic> adjustments({Map<String, dynamic>? query}) =>
      _client.request('GET', '/stress-factors/adjustments', query: query);

  /// Clinical stress factors (Barak et al, 2002)
  ///
  /// `GET /stress-factors/conditions`
  ///
  /// Query: `condition_key`
  Future<dynamic> conditions({Map<String, dynamic>? query}) =>
      _client.request('GET', '/stress-factors/conditions', query: query);

  /// Fever adjustment of a baseline REE
  ///
  /// `POST /stress-factors/fever`
  Future<dynamic> fever({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/stress-factors/fever', body: body, query: query);

  /// Harris-Benedict BEE with optional stress, adjustment and temperature factors
  ///
  /// `POST /stress-factors/harris-benedict`
  Future<dynamic> harrisBenedict({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/stress-factors/harris-benedict', body: body, query: query);

  /// Stored stress factor reference values
  ///
  /// `GET /stress-factors/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/stress-factors/reference', query: query);

}

/// The `weightForAge` routes.
class WeightForAgeApi {
  WeightForAgeApi(this._client);
  final ChakudyaClient _client;

  /// Classify weight-for-age (underweight), birth to 10 years
  ///
  /// `GET /weight-for-age/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `weight_kg`, `weight_g`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-for-age/classify', query: query);

  /// List WHO weight-for-age rows (kg, with L/M/S)
  ///
  /// `GET /weight-for-age`
  ///
  /// Query: `sex`, `age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-for-age', query: query);

}

/// The `weightForLengthHeight` routes.
class WeightForLengthHeightApi {
  WeightForLengthHeightApi(this._client);
  final ChakudyaClient _client;

  /// Classify weight-for-length/height (wasting), birth to 5 years
  ///
  /// `GET /weight-for-length-height/classify`
  ///
  /// Query: `sex` (needed), `age_months` (needed), `weight_kg`, `weight_g`, `length_cm`, `height_cm`, `length_mm`, `measured`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-for-length-height/classify', query: query);

  /// List WHO weight-for-length/height rows (kg, with L/M/S)
  ///
  /// `GET /weight-for-length-height`
  ///
  /// Query: `sex`, `measured`, `length_height_cm`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-for-length-height', query: query);

}

/// The `weightManagement` routes.
class WeightManagementApi {
  WeightManagementApi(this._client);
  final ChakudyaClient _client;

  /// Assess weight status: BMI class, disease risk, metabolic syndrome, treatment options
  ///
  /// `POST /weight-management/assess`
  Future<dynamic> assess({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/weight-management/assess', body: body, query: query);

  /// Bariatric diet stages and supplementation (Tables 21.9 and 21.10)
  ///
  /// `GET /weight-management/bariatric`
  ///
  /// Query: `procedure` (needed), `sex`, `childbearing_age`, `pregnant`
  Future<dynamic> bariatric({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-management/bariatric', query: query);

  /// Classify a daily macronutrient pattern
  ///
  /// `POST /weight-management/diet-pattern`
  Future<dynamic> dietPattern({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/weight-management/diet-pattern', body: body, query: query);

  /// Weight-gain plan for underweight adults
  ///
  /// `POST /weight-management/gain-plan`
  Future<dynamic> gainPlan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/weight-management/gain-plan', body: body, query: query);

  /// Weight-loss plan: intake, expected rate, goal weights
  ///
  /// `POST /weight-management/loss-plan`
  Future<dynamic> lossPlan({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/weight-management/loss-plan', body: body, query: query);

  /// Track progress from weigh-ins
  ///
  /// `POST /weight-management/progress`
  Future<dynamic> progress({Map<String, dynamic>? body, Map<String, dynamic>? query}) =>
      _client.request('POST', '/weight-management/progress', body: body, query: query);

  /// Weight management reference tables
  ///
  /// `GET /weight-management/reference`
  ///
  /// Query: `section`
  Future<dynamic> reference({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-management/reference', query: query);

}

/// The `weightVelocity` routes.
class WeightVelocityApi {
  WeightVelocityApi(this._client);
  final ChakudyaClient _client;

  /// Classify a 6-month weight increment (birth to 24 months)
  ///
  /// `GET /weight-velocity/classify`
  ///
  /// Query: `sex` (needed), `start_age_months` (needed), `end_age_months`, `increment_g`, `weight_start_kg`, `weight_end_kg`
  Future<dynamic> classify({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-velocity/classify', query: query);

  /// List WHO 6-month weight increment rows (grams, with L/M/S/Delta)
  ///
  /// `GET /weight-velocity`
  ///
  /// Query: `sex`, `start_age_months`, `limit`, `offset`, `cursor`
  Future<dynamic> list({Map<String, dynamic>? query}) =>
      _client.request('GET', '/weight-velocity', query: query);

}

/// The groups, mixed into [ChakudyaClient].
mixin ChakudyaGroups {
  ChakudyaClient get _self => this as ChakudyaClient;

  late final ActivityEnergyApi activityEnergy = ActivityEnergyApi(_self);
  late final BatchApi batch = BatchApi(_self);
  late final BiochemistryApi biochemistry = BiochemistryApi(_self);
  late final BmiForAgeApi bmiForAge = BmiForAgeApi(_self);
  late final BmiForAgeUnder5Api bmiForAgeUnder5 = BmiForAgeUnder5Api(_self);
  late final BurnsApi burns = BurnsApi(_self);
  late final CarbCountingApi carbCounting = CarbCountingApi(_self);
  late final CarePlanApi carePlan = CarePlanApi(_self);
  late final CriticalCareApi criticalCare = CriticalCareApi(_self);
  late final DataQualityApi dataQuality = DataQualityApi(_self);
  late final DiabetesApi diabetes = DiabetesApi(_self);
  late final DietaryAssessmentApi dietaryAssessment = DietaryAssessmentApi(_self);
  late final DriApi dri = DriApi(_self);
  late final DrugInteractionsApi drugInteractions = DrugInteractionsApi(_self);
  late final EnergyApi energy = EnergyApi(_self);
  late final EnteralNutritionApi enteralNutrition = EnteralNutritionApi(_self);
  late final EpidemiologyApi epidemiology = EpidemiologyApi(_self);
  late final ExchangeApi exchange = ExchangeApi(_self);
  late final ExportApi export = ExportApi(_self);
  late final FavoritesApi favorites = FavoritesApi(_self);
  late final FentonPretermApi fentonPreterm = FentonPretermApi(_self);
  late final FhirApi fhir = FhirApi(_self);
  late final FoodsApi foods = FoodsApi(_self);
  late final FormulasApi formulas = FormulasApi(_self);
  late final GlycaemicIndexApi glycaemicIndex = GlycaemicIndexApi(_self);
  late final GrowthApi growth = GrowthApi(_self);
  late final HcForAgeApi hcForAge = HcForAgeApi(_self);
  late final HcVelocityApi hcVelocity = HcVelocityApi(_self);
  late final HealthApi health = HealthApi(_self);
  late final HistoryApi history = HistoryApi(_self);
  late final IngredientsApi ingredients = IngredientsApi(_self);
  late final LengthHeightForAgeApi lengthHeightForAge = LengthHeightForAgeApi(_self);
  late final LengthVelocityApi lengthVelocity = LengthVelocityApi(_self);
  late final LogApi log = LogApi(_self);
  late final LongitudinalApi longitudinal = LongitudinalApi(_self);
  late final MalnutritionApi malnutrition = MalnutritionApi(_self);
  late final MealPlanApi mealPlan = MealPlanApi(_self);
  late final MealsApi meals = MealsApi(_self);
  late final MeasuresApi measures = MeasuresApi(_self);
  late final MemoryApi memory = MemoryApi(_self);
  late final MicronutrientsApi micronutrients = MicronutrientsApi(_self);
  late final MuacApi muac = MuacApi(_self);
  late final MuacForAgeApi muacForAge = MuacForAgeApi(_self);
  late final NcpApi ncp = NcpApi(_self);
  late final NfpeApi nfpe = NfpeApi(_self);
  late final PackagedApi packaged = PackagedApi(_self);
  late final PaediatricApi paediatric = PaediatricApi(_self);
  late final PregnancyApi pregnancy = PregnancyApi(_self);
  late final RagApi rag = RagApi(_self);
  late final RecipesApi recipes = RecipesApi(_self);
  late final RefeedingApi refeeding = RefeedingApi(_self);
  late final RenalApi renal = RenalApi(_self);
  late final RenalNutritionApi renalNutrition = RenalNutritionApi(_self);
  late final ResearchApi research = ResearchApi(_self);
  late final SportsApi sports = SportsApi(_self);
  late final StressFactorsApi stressFactors = StressFactorsApi(_self);
  late final WeightForAgeApi weightForAge = WeightForAgeApi(_self);
  late final WeightForLengthHeightApi weightForLengthHeight = WeightForLengthHeightApi(_self);
  late final WeightManagementApi weightManagement = WeightManagementApi(_self);
  late final WeightVelocityApi weightVelocity = WeightVelocityApi(_self);

  /// The API takes both spellings.
  PaediatricApi get pediatric => paediatric;
}
