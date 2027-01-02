"""The groups of routes. Made by clients/generate.py. Do not edit it by hand."""

import urllib.parse


def _in_path(value):
    if value is None or value == "":
        raise ValueError("missing path parameter")
    return urllib.parse.quote(str(value), safe="")


class Group:
    def __init__(self, client):
        self._client = client

    def _send(self, method, path, body=None, params=None, query=None):
        return self._client.request(method, path, {**(params or {}), **(query or {})}, body)


class ActivityEnergy(Group):
    def calculate(self, body=None, params=None, **query):
        """Energy spent on one or more activities

        POST /activity-energy/calculate
        """
        return self._send("POST", "/activity-energy/calculate", body, params, query)

    def list(self, params=None, **query):
        """Physical activity energy table (kcal per hour by body weight)

        GET /activity-energy
        Query: q, activity, weight_kg, weight_lb
        """
        return self._send("GET", "/activity-energy", None, params, query)


class Batch(Group):
    def create(self, body=None, params=None, **query):
        """Run several sub-requests in one round trip

        POST /batch
        """
        return self._send("POST", "/batch", body, params, query)


class Biochemistry(Group):
    def analytes(self, params=None, **query):
        """Analytes the biochemistry endpoints know

        GET /biochemistry/analytes
        Query: set, q
        """
        return self._send("GET", "/biochemistry/analytes", None, params, query)

    def interpret(self, body=None, params=None, **query):
        """Interpret one or more lab results as low, normal, high or a category

        POST /biochemistry/interpret
        """
        return self._send("POST", "/biochemistry/interpret", body, params, query)

    def lookup(self, params=None, **query):
        """Reference range(s) that apply to a patient for one analyte

        GET /biochemistry/lookup
        Query: analyte (needed), age_years, age_months, age_days, sex, unit, altitude, method, sample, cvd_risk, diabetes_target, elderly, premature
        """
        return self._send("GET", "/biochemistry/lookup", None, params, query)

    def reference(self, params=None, **query):
        """The stored biochemistry reference rows

        GET /biochemistry/reference
        Query: set, section
        """
        return self._send("GET", "/biochemistry/reference", None, params, query)


