import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { ALL, open, type Answer } from "./lab/lab";

/** What the laboratory itself answered when it was given made-up data. */
const SAID = JSON.parse(readFileSync(new URL("./lab/answers.json", import.meta.url), "utf8"));
const table = (id: number, name: string, columns: string[]) => ({ id, name, description: "", sensitivity: "internal", created_by: "Grace", created_at: "2027-01-01T08:00:00Z", version_count: 1,
  versions: [{ id, version: 1, row_count: 400, column_count: columns.length, sha256: "abc", deidentified: true, approval_ref: "Made up", created_by: "Grace", created_at: "2027-01-01T08:00:00Z", schema_info: { columns: columns.map((name_) => ({ name: name_, kind: "numeric" })) }, report_json: {} }] });
const PRESSURES = table(3, "Pressures", ["age", "bmi", "systolic", "raised_pressure"]);
const COUNTS = table(4, "Counts", ["district", "cases", "examined", "month", "lat", "lon"]);
const MORE: Record<string, Answer> = {
  "GET /v1/datasets": { body: [PRESSURES, COUNTS] }, "GET /v1/datasets/3": { body: PRESSURES }, "GET /v1/datasets/4": { body: COUNTS }, "GET /v1/notes": { body: [] },
  "GET /v1/experiments": { body: SAID.experiments }, "GET /v1/experiments/2": { body: SAID.experiment }, "GET /v1/experiments/3": { body: SAID.mlp }, "GET /v1/experiments/4": { body: SAID.regression },
  "GET /v1/explorations": { body: SAID.explorations }, "GET /v1/explorations/1": { body: SAID.exploration },
  "GET /v1/hotspots": { body: SAID.hotspots }, "GET /v1/hotspots/1": { body: SAID.hotspot },
  "GET /v1/models/versions": { body: SAID.versions }, "GET /v1/models/versions/2": { body: SAID.version }, "GET /v1/models/versions/1": { body: SAID.version_matching },
  "GET /v1/predict": { body: SAID.predict }, "GET /v1/predict/hypertension-risk": { body: SAID.predict_one }, "POST /v1/predict/hypertension-risk": { body: SAID.prediction },
  "GET /v1/matching/deployed": { body: { deployed: false, model: null } }, "POST /v1/matching/evaluations": { body: SAID.matching },
};
const sent = (asked: { method: string; path: string; body: string | null }[], path: string) => JSON.parse(asked.find((a) => a.method === "POST" && a.path === path)?.body ?? "null");

