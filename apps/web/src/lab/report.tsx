import { number, percent } from "../lib/show";
import { Bars, Sides } from "./charts";
import { fig, range, share } from "./lab";
import { Figure, Words } from "./parts";

type Scores = Record<string, number | null | undefined>;
interface Side { algorithm: string; test: Scores; cv_mean: number; cv_sd: number }
interface Term { feature: string; level?: string | null; coefficient: number; odds_ratio?: number; odds_ratio_per_unit?: number | null }
interface Check { brier: number; log_loss: number; ece: number; reliability: { range: [number, number]; n: number; mean_confidence: number; observed_accuracy: number }[] }

/** What one training run found, as the laboratory keeps it. */
export interface Metrics {
  task: "classification" | "regression"; algorithm?: string; error?: string; n_train: number; n_test: number;
  features: { numeric: string[]; categorical: string[] }; model_settings?: { hidden_layers?: number[]; iterations_used?: number; C?: number; calibration?: string };
  baseline: Scores; test: Scores; cv: Scores;
  per_class?: Record<string, { precision: number; recall: number; f1: number; support: number }>;
  confusion_matrix?: { labels: string[]; matrix: number[][] };
  comparison?: { selected: Side; xgboost: Side; summary: string; difference: number; difference_ci95: number[]; reference_settings: { n_estimators: number; max_depth: number; learning_rate: number } } | null;
  coefficients?: { binary: boolean; outcomes: { class: string; n_terms: number; terms: Term[] }[]; rare_levels_hidden: number; reading_guide: string; note: string } | null;
  calibration?: { method: string; n_test: number; summary: string; after: Check; before?: Check | null; brier_note: string } | null;
  feature_importance?: { feature: string; share: number }[]; importance_method?: string; warnings?: string[]; limitations?: string[];
}
// Beside the scores, the laboratory also keeps their ranges and the name of the baseline.
const ci = (of: Scores, name: string) => of[name] as unknown as number[] | undefined;
const strategy = (of: Scores) => (of as unknown as { strategy?: string }).strategy ?? "";
const KNOWN: Record<string, string> = { xgboost: "XGBoost", mlp: "Neural network", logistic: "Logistic regression" };
export const algorithm = (name: string | undefined) => KNOWN[name ?? "xgboost"] ?? name ?? "";

const SCORES: Record<Metrics["task"], [string, string][]> = {
  classification: [["macro_f1", "Macro F1"], ["balanced_accuracy", "Balanced accuracy"], ["accuracy", "Accuracy"], ["roc_auc", "ROC AUC"]],
  regression: [["r2", "R²"], ["rmse", "RMSE, lower is better"], ["mae", "MAE, lower is better"]],
};

/** The score that matters, beside the trivial baseline. */
export function Result({ of: m }: { of: Metrics }) {
  const { test: t, baseline: b, cv } = m;
  const many = m.task === "classification";
  return (
    <>
      <div class="tiles">
        {many ? <>
          <Figure label="Macro F1" note={`95% range ${range(ci(t, "macro_f1_ci95"))}`}>{fig(t.macro_f1)}</Figure>
          <Figure label="Baseline macro F1">{fig(b.macro_f1)}</Figure>
        </> : <>
          <Figure label="R²" note={`baseline ${fig(b.r2)}`}>{fig(t.r2)}</Figure>
          <Figure label="RMSE" note={`95% range ${range(ci(t, "rmse_ci95"))}`}>{fig(t.rmse)}</Figure>
          <Figure label="Baseline RMSE">{fig(b.rmse)}</Figure>
          <Figure label="MAE">{fig(t.mae)}</Figure>
        </>}
        <Figure label="Rows it was tested on">{number(m.n_test)}</Figure>
      </div>
      {many && <div class="card"><Bars value="Model" beside="Baseline" rows={SCORES.classification.filter(([k]) => t[k] != null).map(([k, name]) => ({ name, value: t[k], beside: k === "roc_auc" ? b[k] ?? 0.5 : b[k] }))} /></div>}
      <p class="quiet">Baseline: {strategy(b)}. {many && "The model has to beat it, with the whole 95% range above it. "}
        Cross-validation on the training rows gave {many ? "macro F1" : "R²"} {fig(many ? cv.macro_f1_mean : cv.r2_mean)} ± {fig(many ? cv.macro_f1_sd : cv.r2_sd)}. If the test is far below that, the model does not carry over to new rows.</p>
    </>
  );
}

export function PerClass({ of: m }: { of: Metrics }) {
  const cm = m.confusion_matrix;
  return (
    <>
      <h2>For each class</h2>
      <Words label="Scores for each class" head={["Class", "Precision", "Recall", "F1", "Test rows"]} rows={Object.entries(m.per_class ?? {}).map(([c, s]) => [c, s.precision, s.recall, s.f1, s.support])} />
      {cm && <>
        <h3>Right and wrong</h3>
        <p class="quiet">Each row is the true class. Each column is what the model said.</p>
        <Words label="True and predicted classes" head={["True class", ...cm.labels.map((l) => `Said ${l}`)]} rows={cm.matrix.map((row, i) => [cm.labels[i], ...row])} />
      </>}
    </>
  );
}