class BmiForAge(Group):
    def classify(self, params=None, **query):
        """Classify BMI-for-age for a child or adolescent (5y 1m to 19y 0m)

        GET /bmi-for-age/classify
        Query: sex (needed), age_months (needed), bmi, weight_kg, height_cm
        """
        return self._send("GET", "/bmi-for-age/classify", None, params, query)

    def list(self, params=None, **query):
        """List BMI-for-age reference rows (-3SD to +3SD cut-offs)

        GET /bmi-for-age
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/bmi-for-age", None, params, query)


class BmiForAgeUnder5(Group):
    def classify(self, params=None, **query):
        """Classify BMI-for-age, birth to 5 years

        GET /bmi-for-age-under-5/classify
        Query: sex (needed), age_months (needed), bmi, weight_kg, weight_g, length_cm, height_cm, length_mm, measured
        """
        return self._send("GET", "/bmi-for-age-under-5/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO BMI-for-age rows, birth to 5 years (kg/m2, with L/M/S)

        GET /bmi-for-age-under-5
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/bmi-for-age-under-5", None, params, query)


class Burns(Group):
    def energy(self, body=None, params=None, **query):
        """Burn energy requirement, Toronto (adult) or weight-only Schofield (child)

        POST /burns/energy
        """
        return self._send("POST", "/burns/energy", body, params, query)

    def fluid_resuscitation(self, body=None, params=None, **query):
        """Burn resuscitation fluid, Parkland formula

        POST /burns/fluid-resuscitation
        """
        return self._send("POST", "/burns/fluid-resuscitation", body, params, query)

    def glycemic_targets(self, body=None, params=None, **query):
        """Burn carbohydrate ceiling and glucose targets

        POST /burns/glycemic-targets
        """
        return self._send("POST", "/burns/glycemic-targets", body, params, query)

    def indirect_calorimetry(self, body=None, params=None, **query):
        """REE from indirect calorimetry, modified Weir

        POST /burns/indirect-calorimetry
        """
        return self._send("POST", "/burns/indirect-calorimetry", body, params, query)

    def maintenance_fluid(self, body=None, params=None, **query):
        """Paediatric maintenance fluid, Holliday-Segar

        POST /burns/maintenance-fluid
        """
        return self._send("POST", "/burns/maintenance-fluid", body, params, query)

    def micronutrients(self, body=None, params=None, **query):
        """Burn micronutrient dosing guidance

        POST /burns/micronutrients
        """
        return self._send("POST", "/burns/micronutrients", body, params, query)

    def nitrogen_balance(self, body=None, params=None, **query):
        """Burn nitrogen balance

        POST /burns/nitrogen-balance
        """
        return self._send("POST", "/burns/nitrogen-balance", body, params, query)

    def pediatric_equations(self, body=None, params=None, **query):
        """Paediatric burn predictive equations side by side

        POST /burns/pediatric-equations
        """
        return self._send("POST", "/burns/pediatric-equations", body, params, query)

    def pharmacology(self, body=None, params=None, **query):
        """Burn hypermetabolism drug dosing reference

        POST /burns/pharmacology
        """
        return self._send("POST", "/burns/pharmacology", body, params, query)

    def protein(self, body=None, params=None, **query):
        """Burn protein requirement

        POST /burns/protein
        """
        return self._send("POST", "/burns/protein", body, params, query)

    def reference(self, params=None, **query):
        """Stored burn reference values

        GET /burns/reference
        Query: section
        """
        return self._send("GET", "/burns/reference", None, params, query)


class CarbCounting(Group):
    def carbohydrate_content(self, body=None, params=None, **query):
        """Carbohydrate in a weighed portion, or the portion weight for a carbohydrate target

        POST /carb-counting/carbohydrate-content
        """
        return self._send("POST", "/carb-counting/carbohydrate-content", body, params, query)

    def dose_adjustment(self, params=None, **query):
        """Stepwise carbohydrate counting and dose adjustment

        GET /carb-counting/dose-adjustment
        Query: section
        """
        return self._send("GET", "/carb-counting/dose-adjustment", None, params, query)

    def foods(self, params=None, **query):
        """Food groups that do and do not affect blood glucose

        GET /carb-counting/foods
        Query: list
        """
        return self._send("GET", "/carb-counting/foods", None, params, query)

    def handy_measures(self, params=None, **query):
        """Handy carbohydrate measures and weighing rules

        GET /carb-counting/handy-measures
        """
        return self._send("GET", "/carb-counting/handy-measures", None, params, query)

    def insulin_dose(self, body=None, params=None, **query):
        """Mealtime quick-acting insulin dose, carbohydrate plus optional correction

        POST /carb-counting/insulin-dose
        """
        return self._send("POST", "/carb-counting/insulin-dose", body, params, query)

    def insulin_types(self, params=None, **query):
        """Background and quick-acting insulin types

        GET /carb-counting/insulin-types
        Query: category
        """
        return self._send("GET", "/carb-counting/insulin-types", None, params, query)

    def reference(self, params=None, **query):
        """Stored carb counting reference values

        GET /carb-counting/reference
        Query: section
        """
        return self._send("GET", "/carb-counting/reference", None, params, query)


class CarePlan(Group):
    def adime(self, body=None, params=None, **query):
        """One call from patient data to a finished ADIME note

        POST /care-plan/adime
        """
        return self._send("POST", "/care-plan/adime", body, params, query)

    def reference(self, params=None, **query):
        """Care plan inputs, outputs and limits

        GET /care-plan/reference
        """
        return self._send("GET", "/care-plan/reference", None, params, query)


class CriticalCare(Group):
    def carbohydrate(self, body=None, params=None, **query):
        """Carbohydrate requirement reference

        POST /critical-care/carbohydrate
        """
        return self._send("POST", "/critical-care/carbohydrate", body, params, query)

    def cho_fat_ratio(self, params=None, **query):
        """CHO:fat ratio of non-protein energy

        GET /critical-care/cho-fat-ratio
        """
        return self._send("GET", "/critical-care/cho-fat-ratio", None, params, query)

    def electrolytes(self, body=None, params=None, **query):
        """Phosphate, potassium and magnesium replacement reference

        POST /critical-care/electrolytes
        """
        return self._send("POST", "/critical-care/electrolytes", body, params, query)

    def fat(self, params=None, **query):
        """Fat requirement reference

        GET /critical-care/fat
        """
        return self._send("GET", "/critical-care/fat", None, params, query)

    def fluid(self, body=None, params=None, **query):
        """Adult ICU fluid reference range

        POST /critical-care/fluid
        """
        return self._send("POST", "/critical-care/fluid", body, params, query)

    def nitrogen_balance(self, body=None, params=None, **query):
        """Nitrogen output and stress grade (general ICU)

        POST /critical-care/nitrogen-balance
        """
        return self._send("POST", "/critical-care/nitrogen-balance", body, params, query)

    def npe_nitrogen_ratio(self, body=None, params=None, **query):
        """Non-protein energy to nitrogen ratio

        POST /critical-care/npe-nitrogen-ratio
        """
        return self._send("POST", "/critical-care/npe-nitrogen-ratio", body, params, query)

    def potassium_deficit(self, body=None, params=None, **query):
        """Total potassium deficit band from serum potassium

        POST /critical-care/potassium-deficit
        """
        return self._send("POST", "/critical-care/potassium-deficit", body, params, query)

    def propofol_fat(self, body=None, params=None, **query):
        """Propofol dose and fat delivered

        POST /critical-care/propofol-fat
        """
        return self._send("POST", "/critical-care/propofol-fat", body, params, query)

    def protein_by_stress(self, body=None, params=None, **query):
        """Protein by metabolic stress level

        POST /critical-care/protein-by-stress
        """
        return self._send("POST", "/critical-care/protein-by-stress", body, params, query)

    def reference(self, params=None, **query):
        """Critical care reference tables and known issues

        GET /critical-care/reference
        Query: section
        """
        return self._send("GET", "/critical-care/reference", None, params, query)


class DataQuality(Group):
    def audit(self, body=None, params=None, **query):
        """Audit a nutrition dataset for unit errors, implausible measurements and inconsistencies

        POST /data-quality/audit
        """
        return self._send("POST", "/data-quality/audit", body, params, query)

    def reference(self, params=None, **query):
        """What each check means, the screening bands and the limits

        GET /data-quality/reference
        Query: section
        """
        return self._send("GET", "/data-quality/reference", None, params, query)


class Diabetes(Group):
    def carb_count(self, body=None, params=None, **query):
        """Carbohydrate counting from a food label

        POST /diabetes/carb-count
        """
        return self._send("POST", "/diabetes/carb-count", body, params, query)

    def carb_plan(self, body=None, params=None, **query):
        """Carbohydrate prescription and distribution

        POST /diabetes/carb-plan
        """
        return self._send("POST", "/diabetes/carb-plan", body, params, query)

    def exchange_plan(self, body=None, params=None, **query):
        """Carbohydrate targets linked to the exchange list

        POST /diabetes/exchange-plan
        """
        return self._send("POST", "/diabetes/exchange-plan", body, params, query)

    def exercise(self, body=None, params=None, **query):
        """Extra carbohydrate for exercise

        POST /diabetes/exercise
        """
        return self._send("POST", "/diabetes/exercise", body, params, query)

    def glucose_targets(self, body=None, params=None, **query):
        """Glucose targets

        POST /diabetes/glucose-targets
        """
        return self._send("POST", "/diabetes/glucose-targets", body, params, query)

    def glycemic_load(self, body=None, params=None, **query):
        """Glycaemic load of foods and a meal

        POST /diabetes/glycemic-load
        """
        return self._send("POST", "/diabetes/glycemic-load", body, params, query)

    def hypoglycemia(self, body=None, params=None, **query):
        """Hypoglycaemia level and treatment steps

        POST /diabetes/hypoglycemia
        """
        return self._send("POST", "/diabetes/hypoglycemia", body, params, query)

    def insulin(self, body=None, params=None, **query):
        """Insulin-to-carbohydrate ratio, correction factor and dose

        POST /diabetes/insulin
        """
        return self._send("POST", "/diabetes/insulin", body, params, query)

    def plan(self, body=None, params=None, **query):
        """Glycaemic status, targets and carbohydrate plan

        POST /diabetes/plan
        """
        return self._send("POST", "/diabetes/plan", body, params, query)

    def reference(self, params=None, **query):
        """Diabetes nutrition reference tables

        GET /diabetes/reference
        Query: section
        """
        return self._send("GET", "/diabetes/reference", None, params, query)

    def status(self, body=None, params=None, **query):
        """Diagnosis category and estimated average glucose

        POST /diabetes/status
        """
        return self._send("POST", "/diabetes/status", body, params, query)


class DietaryAssessment(Group):
    def create(self, body=None, params=None, **query):
        """Dietary assessment - intake analysis, comparison with requirements, dietary gaps

        POST /dietary-assessment
        """
        return self._send("POST", "/dietary-assessment", body, params, query)

    def reference(self, params=None, **query):
        """Assessable nutrients, status definitions, accepted input and method notes

        GET /dietary-assessment/reference
        """
        return self._send("GET", "/dietary-assessment/reference", None, params, query)


class Dri(Group):
    def compare(self, body=None, params=None, **query):
        """Compare an actual day's intake against a life stage's RDA/AI targets

        POST /dri/compare
        """
        return self._send("POST", "/dri/compare", body, params, query)

    def life_stages(self, params=None, **query):
        """List every DRI life-stage group

        GET /dri/life-stages
        """
        return self._send("GET", "/dri/life-stages", None, params, query)

    def list(self, params=None, **query):
        """Look up EAR/RDA/AI/UL by life stage or age+sex

        GET /dri
        Query: life_stage, age, sex, life_stage_type, nutrient
        """
        return self._send("GET", "/dri", None, params, query)


class DrugInteractions(Group):
    def get(self, id, params=None, **query):
        """Get a drug-nutrient interaction entry by id

        GET /drug-interactions/{id}
        """
        return self._send("GET", f"/drug-interactions/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List drug-nutrient interaction entries

        GET /drug-interactions
        Query: category, severity, limit, offset, cursor
        """
        return self._send("GET", "/drug-interactions", None, params, query)

    def search(self, params=None, **query):
        """Keyword search across drug-nutrient interactions

        GET /drug-interactions/search
        Query: q (needed), scan_limit
        """
        return self._send("GET", "/drug-interactions/search", None, params, query)


