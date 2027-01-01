import { Message } from "../ui/layout";
import { Bars } from "./charts";
import { JobList, JobPage, type Job } from "./job";
import { fig, go, share, signed, words, type View } from "./lab";
import { Figure, Warnings, Words } from "./parts";
import { useSend } from "./send";
import { label, language } from "./words";

interface Score { precision: number | null; recall: number | null; f1: number | null; support: number }
interface Scores { macro_f1: number | null; per_label: Record<string, Score>; per_language: Record<string, Score>; per_language_label: Record<string, Record<string, Score>> }
interface Verdict { verdict: string; difference: number | null; support?: number }
/** What a training run found. A registered model keeps a frozen copy. */
export interface Trained {
  error?: string; notice?: string; warnings?: string[]; skipped_misaligned?: number; engine: string; labels: string[]; config: { n_iter?: number; dropout?: number; chosen_C?: number; seed?: number };
  split: { train_documents: number; validation_documents?: number; test_documents: number; train_by_language: Record<string, number>; test_by_language: Record<string, number>; train_by_label: Record<string, number> };
  validation?: { best_epoch?: number; note?: string } | null; majority_class?: { class: string; test_accuracy: number; note: string } | null; model: Scores; rules: Scores;
  comparison: { overall: Verdict; per_label: Record<string, Verdict>; per_language: Record<string, Verdict>; note: string }; loss_by_epoch?: number[];
}
interface Run extends Job { corpus_name: string | null; corpus_version: number | null; task: string; trial: boolean; summary?: { macro_f1_model?: number | null; macro_f1_rules?: number | null; overall_verdict?: string; error?: string }; results?: Trained | null }

const TASK: Record<string, string> = { ner: "Finds foods, conditions and the rest", langid: "Tells the language", classify: "Tells the kind of text" };
const TRIED = "Only tried out. There were too few texts for a model to trust, so it can't be registered.";

export function TrainedResult({ of: r }: { of: Trained }) {
  const { model, rules, comparison: c, split } = r;
  const spoken = [...new Set([...Object.keys(split.train_by_language), ...Object.keys(split.test_by_language)])].sort();
  const names = [...(r.labels.length ? r.labels : Object.keys(model.per_label))].sort();
  return (
    <>
      <div class="tiles">
        <Figure label="Model, macro F1">{fig(model.macro_f1)}</Figure>
        <Figure label="Rule engine, macro F1">{fig(rules.macro_f1)}</Figure>
        <Figure label="Test texts" note={`trained on ${split.train_documents}`}>{split.test_documents}</Figure>
      </div>
      <p class="warn"><b>{words(c.overall.verdict)}.</b> {c.overall.difference != null && `The gap in F1 is ${signed(c.overall.difference)}, on ${c.overall.support} things to find. `}{c.note}</p>
      {r.majority_class && <p class="quiet">Always answering "{label(r.majority_class.class)}" would be right {share(r.majority_class.test_accuracy)} of the time. {r.majority_class.note}</p>}
      <div class="card"><h3>F1 by label</h3><Bars value="Model" beside="Rule engine" rows={names.map((k) => ({ name: label(k), value: model.per_label[k]?.f1, beside: rules.per_label[k]?.f1 }))} /></div>
      <Words label="By label" head={["Label", "Trained on", "In the test", "Precision", "Recall", "Gap", "Verdict"]} rows={names.map((k) => { const s = model.per_label[k]; return [label(k), split.train_by_label[k] ?? 0, s?.support ?? 0, fig(s?.precision), fig(s?.recall), signed(c.per_label[k]?.difference), c.per_label[k]?.verdict ?? ""]; })} />
      <div class="card"><h3>F1 by language</h3><Bars value="Model" beside="Rule engine" rows={spoken.map((l) => ({ name: language(l), value: model.per_language[l]?.f1, beside: rules.per_language[l]?.f1 }))} /></div>
      <Words label="By language" head={["Language", "Training texts", "Test texts", "Gap", "Verdict"]} rows={spoken.map((l) => [language(l), split.train_by_language[l] ?? 0, split.test_by_language[l] ?? 0, signed(c.per_language[l]?.difference), split.test_by_language[l] ? c.per_language[l]?.verdict ?? "" : "not tested"])} />
      {Object.keys(model.per_language_label).length > 0 && (
        <details><summary>Each label in each language</summary><Words label="F1 of the model and the rules, by language and label" head={["Language", ...names.map(label)]} rows={spoken.map((l) => [language(l), ...names.map((k) => { const s = model.per_language_label[l]?.[k]; return s ? `${fig(s.f1)}, rules ${fig(rules.per_language_label[l]?.[k]?.f1)} (${s.support})` : ""; })])} /></details>
      )}
      {r.loss_by_epoch && r.loss_by_epoch.length > 1 && <p class="quiet">The training loss went from {r.loss_by_epoch[0]} to {r.loss_by_epoch.at(-1)} over {r.loss_by_epoch.length} passes. It should fall and then level off.</p>}
    </>
  );
}