function Against({ of: m }: { of: Metrics }) {
  const c = m.comparison;
  if (!c) return null;
  const name = algorithm(c.selected.algorithm);
  const s = c.reference_settings;
  return (
    <>
      <h2>{name} beside XGBoost</h2>
      <p class="warn">{c.summary}</p>
      <Words label={`${name} beside XGBoost`} head={["Score", name, "XGBoost"]} rows={[
        ...SCORES[m.task].map(([k, label]) => [label, fig(c.selected.test[k]), fig(c.xgboost.test[k])]),
        ["Cross-validation", `${fig(c.selected.cv_mean)} ± ${fig(c.selected.cv_sd)}`, `${fig(c.xgboost.cv_mean)} ± ${fig(c.xgboost.cv_sd)}`]]} />
      <p class="quiet">The gap is {fig(c.difference)}, 95% range {range(c.difference_ci95)}. Both saw the same rows, folds and weights. XGBoost used its usual settings ({s.n_estimators} trees, depth {s.max_depth}, learning rate {s.learning_rate}) and was not tuned.</p>
    </>
  );
}

const term = (t: Term) => (t.level != null ? `${t.feature} = ${t.level}` : t.feature);
const three = (n: number | null | undefined) => (n == null ? "" : Number(n.toPrecision(3)));

function Coefficients({ of: c }: { of: NonNullable<Metrics["coefficients"]> }) {
  return (
    <>
      <h2>Coefficients</h2>
      <p class="quiet">{c.reading_guide}</p>
      {c.outcomes.map((o) => (
        <div key={o.class} class="card">
          <h3>Outcome: {o.class}</h3>
          <p class="quiet">To the right raises the chance of this outcome. To the left lowers it.</p>
          <Sides rows={o.terms.map((t) => ({ name: term(t), value: t.coefficient }))} />
          {c.binary && <Words label={`Odds ratios for ${o.class}`} head={["Feature", "Odds ratio", "For one unit more"]} rows={o.terms.map((t) => [term(t), three(t.odds_ratio), three(t.odds_ratio_per_unit)])} />}
          {o.n_terms > o.terms.length && <p class="quiet">The {o.terms.length} largest of {o.n_terms}.</p>}
        </div>
      ))}
      <p class="quiet">{c.rare_levels_hidden > 0 && "Categories seen in fewer than 10 training rows are not listed. "}{c.note}</p>
    </>
  );
}

function Calibration({ of: c }: { of: NonNullable<Metrics["calibration"]> }) {
  const line = (name: string, k: Check) => [name, fig(k.brier), fig(k.log_loss), fig(k.ece)];
  return (
    <>
      <h2>Can its percentages be believed?</h2>
      <p class="warn">{c.summary}</p>
      <Words label="Calibration" head={["Probabilities", "Brier score", "Log loss", "Calibration error"]} rows={c.before ? [line("Before recalibration", c.before), line(`After (${c.method})`, c.after)] : [line("The model's own", c.after)]} />
      {c.after.reliability.length > 0 && <div class="card">
        <h3>How sure it was, and how often it was right</h3>
        <Bars value="Was right" beside="Was this sure" rows={c.after.reliability.map((r) => ({ name: `${share(r.range[0])} to ${share(r.range[1])} sure, ${r.n} rows`, value: r.observed_accuracy, beside: r.mean_confidence }))} />
      </div>}
      <p class="quiet">{c.brier_note}</p>
    </>
  );
}

/** Everything but the headline result. */
export function Details({ of: m }: { of: Metrics }) {
  const top = (m.feature_importance ?? []).slice(0, 12);
  return (
    <>
      {m.task === "classification" && <PerClass of={m} />}
      <Against of={m} />
      {m.coefficients && <Coefficients of={m.coefficients} />}
      {m.calibration && <Calibration of={m.calibration} />}
      <h2>What the model relied on</h2>
      <div class="card">
        <Bars value="Share" rows={top.map((f) => ({ name: f.feature, value: f.share }))} />
        <p class="quiet">{!m.importance_method || m.importance_method === "gain" ? "Each feature's share of the total gain." : `Measured by: ${m.importance_method}.`} It shows what the model used, not what causes the outcome.</p>
      </div>
      <p class="quiet">Trained on {number(m.n_train)} rows ({percent(Math.round((100 * m.n_train) / (m.n_train + m.n_test)))}) with: {[...m.features.numeric, ...m.features.categorical].join(", ")}.</p>
    </>
  );
}