class Energy(Group):
    def factors(self, params=None, **query):
        """Energy engine factors and reference tables

        GET /energy/factors
        """
        return self._send("GET", "/energy/factors", None, params, query)

    def food_energy(self, body=None, params=None, **query):
        """Food energy from macronutrients or an alcoholic drink

        POST /energy/food-energy
        """
        return self._send("POST", "/energy/food-energy", body, params, query)

    def requirements(self, body=None, params=None, **query):
        """Energy requirement estimate (REE, stress, activity, IOM equations)

        POST /energy/requirements
        """
        return self._send("POST", "/energy/requirements", body, params, query)


class EnteralNutrition(Group):
    def calculate(self, body=None, params=None, **query):
        """Tube feeding prescription calculator

        POST /enteral-nutrition/calculate
        """
        return self._send("POST", "/enteral-nutrition/calculate", body, params, query)

    def reference(self, params=None, **query):
        """Enteral nutrition steps, limits and request fields

        GET /enteral-nutrition/reference
        Query: section
        """
        return self._send("GET", "/enteral-nutrition/reference", None, params, query)


class Epidemiology(Group):
    def analyse(self, body=None, params=None, **query):
        """Prevalence, incidence, risk and odds ratios with confidence intervals from a research dataset

        POST /epidemiology/analyse
        """
        return self._send("POST", "/epidemiology/analyse", body, params, query)

    def counts(self, body=None, params=None, **query):
        """The same estimators from published or tabulated counts

        POST /epidemiology/counts
        """
        return self._send("POST", "/epidemiology/counts", body, params, query)

    def reference(self, params=None, **query):
        """Design rules, measure definitions, methods and limits

        GET /epidemiology/reference
        Query: section
        """
        return self._send("GET", "/epidemiology/reference", None, params, query)