function Register({ ask, id }: { ask: View["ask"]; id: number }) {
  const { busy, note, send } = useSend();
  function register(event: Event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    void send(async () => go(`corpora/model-${(await ask<{ id: number }>("POST", "/v1/nlp/models", { body: { training_run_id: id, name: String(form.get("name")).trim(), intended_use: String(form.get("use")).trim() } })).id}`));
  }
  return (
    <details class="card">
      <summary>Register it as a model version</summary>
      <form class="form" onSubmit={register}>
        <p class="quiet">This keeps a frozen copy. Another person must review it, one language at a time, before it can be used.</p>
        <div class="field"><label for="name">Name of the model</label><input id="name" name="name" type="text" required pattern="[a-z0-9][a-z0-9\-]{2,62}" title="3 to 63 small letters, digits and hyphens" placeholder="nlp-ner-xx" autocapitalize="off" /></div>
        <div class="field"><label for="use">What it is for, and where</label><textarea id="use" name="use" required minLength={20} maxLength={2000} rows={3} placeholder="e.g. Suggest foods in de-identified notes for a person to confirm. Not a diagnosis." /></div>
        <Message note={note} />
        <div class="actions"><button class="btn btn--primary" type="submit" disabled={busy}>Register</button></div>
      </form>
    </details>
  );
}

export function NlpRun({ view }: { view: View }) {
  return (
    <JobPage<Run> view={view} path="/v1/nlp/training" all="corpora/runs" allTitle="All training runs" title="Training run" wrong={(r) => r.results?.error}
      about={(r) => `${TASK[r.task] ?? r.task} · ${r.corpus_name}, version ${r.corpus_version}`}>
      {(r) => r.results && (
        <>
          {r.trial && <p class="note note--err">{TRIED}</p>}
          <Warnings of={[...(r.results.notice ? [r.results.notice] : []), ...(r.results.warnings ?? [])]} />
          {r.results.skipped_misaligned ? <p class="warn">{r.results.skipped_misaligned} texts were skipped, because a mark ended inside a word.</p> : null}
          <TrainedResult of={r.results} />
          <p class="quiet">{r.results.engine}{r.results.config.n_iter ? `, ${r.results.config.n_iter} passes, dropout ${r.results.config.dropout}` : `, C ${r.results.config.chosen_C}`}, seed {r.results.config.seed}.{r.results.validation?.best_epoch ? ` Pass ${r.results.validation.best_epoch} was the best.` : ""} {r.results.validation?.note}</p>
          {!r.trial && view.can("write:models") && <Register ask={view.ask} id={r.id} />}
        </>
      )}
    </JobPage>
  );
}

const says = ({ summary: s, corpus_name, corpus_version, trial }: Run) => `${corpus_name}, version ${corpus_version}${trial ? ", only tried out" : ""}${s?.macro_f1_model != null ? `. Macro F1 ${fig(s.macro_f1_model)}, rules ${fig(s.macro_f1_rules)}, ${s.overall_verdict}` : ""}`;

export function NlpRuns({ view }: { view: View }) {
  return <JobList<Run> view={view} path="/v1/nlp/training" page="corpora" link={(r) => `corpora/run-${r.id}`} title="Training runs" none="No training runs yet" name={(r) => `${r.id}. ${TASK[r.task] ?? r.task}`} says={says}
    lead="Each one trains on one version of the marked texts, and is scored on texts kept apart. Start one from the page of the texts." />;
}