test("an experiment: the result beside its baseline, and what to doubt", async ({ page }) => {
  await open(page, "#experiments/2", MORE);
  const m = SAID.experiment.metrics_json;
  await expect(page.getByText(String(m.test.macro_f1), { exact: true }).first()).toBeVisible();
  await expect(page.getByText(`95% range ${m.test.macro_f1_ci95.join(" to ")}`)).toBeVisible();
  for (const w of m.warnings) await expect(page.getByText(w)).toBeVisible();
  for (const l of m.limitations) await expect(page.getByText(l)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Logistic regression beside XGBoost" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Odds ratios for yes" }).getByRole("row", { name: /salt 3.8[45] 1.62/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Can its percentages be believed?" })).toBeVisible();
});

test("a running experiment shows its result by itself", async ({ page }) => {
  const answers: Record<string, Answer> = { ...MORE, "GET /v1/experiments/2": { body: { ...SAID.experiment, status: "running", metrics_json: {} } } };
  await open(page, "#experiments/2", answers);
  await expect(page.getByText("Working on it.")).toBeVisible();
  await page.route("**/lab/api/v1/experiments/2", (r) => r.fulfill({ json: SAID.experiment }));
  await expect(page.getByRole("heading", { name: "The test" })).toBeVisible();
});

test("a failed experiment says why", async ({ page }) => {
  await open(page, "#experiments/2", { ...MORE, "GET /v1/experiments/2": { body: { ...SAID.experiment, status: "failed", metrics_json: { error: "Too few rows." } } } });
  await expect(page.getByText("Too few rows.")).toBeVisible();
});

test("a new experiment fills in the registry's target, and sends only what its algorithm uses", async ({ page }) => {
  const feed = { models: [{ slug: "h", available: true, dataset_name: "Pressures", target: "raised_pressure", exclude: ["systolic"] }] };
  const asked = await open(page, "#experiments/new", { ...MORE, "GET /v1/me": { body: { name: "Ed", role: "admin", permissions: [...ALL, "read:integration"] } }, "GET /v1/sync/training": { body: feed }, "POST /v1/experiments": { status: 201, body: { id: 2 } } });
  await page.getByLabel("What to predict").selectOption("h");
  await expect(page.getByLabel("Column with the answer")).toHaveValue("raised_pressure");
  await expect(page.getByRole("checkbox", { name: "systolic" })).toBeChecked();
  await page.getByText("Settings", { exact: true }).click();
  await page.getByLabel("Algorithm").selectOption("mlp");
  await page.getByLabel("Hidden layers, up to 3").fill("32, 16");
  await page.getByRole("button", { name: "Start training" }).click();
  await expect(page).toHaveURL(/#experiments\/2$/);
  expect(sent(asked, "/v1/experiments")).toEqual({ model_slug: "h", dataset_id: 3, version: 1, target: "raised_pressure", exclude: ["systolic"], algorithm: "mlp", hidden_layers: [32, 16], alpha: 0.001, max_iter: 500, compare_xgboost: true, balance_classes: true, test_size: 0.2, seed: 42 });
});

test("registering a run needs its use, and opens the version", async ({ page }) => {
  const asked = await open(page, "#experiments/2", { ...MORE, "POST /v1/models/versions": { status: 201, body: { id: 2 } } });
  await page.getByText("Register it as a model version").click();
  await page.getByLabel("What it is for, and where").fill("Screening support at made-up clinics.");
  await page.getByRole("button", { name: "Register" }).click();
  await expect(page.getByRole("heading", { name: "Hypertension risk, version 1" })).toBeVisible();
  expect(sent(asked, "/v1/models/versions")).toEqual({ experiment_id: 2, intended_use: "Screening support at made-up clinics." });
});

test("an exploration: groups, unusual rows, and the group that is lit", async ({ page }) => {
  await open(page, "#explorations/1", MORE);
  const r = SAID.exploration.results_json;
  await expect(page.getByText(r.notice)).toBeVisible();
  await expect(page.getByRole("heading", { name: "3 groups" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Unusual rows", exact: true }).getByRole("row")).toHaveCount(5);
  const lit = (g: number) => r.projection.points.filter((p: number[]) => p[2] === g).length;
  await expect(page.locator(".drawing__lit")).toHaveCount(lit(0));
  await page.getByRole("button", { name: "Group 2" }).click();
  await expect(page.locator(".drawing__lit")).toHaveCount(lit(1));
});

test("a new exploration: more fewest groups than most is refused here", async ({ page }) => {
  const asked = await open(page, "#explorations/new", { ...MORE, "POST /v1/explorations": { status: 201, body: { id: 1 } } });
  await page.getByText("Settings", { exact: true }).click();
  await page.getByLabel("Fewest groups to try").fill("9");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("The fewest groups can't be more than the most.")).toBeVisible();
  await page.getByLabel("Fewest groups to try").fill("2");
  await page.getByRole("checkbox", { name: "raised_pressure" }).check();
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page).toHaveURL(/#explorations\/1$/);
  expect(sent(asked, "/v1/explorations")).toEqual({ dataset_id: 3, version: 1, methods: ["clustering", "anomaly"], preset: null, exclude: ["raised_pressure"], k_min: 2, k_max: 8, flag_share: 0.05, report_top: 20, seed: 42, note: "" });
});

test("hotspots: the areas, the trend, and counts that stay hidden", async ({ page }) => {
  const few = structuredClone(SAID.hotspot);
  Object.assign(few.results_json.areas[11], { suppressed: true, cases: undefined, examined: undefined });
  await open(page, "#hotspots/1", { ...MORE, "GET /v1/hotspots/1": { body: few } });
  await expect(page.getByRole("region", { name: "Hotspots" }).getByRole("rowheader")).toHaveText(few.results_json.hotspots.map((h: { area: string }) => h.area));
  await expect(page.getByRole("region", { name: "All areas" }).getByText("hidden, too few")).toHaveCount(1);
  await expect(page.locator(".drawing__dot")).toHaveCount(8);
  await expect(page.locator(".drawing__hot")).toHaveCount(3);
  await expect(page.getByText("p under 0.0001")).toBeVisible();
});

test("a new hotspot analysis guesses the columns", async ({ page }) => {
  const asked = await open(page, "#hotspots/new", { ...MORE, "GET /v1/datasets": { body: [COUNTS] }, "POST /v1/hotspots": { status: 201, body: { id: 1 } } });
  await expect(page.getByLabel("Children examined")).toHaveValue("examined");
  await page.getByLabel("Longitude of the area's centre").selectOption("");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Choose both a latitude and a longitude, or neither.")).toBeVisible();
  await page.getByLabel("Longitude of the area's centre").selectOption("lon");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page).toHaveURL(/#hotspots\/1$/);
  expect(sent(asked, "/v1/hotspots")).toEqual({ dataset_id: 4, version: 1, area_column: "district", cases_column: "cases", denominator_column: "examined", period_column: "month", latitude_column: "lat", longitude_column: "lon",
    smoothing: "auto", rr_threshold: 1, exceedance_cutoff: 0.95, k_neighbours: 4, permutations: 999, min_periods_trend: 4, seed: 42, note: "" });
});

test("the registry: a data scientist submits, and can't review or deploy", async ({ page }) => {
  const may = ALL.filter((p) => p !== "deploy:models" && !p.startsWith("approve:"));
  const asked = await open(page, "#registry/2", { ...MORE, "GET /v1/me": { body: { name: "D", role: "data_scientist", permissions: may } }, "POST /v1/models/versions/2/submit": { body: {} } });
  await page.getByRole("button", { name: "Submit for review" }).click();
  await page.route("**/lab/api/v1/models/versions/2", (r) => r.fulfill({ json: { ...SAID.version, status: "in_review" } }));
  await page.getByRole("dialog").getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("Waiting for a clinical reviewer")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
  expect(asked.some((a) => a.path.endsWith("/submit"))).toBe(true);
});

test("the registry: an approval needs evidence, notes, and the warnings read", async ({ page }) => {
  const asked = await open(page, "#registry/2", { ...MORE, "GET /v1/me": { body: { name: "R", role: "clinical_reviewer", permissions: ["read:models", "approve:models"] } },
    "GET /v1/models/versions/2": { body: { ...SAID.version, status: "in_review" } }, "POST /v1/models/versions/2/approve": { status: 403, body: { detail: "A different person must review this model." } } });
  await page.getByLabel("Evidence of validation").fill("Made-up report 1");
  await page.getByLabel("What you checked").fill("Every class and every feature.");
  await page.getByRole("button", { name: "Approve" }).click();
  expect(asked.some((a) => a.method === "POST")).toBe(false); // the box for the warnings is empty
  await page.getByLabel("I have read and considered the 3 warnings").check();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("A different person must review this model.")).toBeVisible();
  expect(sent(asked, "/v1/models/versions/2/approve")).toEqual({ clinical_validation_ref: "Made-up report 1", review_notes: "Every class and every feature.", acknowledge_warnings: true });
});

test("the registry: a deployed version is withdrawn with a reason", async ({ page }) => {
  const asked = await open(page, "#registry/2", { ...MORE, "GET /v1/models/versions/2": { body: { ...SAID.version, status: "deployed" } }, "POST /v1/models/versions/2/retire": { body: {} } });
  await page.getByRole("button", { name: "Withdraw" }).click();
  await page.getByLabel("Why it is withdrawn").fill("Wrong on new made-up rows");
  await page.getByRole("dialog").getByRole("button", { name: "Withdraw" }).click();
  await expect.poll(() => sent(asked, "/v1/models/versions/2/retire")).toEqual({ reason: "Wrong on new made-up rows" });
});

test("predict: only what was typed is sent, and the answer says what was missing", async ({ page }) => {
  const asked = await open(page, "#predict", MORE);
  await page.getByLabel("age", { exact: true }).fill("60");
  await page.getByLabel("area").selectOption("urban");
  await page.getByRole("button", { name: "Estimate" }).click();
  await expect(page.getByRole("heading", { name: "Estimate: yes" })).toBeVisible();
  await expect(page.getByText("Left empty, so not counted: salt.")).toBeVisible();
  expect(sent(asked, "/v1/predict/hypertension-risk")).toEqual({ records: [{ age: 60, area: "urban" }] });
});

test("predict: a doubtful estimate says so", async ({ page }) => {
  const doubt = structuredClone(SAID.prediction);
  doubt.results[0].risk_indicators.low_confidence = true;
  await open(page, "#predict", { ...MORE, "POST /v1/predict/hypertension-risk": { body: doubt } });
  await page.getByRole("button", { name: "Estimate" }).click();
  await expect(page.getByText("do not rely on this")).toBeVisible();
});

test("food names: Enter evaluates and never registers", async ({ page }) => {
  const names = table(5, "Names", ["query", "food_code", "language"]), foods = table(6, "Foods", ["food_code", "label", "aliases"]);
  const asked = await open(page, "#matching", { ...MORE, "GET /v1/datasets": { body: [names, foods] }, "GET /v1/datasets/5": { body: names }, "GET /v1/datasets/6": { body: foods } });
  await expect(page.getByLabel("Other names, separated by ; or |")).toHaveValue("aliases");
  await page.getByText("Settings", { exact: true }).click();
  await page.getByLabel("Random seed").press("Enter");
  await expect(page.getByText("No clear gain over the registry's own names.")).toBeVisible();
  expect(asked.filter((a) => a.method === "POST").map((a) => a.path)).toEqual(["/v1/matching/evaluations"]);
  expect(sent(asked, "/v1/matching/evaluations")).toMatchObject({ queries_dataset_id: 5, registry_dataset_id: 6, query_column: "query", food_code_column: "food_code", group_column: null, registry_label_column: "label", test_size: 0.25, target_accuracy: 0.95 });
});

for (const name of ["experiments", "experiments/2", "experiments/3", "experiments/4", "experiments/new", "explorations", "explorations/1", "explorations/new", "hotspots", "hotspots/1", "hotspots/new", "registry", "registry/1", "registry/2", "predict", "matching"]) {
  test(`${name} fits the screen`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await open(page, `#${name}`, MORE);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText("Loading")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
  });
}