class Exchange(Group):
    def get(self, id, params=None, **query):
        """One exchange list item by its id

        GET /exchange/{id}
        """
        return self._send("GET", f"/exchange/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List diabetes/renal exchange list entries

        GET /exchange
        Query: type, limit, offset, cursor
        """
        return self._send("GET", "/exchange", None, params, query)


class Export(Group):
    def dataset(self, body=None, params=None, **query):
        """De-identified, analysis-ready dataset files with dictionary, provenance and loaders

        POST /export/dataset
        """
        return self._send("POST", "/export/dataset", body, params, query)

    def reference(self, params=None, **query):
        """Request fields, de-identification rules, file layouts, naming, provenance and limits

        GET /export/reference
        Query: section
        """
        return self._send("GET", "/export/reference", None, params, query)

    def verify(self, body=None, params=None, **query):
        """Check files against the SHA-256 hashes in a provenance file

        POST /export/verify
        """
        return self._send("POST", "/export/verify", body, params, query)


class Favorites(Group):
    def create(self, body=None, params=None, **query):
        """Save a favorite

        POST /favorites
        """
        return self._send("POST", "/favorites", body, params, query)

    def list(self, params=None, **query):
        """List a user's favorites

        GET /favorites
        Query: user_id (needed), resource_type, limit, offset, cursor
        """
        return self._send("GET", "/favorites", None, params, query)

    def remove(self, params=None, **query):
        """Remove a favorite

        DELETE /favorites
        """
        return self._send("DELETE", "/favorites", None, params, query)


class FentonPreterm(Group):
    def chart(self, params=None, **query):
        """Server-rendered SVG growth chart (P3/P10/P50/P90/P97 curves)

        GET /fenton-preterm/chart
        Query: sex (needed), metric (needed), reference_year, points
        """
        return self._send("GET", "/fenton-preterm/chart", None, params, query)

    def classify(self, params=None, **query):
        """Classify a preterm infant measurement (weight, length, or head circumference)

        GET /fenton-preterm/classify
        Query: sex (needed), metric (needed), gest_age_weeks (needed), day, value (needed), reference_year
        """
        return self._send("GET", "/fenton-preterm/classify", None, params, query)

    def growth(self, body=None, params=None, **query):
        """Classify a series of same-metric measurements over time (trajectory + trend)

        POST /fenton-preterm/growth
        """
        return self._send("POST", "/fenton-preterm/growth", body, params, query)

    def profile(self, body=None, params=None, **query):
        """Classify weight, length, and head circumference together at one timepoint

        POST /fenton-preterm/profile
        """
        return self._send("POST", "/fenton-preterm/profile", body, params, query)

    def references(self, params=None, **query):
        """Static reference metadata (years, sexes, metrics, valid age ranges, citations, license)

        GET /fenton-preterm/references
        """
        return self._send("GET", "/fenton-preterm/references", None, params, query)

    def velocity(self, body=None, params=None, **query):
        """Growth velocity between consecutive same-metric measurements

        POST /fenton-preterm/velocity
        """
        return self._send("POST", "/fenton-preterm/velocity", body, params, query)


class Fhir(Group):
    def bundle_care_context(self, body=None, params=None, **query):
        """NCP Step 6 - professional and institutional context

        POST /fhir/Bundle/$care-context
        """
        return self._send("POST", "/fhir/Bundle/$care-context", body, params, query)

    def bundle_ncp_document(self, body=None, params=None, **query):
        """NCP Step 5 - complete ADIME document Bundle

        POST /fhir/Bundle/$ncp-document
        """
        return self._send("POST", "/fhir/Bundle/$ncp-document", body, params, query)

    def bundle_nutrition_assessment(self, body=None, params=None, **query):
        """Structured nutrition assessment (NCP step 1 foundation)

        POST /fhir/Bundle/$nutrition-assessment
        """
        return self._send("POST", "/fhir/Bundle/$nutrition-assessment", body, params, query)

    def bundle_validate_document(self, body=None, params=None, **query):
        """Validate an ADIME document Bundle

        POST /fhir/Bundle/$validate-document
        """
        return self._send("POST", "/fhir/Bundle/$validate-document", body, params, query)

    def care_plan_intervene(self, body=None, params=None, **query):
        """NCP Step 3: nutrition intervention

        POST /fhir/CarePlan/$intervene
        """
        return self._send("POST", "/fhir/CarePlan/$intervene", body, params, query)

    def care_plan_monitor(self, body=None, params=None, **query):
        """NCP Step 4 - monitoring and evaluation of a follow-up visit

        POST /fhir/CarePlan/$monitor
        """
        return self._send("POST", "/fhir/CarePlan/$monitor", body, params, query)

    def code_system(self, name, params=None, **query):
        """FHIR CodeSystem used by the facade

        GET /fhir/CodeSystem/{name}
        """
        return self._send("GET", f"/fhir/CodeSystem/{_in_path(name)}", None, params, query)

    def concept_map(self, id, params=None, **query):
        """Published terminology mapping

        GET /fhir/ConceptMap/{id}
        """
        return self._send("GET", f"/fhir/ConceptMap/{_in_path(id)}", None, params, query)

    def concept_map_translate(self, body=None, params=None, **query):
        """Translate a Chakudya code (LOINC, HL7 practitioner-role, v3 ObservationInterpretation)

        POST /fhir/ConceptMap/$translate
        """
        return self._send("POST", "/fhir/ConceptMap/$translate", body, params, query)

    def condition_diagnose(self, body=None, params=None, **query):
        """NCP Step 2: nutrition diagnosis (PES statement)

        POST /fhir/Condition/$diagnose
        """
        return self._send("POST", "/fhir/Condition/$diagnose", body, params, query)

    def get_questionnaire(self, params=None, **query):
        """List the built-in assessment forms

        GET /fhir/Questionnaire
        """
        return self._send("GET", "/fhir/Questionnaire", None, params, query)

    def get_questionnaire_by_id(self, id, params=None, **query):
        """One built-in assessment form

        GET /fhir/Questionnaire/{id}
        """
        return self._send("GET", f"/fhir/Questionnaire/{_in_path(id)}", None, params, query)

    def goal_evaluate(self, body=None, params=None, **query):
        """NCP Step 4: monitoring and evaluation

        POST /fhir/Goal/$evaluate
        """
        return self._send("POST", "/fhir/Goal/$evaluate", body, params, query)

    def metadata(self, params=None, **query):
        """FHIR R4 CapabilityStatement

        GET /fhir/metadata
        """
        return self._send("GET", "/fhir/metadata", None, params, query)

    def observation_assess_nutrition(self, body=None, params=None, **query):
        """NCP Step 1: nutrition assessment (adults)

        POST /fhir/Observation/$assess-nutrition
        """
        return self._send("POST", "/fhir/Observation/$assess-nutrition", body, params, query)

    def observation_evaluate_growth(self, body=None, params=None, **query):
        """Evaluate a growth/anthropometry measurement, FHIR-shaped

        POST /fhir/Observation/$evaluate-growth
        """
        return self._send("POST", "/fhir/Observation/$evaluate-growth", body, params, query)

    def observation_screen(self, body=None, params=None, **query):
        """NCP screening (MUST, NRS-2002, MNA, SGA, PG-SGA or NACS classification)

        POST /fhir/Observation/$screen
        """
        return self._send("POST", "/fhir/Observation/$screen", body, params, query)

    def operation_definition(self, id, params=None, **query):
        """FHIR OperationDefinition

        GET /fhir/OperationDefinition/{id}
        """
        return self._send("GET", f"/fhir/OperationDefinition/{_in_path(id)}", None, params, query)

    def questionnaire_response_validate(self, body=None, params=None, **query):
        """Validate a QuestionnaireResponse against a built-in form

        POST /fhir/QuestionnaireResponse/$validate
        """
        return self._send("POST", "/fhir/QuestionnaireResponse/$validate", body, params, query)

    def structure_definition(self, name, params=None, **query):
        """FHIR Extension StructureDefinition

        GET /fhir/StructureDefinition/{name}
        """
        return self._send("GET", f"/fhir/StructureDefinition/{_in_path(name)}", None, params, query)

    def validate(self, body=None, params=None, **query):
        """Structural R4 check of one resource or Bundle

        POST /fhir/$validate
        """
        return self._send("POST", "/fhir/$validate", body, params, query)


class Foods(Group):
    def autocomplete(self, q, max_results=4):
        """Search-as-you-type suggestions

        GET /foods/autocomplete
        """
        return self._send("GET", "/foods/autocomplete", None, None, {"q": q, "max_results": max_results})

    def baby_foods(self, params=None, **query):
        """Baby and infant foods

        GET /foods/baby-foods
        Query: search, limit, offset, cursor
        """
        return self._send("GET", "/foods/baby-foods", None, params, query)

    def by_category(self, params=None, **query):
        """Browse foods by category

        GET /foods/by-category
        Query: category (needed), max_results
        """
        return self._send("GET", "/foods/by-category", None, params, query)

    def categories(self, params=None, **query):
        """Food category list

        GET /foods/categories
        """
        return self._send("GET", "/foods/categories", None, params, query)

    def compare(self, params=None, **query):
        """Side-by-side nutrient comparison of 2-6 foods

        GET /foods/compare
        Query: foods (needed)
        """
        return self._send("GET", "/foods/compare", None, params, query)

    def get(self, id, params=None, **query):
        """Get a food by id

        GET /foods/{id}
        """
        return self._send("GET", f"/foods/{_in_path(id)}", None, params, query)

    def get_convert(self, params=None, **query):
        """Household and standard measures for one food, either way round

        GET /foods/convert
        Query: q, id, amount, unit
        """
        return self._send("GET", "/foods/convert", None, params, query)

    def get_convert_by_id(self, id, params=None, **query):
        """Household and standard measures for the food with this id

        GET /foods/{id}/convert
        Query: amount, unit
        """
        return self._send("GET", f"/foods/{_in_path(id)}/convert", None, params, query)

    def label(self, id, params=None, **query):
        """Codex-oriented nutrition label for one food

        GET /foods/{id}/label
        Query: serving
        """
        return self._send("GET", f"/foods/{_in_path(id)}/label", None, params, query)

    def list(self, params=None, **query):
        """List foods

        GET /foods
        Query: search, category, include_baby_foods, limit, offset, cursor
        """
        return self._send("GET", "/foods", None, params, query)

    def local_categories(self, params=None, **query):
        """Categories used by the local food table

        GET /foods/local-categories
        """
        return self._send("GET", "/foods/local-categories", None, params, query)

    def lookup(self, params=None, **query):
        """External food lookup cascade

        GET /foods/lookup
        Query: q, barcode, offset
        """
        return self._send("GET", "/foods/lookup", None, params, query)

    def search(self, params=None, **query):
        """Typo-tolerant fuzzy search over foods

        GET /foods/search
        Query: q (needed), max_results, min_similarity
        """
        return self._send("GET", "/foods/search", None, params, query)

    def substitutes(self, params=None, **query):
        """Nutritionally close substitutes for a food

        GET /foods/substitutes
        Query: food_name (needed), limit
        """
        return self._send("GET", "/foods/substitutes", None, params, query)


class Formulas(Group):
    def get(self, id, params=None, **query):
        """One enteral formula by its id

        GET /formulas/{id}
        """
        return self._send("GET", f"/formulas/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List enteral formulas

        GET /formulas
        Query: route, limit, offset, cursor
        """
        return self._send("GET", "/formulas", None, params, query)


class GlycaemicIndex(Group):
    def get(self, id, params=None, **query):
        """Get a glycaemic index entry by id

        GET /glycaemic-index/{id}
        """
        return self._send("GET", f"/glycaemic-index/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List glycaemic index/load reference entries

        GET /glycaemic-index
        Query: search, limit, offset, cursor
        """
        return self._send("GET", "/glycaemic-index", None, params, query)


class Growth(Group):
    def assess(self, params=None, **query):
        """Combined WHO growth assessment (every applicable indicator in one call)

        GET /growth/assess
        Query: sex (needed), age_months (needed), weight_kg, weight_g, length_cm, height_cm, hc_cm, muac_cm, measured, muac_scheme
        """
        return self._send("GET", "/growth/assess", None, params, query)


class HcForAge(Group):
    def classify(self, params=None, **query):
        """Classify head circumference-for-age, birth to 5 years

        GET /hc-for-age/classify
        Query: sex (needed), age_months (needed), hc_cm, hc_mm
        """
        return self._send("GET", "/hc-for-age/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO head circumference-for-age rows (cm, with L/M/S)

        GET /hc-for-age
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/hc-for-age", None, params, query)


class HcVelocity(Group):
    def classify(self, params=None, **query):
        """Classify a 6-month head circumference increment (birth to 24 months)

        GET /hc-velocity/classify
        Query: sex (needed), start_age_months (needed), end_age_months, increment_cm, hc_start_cm, hc_end_cm
        """
        return self._send("GET", "/hc-velocity/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO 6-month head circumference increment rows (-3SD to +3SD, cm)

        GET /hc-velocity
        Query: sex, start_age_months, limit, offset, cursor
        """
        return self._send("GET", "/hc-velocity", None, params, query)


class Health(Group):
    def list(self, params=None, **query):
        """Upstream service health check

        GET /health
        """
        return self._send("GET", "/health", None, params, query)


class History(Group):
    def create(self, body=None, params=None, **query):
        """Log a view

        POST /history
        """
        return self._send("POST", "/history", body, params, query)

    def list(self, params=None, **query):
        """Recently viewed, most recent first

        GET /history
        Query: user_id (needed), resource_type, limit, offset
        """
        return self._send("GET", "/history", None, params, query)


class Ingredients(Group):
    def parse(self, body=None, params=None, **query):
        """Parse free-text ingredients into structured items

        POST /ingredients/parse
        """
        return self._send("POST", "/ingredients/parse", body, params, query)


class LengthHeightForAge(Group):
    def classify(self, params=None, **query):
        """Classify length/height-for-age (stunting), birth to 19 years

        GET /length-height-for-age/classify
        Query: sex (needed), age_months (needed), length_cm, height_cm, length_mm, measured
        """
        return self._send("GET", "/length-height-for-age/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO length/height-for-age rows (cm, with L/M/S)

        GET /length-height-for-age
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/length-height-for-age", None, params, query)


class LengthVelocity(Group):
    def classify(self, params=None, **query):
        """Classify a 6-month length increment (birth to 24 months)

        GET /length-velocity/classify
        Query: sex (needed), start_age_months (needed), end_age_months, increment_cm, length_start_cm, length_end_cm
        """
        return self._send("GET", "/length-velocity/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO 6-month length increment rows (-3SD to +3SD, cm)

        GET /length-velocity
        Query: sex, start_age_months, limit, offset, cursor
        """
        return self._send("GET", "/length-velocity", None, params, query)


class Log(Group):
    def create(self, body=None, params=None, **query):
        """Log a food diary entry

        POST /log
        """
        return self._send("POST", "/log", body, params, query)

    def get(self, id, params=None, **query):
        """Get a food log entry by id

        GET /log/{id}
        """
        return self._send("GET", f"/log/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List nutrition diary entries

        GET /log
        Query: user_id (needed), date, limit, offset
        """
        return self._send("GET", "/log", None, params, query)

    def remove(self, id, params=None, **query):
        """Delete a food log entry

        DELETE /log/{id}
        Query: user_id (needed)
        """
        return self._send("DELETE", f"/log/{_in_path(id)}", None, params, query)

    def summary(self, params=None, **query):
        """Daily or weekly calorie totals for a user

        GET /log/summary
        Query: user_id (needed), period, date
        """
        return self._send("GET", "/log/summary", None, params, query)


class Longitudinal(Group):
    def analyse(self, body=None, params=None, **query):
        """Follow one participant's nutrition outcomes over repeated visits

        POST /longitudinal/analyse
        """
        return self._send("POST", "/longitudinal/analyse", body, params, query)

    def cohort(self, body=None, params=None, **query):
        """Analyse a cohort's nutrition outcomes over follow-up

        POST /longitudinal/cohort
        """
        return self._send("POST", "/longitudinal/cohort", body, params, query)

    def reference(self, params=None, **query):
        """Request fields, variables, condition definitions, pattern rules, thresholds and limits

        GET /longitudinal/reference
        Query: section
        """
        return self._send("GET", "/longitudinal/reference", None, params, query)


class Malnutrition(Group):
    def analyse(self, body=None, params=None, **query):
        """Population-level malnutrition indicators from survey or study records

        POST /malnutrition/analyse
        """
        return self._send("POST", "/malnutrition/analyse", body, params, query)

    def reference(self, params=None, **query):
        """Case definitions, thresholds and limits

        GET /malnutrition/reference
        Query: section
        """
        return self._send("GET", "/malnutrition/reference", None, params, query)


class MealPlan(Group):
    def generate(self, body=None, params=None, **query):
        """Generate a Malawian meal plan sized to energy and macronutrient targets

        POST /meal-plan/generate
        """
        return self._send("POST", "/meal-plan/generate", body, params, query)

    def reference(self, params=None, **query):
        """Meal plan inputs, portion limits, meal patterns and food selection rules

        GET /meal-plan/reference
        """
        return self._send("GET", "/meal-plan/reference", None, params, query)


class Meals(Group):
    def analyze(self, body=None, params=None, **query):
        """Analyze a meal's macro split, food groups, and (optionally) targets

        POST /meals/analyze
        """
        return self._send("POST", "/meals/analyze", body, params, query)


class Measures(Group):
    def convert(self, params=None, **query):
        """Unit to unit, no food

        GET /measures/convert
        Query: amount, from (needed), to
        """
        return self._send("GET", "/measures/convert", None, params, query)

    def list(self, params=None, **query):
        """Every unit, the printed reference tables and the scoop sizes

        GET /measures
        Query: section
        """
        return self._send("GET", "/measures", None, params, query)


class Memory(Group):
    def get_recall(self, params=None, **query):
        """Recall (deprecated - use POST, same params as query string)

        GET /memory/recall
        Query: session_id (needed), query (needed), top_k
        """
        return self._send("GET", "/memory/recall", None, params, query)

    def recall(self, session_id, query, top_k=5):
        """Recall top-K relevant memory rows for a session

        POST /memory/recall
        """
        return self._send("POST", "/memory/recall", {
            "session_id": session_id, "query": query, "top_k": top_k})

    def write(self, session_id, content, kind="fact", patient_label=None):
        """Write a raw memory fact

        POST /memory/write
        """
        body = {"session_id": session_id, "content": content, "kind": kind}
        if patient_label is not None:
            body["patient_label"] = patient_label
        return self._send("POST", "/memory/write", body)


class Micronutrients(Group):
    def assess(self, body=None, params=None, **query):
        """Micronutrient intake assessment against the DRI

        POST /micronutrients/assess
        """
        return self._send("POST", "/micronutrients/assess", body, params, query)

    def reference(self, params=None, **query):
        """Micronutrients covered and the adequacy rules

        GET /micronutrients/reference
        """
        return self._send("GET", "/micronutrients/reference", None, params, query)

    def requirements(self, params=None, **query):
        """Vitamin and mineral requirements by life stage

        GET /micronutrients/requirements
        Query: age, sex, life_stage, life_stage_type, group
        """
        return self._send("GET", "/micronutrients/requirements", None, params, query)


class Muac(Group):
    def classify(self, params=None, **query):
        """Classify MUAC with fixed age-group cut-offs (6 months to adult)

        GET /muac/classify
        Query: age_months (needed), muac_cm, muac_mm, scheme
        """
        return self._send("GET", "/muac/classify", None, params, query)


class MuacForAge(Group):
    def classify(self, params=None, **query):
        """Classify arm circumference (MUAC) for age, 3 to 60 months

        GET /muac-for-age/classify
        Query: sex (needed), age_months (needed), muac_cm, muac_mm
        """
        return self._send("GET", "/muac-for-age/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO arm circumference-for-age rows (cm, with L/M/S)

        GET /muac-for-age
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/muac-for-age", None, params, query)


class Ncp(Group):
    def search(self, params=None, **query):
        """Find a Nutrition Care Process term by its words or its code

        GET /ncp/search
        Query: q (needed), step
        """
        return self._send("GET", "/ncp/search", None, params, query)

    def term(self, code, params=None, **query):
        """One Nutrition Care Process term by its code

        GET /ncp/terms/{code}
        """
        return self._send("GET", f"/ncp/terms/{_in_path(code)}", None, params, query)


class Nfpe(Group):
    def aspen(self, params=None, **query):
        """The six Academy/ASPEN malnutrition characteristics

        GET /nfpe/aspen
        Query: context
        """
        return self._send("GET", "/nfpe/aspen", None, params, query)

    def findings(self, params=None, **query):
        """Abnormal findings by body system with possible etiologies

        GET /nfpe/findings
        Query: system, q, etiology
        """
        return self._send("GET", "/nfpe/findings", None, params, query)

    def interpret(self, body=None, params=None, **query):
        """Interpret NFPE site gradings, Academy/ASPEN characteristics and observed findings

        POST /nfpe/interpret
        """
        return self._send("POST", "/nfpe/interpret", body, params, query)

    def reference(self, params=None, **query):
        """The stored NFPE reference rows, summarised

        GET /nfpe/reference
        """
        return self._send("GET", "/nfpe/reference", None, params, query)

    def sites(self, params=None, **query):
        """How to examine and grade each fat, muscle and fluid site

        GET /nfpe/sites
        Query: domain
        """
        return self._send("GET", "/nfpe/sites", None, params, query)

    def systems(self, params=None, **query):
        """Normal findings for each body system

        GET /nfpe/systems
        """
        return self._send("GET", "/nfpe/systems", None, params, query)


class Packaged(Group):
    def get(self, id, params=None, **query):
        """One packaged food by its id

        GET /packaged/{id}
        """
        return self._send("GET", f"/packaged/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List packaged/branded foods

        GET /packaged
        Query: barcode, search, limit, offset, cursor
        """
        return self._send("GET", "/packaged", None, params, query)

    def scan(self, images):
        """Submit a packaged food via photo

        POST /packaged/scan
        """
        return self._send("POST", "/packaged/scan", {"images": images})

    def submit(self, body=None, params=None, **query):
        """Submit a packaged food

        POST /packaged/submit
        """
        return self._send("POST", "/packaged/submit", body, params, query)


class Paediatric(Group):
    def catch_up(self, body=None, params=None, **query):
        """Catch-up growth energy and protein

        POST /paediatric/catch-up
        """
        return self._send("POST", "/paediatric/catch-up", body, params, query)

    def energy(self, body=None, params=None, **query):
        """Paediatric energy requirements

        POST /paediatric/energy
        """
        return self._send("POST", "/paediatric/energy", body, params, query)

    def enteral_feeds(self, body=None, params=None, **query):
        """Age-specific enteral feed calculations

        POST /paediatric/enteral-feeds
        """
        return self._send("POST", "/paediatric/enteral-feeds", body, params, query)

    def fluid(self, body=None, params=None, **query):
        """Paediatric maintenance fluid, Holliday-Segar

        POST /paediatric/fluid
        """
        return self._send("POST", "/paediatric/fluid", body, params, query)

    def growth_velocity(self, body=None, params=None, **query):
        """Growth velocity against the reference

        POST /paediatric/growth-velocity
        """
        return self._send("POST", "/paediatric/growth-velocity", body, params, query)

    def plan(self, body=None, params=None, **query):
        """Paediatric nutrition plan in one call

        POST /paediatric/plan
        """
        return self._send("POST", "/paediatric/plan", body, params, query)

    def preterm(self, body=None, params=None, **query):
        """Preterm infant requirements and growth monitoring

        POST /paediatric/preterm
        """
        return self._send("POST", "/paediatric/preterm", body, params, query)

    def protein(self, body=None, params=None, **query):
        """Paediatric protein requirements

        POST /paediatric/protein
        """
        return self._send("POST", "/paediatric/protein", body, params, query)

    def reference(self, params=None, **query):
        """Paediatric reference tables and their sources

        GET /paediatric/reference
        Query: section
        """
        return self._send("GET", "/paediatric/reference", None, params, query)


class Pregnancy(Group):
    def assess(self, body=None, params=None, **query):
        """Pregnancy lab and clinical screens

        POST /pregnancy/assess
        """
        return self._send("POST", "/pregnancy/assess", body, params, query)

    def gestational_age(self, body=None, params=None, **query):
        """Gestational age, trimester and due date

        POST /pregnancy/gestational-age
        """
        return self._send("POST", "/pregnancy/gestational-age", body, params, query)

    def plan(self, body=None, params=None, **query):
        """Pregnancy or lactation nutrition plan

        POST /pregnancy/plan
        """
        return self._send("POST", "/pregnancy/plan", body, params, query)

    def reference(self, params=None, **query):
        """Pregnancy and lactation reference tables

        GET /pregnancy/reference
        Query: section
        """
        return self._send("GET", "/pregnancy/reference", None, params, query)

    def weight_gain(self, body=None, params=None, **query):
        """Pre-pregnancy BMI category and gestational weight gain

        POST /pregnancy/weight-gain
        """
        return self._send("POST", "/pregnancy/weight-gain", body, params, query)


class Rag(Group):
    def ask(self, body=None, params=None, **query):
        """RAG Search Orchestrator

        POST /rag/ask
        """
        return self._send("POST", "/rag/ask", body, params, query)

    def retrieve(self, query, context="both", top_k=5):
        """Raw semantic retrieval

        POST /rag/retrieve
        """
        return self._send("POST", "/rag/retrieve", {
            "query": query, "context": context, "top_k": top_k})


class Recipes(Group):
    def calculate(self, body=None, params=None, **query):
        """Compute total and per-serving nutrition for a recipe

        POST /recipes/calculate
        """
        return self._send("POST", "/recipes/calculate", body, params, query)


class Refeeding(Group):
    def initiation(self, body=None, params=None, **query):
        """Refeeding initiation and advancement (ASPEN Tables 6 and 7)

        POST /refeeding/initiation
        """
        return self._send("POST", "/refeeding/initiation", body, params, query)

    def reference(self, params=None, **query):
        """Stored refeeding reference values

        GET /refeeding/reference
        Query: section
        """
        return self._send("GET", "/refeeding/reference", None, params, query)

    def risk_adult(self, body=None, params=None, **query):
        """Refeeding risk, adults (ASPEN Table 3)

        POST /refeeding/risk-adult
        """
        return self._send("POST", "/refeeding/risk-adult", body, params, query)

    def risk_pediatric(self, body=None, params=None, **query):
        """Refeeding risk, paediatric (ASPEN Table 5)

        POST /refeeding/risk-pediatric
        """
        return self._send("POST", "/refeeding/risk-pediatric", body, params, query)

    def severity(self, body=None, params=None, **query):
        """Refeeding syndrome severity (ASPEN definition)

        POST /refeeding/severity
        """
        return self._send("POST", "/refeeding/severity", body, params, query)


class Renal(Group):
    def get(self, id, params=None, **query):
        """One renal food by its id

        GET /renal/{id}
        """
        return self._send("GET", f"/renal/{_in_path(id)}", None, params, query)

    def list(self, params=None, **query):
        """List renal foods

        GET /renal
        Query: limit, offset, cursor
        """
        return self._send("GET", "/renal", None, params, query)


class RenalNutrition(Group):
    def adequacy(self, body=None, params=None, **query):
        """Dialysis adequacy

        POST /renal-nutrition/adequacy
        """
        return self._send("POST", "/renal-nutrition/adequacy", body, params, query)

    def emergency_diet(self, params=None, **query):
        """Emergency dialysis diet plan

        GET /renal-nutrition/emergency-diet
        """
        return self._send("GET", "/renal-nutrition/emergency-diet", None, params, query)

    def food_plan(self, body=None, params=None, **query):
        """Renal targets linked to the food exchange list

        POST /renal-nutrition/food-plan
        """
        return self._send("POST", "/renal-nutrition/food-plan", body, params, query)

    def labs(self, body=None, params=None, **query):
        """Blood values with diet actions

        POST /renal-nutrition/labs
        """
        return self._send("POST", "/renal-nutrition/labs", body, params, query)

    def plan(self, body=None, params=None, **query):
        """Renal nutrition plan in one call

        POST /renal-nutrition/plan
        """
        return self._send("POST", "/renal-nutrition/plan", body, params, query)

    def reference(self, params=None, **query):
        """Renal nutrition reference tables

        GET /renal-nutrition/reference
        Query: section
        """
        return self._send("GET", "/renal-nutrition/reference", None, params, query)

    def requirements(self, body=None, params=None, **query):
        """Nutrient targets by CKD status

        POST /renal-nutrition/requirements
        """
        return self._send("POST", "/renal-nutrition/requirements", body, params, query)

    def stage(self, body=None, params=None, **query):
        """eGFR and CKD stage

        POST /renal-nutrition/stage
        """
        return self._send("POST", "/renal-nutrition/stage", body, params, query)


class Research(Group):
    def convert(self, body=None, params=None, **query):
        """Convert one nutrition value between units, with a plausibility check

        POST /research/convert
        """
        return self._send("POST", "/research/convert", body, params, query)

    def harmonise(self, body=None, params=None, **query):
        """Standardise nutrition variables across one or several clinical studies

        POST /research/harmonise
        """
        return self._send("POST", "/research/harmonise", body, params, query)

    def reference(self, params=None, **query):
        """Matching rules, unit factors, diagnosis concepts and outcome definitions

        GET /research/reference
        Query: section
        """
        return self._send("GET", "/research/reference", None, params, query)

    def variables(self, params=None, **query):
        """Data dictionary of standardised variables

        GET /research/variables
        Query: domain, q, name
        """
        return self._send("GET", "/research/variables", None, params, query)


class Sports(Group):
    def body_composition(self, body=None, params=None, **query):
        """Fat mass, lean mass, lowest safe weight and weekly rates

        POST /sports/body-composition
        """
        return self._send("POST", "/sports/body-composition", body, params, query)

    def energy(self, body=None, params=None, **query):
        """Athlete energy requirement (Cunningham REE, Box 23.2)

        POST /sports/energy
        """
        return self._send("POST", "/sports/energy", body, params, query)

    def fuel_timing(self, body=None, params=None, **query):
        """Carbohydrate before, during and after exercise

        POST /sports/fuel-timing
        """
        return self._send("POST", "/sports/fuel-timing", body, params, query)

    def hydration(self, body=None, params=None, **query):
        """Hydration: body-mass loss, rehydration, in-exercise fluid and sodium

        POST /sports/hydration
        """
        return self._send("POST", "/sports/hydration", body, params, query)

    def macros(self, body=None, params=None, **query):
        """Athlete macronutrient targets (g/kg by training profile)

        POST /sports/macros
        """
        return self._send("POST", "/sports/macros", body, params, query)

    def plan(self, body=None, params=None, **query):
        """One-athlete sports nutrition plan

        POST /sports/plan
        """
        return self._send("POST", "/sports/plan", body, params, query)

    def reference(self, params=None, **query):
        """Sports nutrition reference tables and known chapter issues

        GET /sports/reference
        """
        return self._send("GET", "/sports/reference", None, params, query)

    def supplement_dose(self, body=None, params=None, **query):
        """Weight-based supplement doses from Table 23.4

        POST /sports/supplement-dose
        """
        return self._send("POST", "/sports/supplement-dose", body, params, query)


class StressFactors(Group):
    def adjustments(self, params=None, **query):
        """24-hour energy expenditure adjustment factors

        GET /stress-factors/adjustments
        """
        return self._send("GET", "/stress-factors/adjustments", None, params, query)

    def conditions(self, params=None, **query):
        """Clinical stress factors (Barak et al, 2002)

        GET /stress-factors/conditions
        Query: condition_key
        """
        return self._send("GET", "/stress-factors/conditions", None, params, query)

    def fever(self, body=None, params=None, **query):
        """Fever adjustment of a baseline REE

        POST /stress-factors/fever
        """
        return self._send("POST", "/stress-factors/fever", body, params, query)

    def harris_benedict(self, body=None, params=None, **query):
        """Harris-Benedict BEE with optional stress, adjustment and temperature factors

        POST /stress-factors/harris-benedict
        """
        return self._send("POST", "/stress-factors/harris-benedict", body, params, query)

    def reference(self, params=None, **query):
        """Stored stress factor reference values

        GET /stress-factors/reference
        Query: section
        """
        return self._send("GET", "/stress-factors/reference", None, params, query)


class WeightForAge(Group):
    def classify(self, params=None, **query):
        """Classify weight-for-age (underweight), birth to 10 years

        GET /weight-for-age/classify
        Query: sex (needed), age_months (needed), weight_kg, weight_g
        """
        return self._send("GET", "/weight-for-age/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO weight-for-age rows (kg, with L/M/S)

        GET /weight-for-age
        Query: sex, age_months, limit, offset, cursor
        """
        return self._send("GET", "/weight-for-age", None, params, query)


class WeightForLengthHeight(Group):
    def classify(self, params=None, **query):
        """Classify weight-for-length/height (wasting), birth to 5 years

        GET /weight-for-length-height/classify
        Query: sex (needed), age_months (needed), weight_kg, weight_g, length_cm, height_cm, length_mm, measured
        """
        return self._send("GET", "/weight-for-length-height/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO weight-for-length/height rows (kg, with L/M/S)

        GET /weight-for-length-height
        Query: sex, measured, length_height_cm, limit, offset, cursor
        """
        return self._send("GET", "/weight-for-length-height", None, params, query)


class WeightManagement(Group):
    def assess(self, body=None, params=None, **query):
        """Assess weight status: BMI class, disease risk, metabolic syndrome, treatment options

        POST /weight-management/assess
        """
        return self._send("POST", "/weight-management/assess", body, params, query)

    def bariatric(self, params=None, **query):
        """Bariatric diet stages and supplementation (Tables 21.9 and 21.10)

        GET /weight-management/bariatric
        Query: procedure (needed), sex, childbearing_age, pregnant
        """
        return self._send("GET", "/weight-management/bariatric", None, params, query)

    def diet_pattern(self, body=None, params=None, **query):
        """Classify a daily macronutrient pattern

        POST /weight-management/diet-pattern
        """
        return self._send("POST", "/weight-management/diet-pattern", body, params, query)

    def gain_plan(self, body=None, params=None, **query):
        """Weight-gain plan for underweight adults

        POST /weight-management/gain-plan
        """
        return self._send("POST", "/weight-management/gain-plan", body, params, query)

    def loss_plan(self, body=None, params=None, **query):
        """Weight-loss plan: intake, expected rate, goal weights

        POST /weight-management/loss-plan
        """
        return self._send("POST", "/weight-management/loss-plan", body, params, query)

    def progress(self, body=None, params=None, **query):
        """Track progress from weigh-ins

        POST /weight-management/progress
        """
        return self._send("POST", "/weight-management/progress", body, params, query)

    def reference(self, params=None, **query):
        """Weight management reference tables

        GET /weight-management/reference
        Query: section
        """
        return self._send("GET", "/weight-management/reference", None, params, query)


class WeightVelocity(Group):
    def classify(self, params=None, **query):
        """Classify a 6-month weight increment (birth to 24 months)

        GET /weight-velocity/classify
        Query: sex (needed), start_age_months (needed), end_age_months, increment_g, weight_start_kg, weight_end_kg
        """
        return self._send("GET", "/weight-velocity/classify", None, params, query)

    def list(self, params=None, **query):
        """List WHO 6-month weight increment rows (grams, with L/M/S/Delta)

        GET /weight-velocity
        Query: sex, start_age_months, limit, offset, cursor
        """
        return self._send("GET", "/weight-velocity", None, params, query)


GROUPS = {
    "activity_energy": ActivityEnergy,
    "batch": Batch,
    "biochemistry": Biochemistry,
    "bmi_for_age": BmiForAge,
    "bmi_for_age_under5": BmiForAgeUnder5,
    "burns": Burns,
    "carb_counting": CarbCounting,
    "care_plan": CarePlan,
    "critical_care": CriticalCare,
    "data_quality": DataQuality,
    "diabetes": Diabetes,
    "dietary_assessment": DietaryAssessment,
    "dri": Dri,
    "drug_interactions": DrugInteractions,
    "energy": Energy,
    "enteral_nutrition": EnteralNutrition,
    "epidemiology": Epidemiology,
    "exchange": Exchange,
    "export": Export,
    "favorites": Favorites,
    "fenton_preterm": FentonPreterm,
    "fhir": Fhir,
    "foods": Foods,
    "formulas": Formulas,
    "glycaemic_index": GlycaemicIndex,
    "growth": Growth,
    "hc_for_age": HcForAge,
    "hc_velocity": HcVelocity,
    "health": Health,
    "history": History,
    "ingredients": Ingredients,
    "length_height_for_age": LengthHeightForAge,
    "length_velocity": LengthVelocity,
    "log": Log,
    "longitudinal": Longitudinal,
    "malnutrition": Malnutrition,
    "meal_plan": MealPlan,
    "meals": Meals,
    "measures": Measures,
    "memory": Memory,
    "micronutrients": Micronutrients,
    "muac": Muac,
    "muac_for_age": MuacForAge,
    "ncp": Ncp,
    "nfpe": Nfpe,
    "packaged": Packaged,
    "paediatric": Paediatric,
    "pregnancy": Pregnancy,
    "rag": Rag,
    "recipes": Recipes,
    "refeeding": Refeeding,
    "renal": Renal,
    "renal_nutrition": RenalNutrition,
    "research": Research,
    "sports": Sports,
    "stress_factors": StressFactors,
    "weight_for_age": WeightForAge,
    "weight_for_length_height": WeightForLengthHeight,
    "weight_management": WeightManagement,
    "weight_velocity": WeightVelocity,
}
