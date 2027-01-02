/** The reference in a few short lists. A tag that is in none of them is shown under "More routes". */
export const CATEGORIES: [id: string, title: string, says: string, tags: string[]][] = [
  ["foods", "Foods & packaged foods", "Search, look up, compare, substitute and submit foods and branded products.", ["Foods", "Packaged"]],
  ["meals", "Meals, intake & food log", "Analyze meals and recipes, assess intake against dietary reference intakes, and keep a food diary.", ["Meals", "Recipes", "Ingredients", "DRI", "Dietary assessment", "Meal plan", "Micronutrient assessment", "Food Log", "Favorites", "History"]],
  ["growth", "WHO growth standards", "Z-scores, percentiles and status bands from birth to 19 years, and the combined assessment.", ["Growth assessment", "Weight for age", "Length height for age", "Weight for length height", "BMI for age", "BMI for age under 5", "HC for age", "MUAC for age", "MUAC fixed cut-offs"]],
  ["velocity", "Growth velocity & preterm", "WHO increment bands for infants and Fenton preterm growth charts.", ["Weight velocity", "Length velocity", "HC velocity", "Fenton Preterm"]],
  ["diets", "Diets, exchange & formulas", "Glycaemic index, food exchange lists, renal nutrition and enteral formulas.", ["Glycaemic Index", "Exchange", "Renal", "Formulas"]],
  ["clinical", "Energy & drug interactions", "Energy requirements and known drug-nutrient interactions.", ["Energy", "Drug Interactions"]],
  ["conditions", "Condition-specific nutrition", "Calculators for diabetes and carbohydrate counting, kidney disease, pregnancy and lactation, children, sports and weight management.", ["Diabetes Nutrition", "Carbohydrate counting", "Renal Nutrition", "Pregnancy", "Paediatric nutrition", "Sports Nutrition", "Weight Management"]],
  ["support", "Clinical nutrition support", "Critical care, burn, refeeding, enteral feeding, energy stress factor and biochemistry tools, physical examination findings, the one-call ADIME care plan, and the Nutrition Care Process terms.", ["Critical care nutrition", "Burn nutrition", "Refeeding syndrome", "Enteral nutrition", "Energy and stress factors", "Biochemistry", "Care plan", "NCP terminology", "Nutrition-focused physical examination"]],
  ["research", "Research & epidemiology", "Harmonise study data, analyse outcomes and surveys, audit data quality and export analysis-ready datasets.", ["Research engine", "Longitudinal outcomes", "Nutrition epidemiology", "Data quality", "Malnutrition research", "Dataset export"]],
  ["fhir", "FHIR R4", "Stateless growth evaluation and the Nutrition Care Process as FHIR resources.", ["FHIR"]],
  ["ai", "AI, knowledge & memory", "Answers and passages from documents, and session memory for assistants.", ["RAG", "Memory"]],
  ["platform", "Platform", "Batching, health and metadata.", ["Batch", "Health", "Meta"]],
];
