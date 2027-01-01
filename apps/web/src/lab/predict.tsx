import { useEffect, useState } from "preact/hooks";
import { problemOf, useLoaded, type Ask } from "../admin/data";
import { Page, Part, Select } from "../admin/parts";
import { Message, type Note } from "../ui/layout";
import { Bars } from "./charts";
import { at, fig, signed, type View } from "./lab";
import { Empty, Warnings } from "./parts";

interface Model { slug: string; name: string; version: number; approved_by: string | null; clinical_validation_ref: string | null; intended_use: string | null; evaluation: { metric?: string; test?: number | null; baseline?: number | null; n_test?: number | null; rmse?: number | null } }
interface Form extends Model { features: { numeric: string[]; categorical: { name: string; values: string[] }[] } }
interface Answer {
  request_id: string; generated_at: string; safety_notice: string; model: Model; caveats: string[];
  results: { predicted_class?: string | null; predicted_value?: number; probabilities?: Record<string, number>; risk_indicators: { low_confidence: boolean }; notes: string[]; explanation?: { toward: string; drivers: { feature: string; effect: number; direction: string }[]; not_given: string[]; note: string } | null }[];
}

function Estimate({ of: a }: { of: Answer }) {
  const r = a.results[0]!;
  const why = r.explanation;
  return (
    <div class="card" role="status">
      <h2>{r.predicted_class != null ? `Estimate: ${r.predicted_class}` : `Estimate: ${r.predicted_value}`}</h2>
      {r.risk_indicators.low_confidence && <p class="note note--err">Low confidence. The model is unsure or measurements are missing, so do not rely on this.</p>}
      <p class="warn">{a.safety_notice}</p>
      <Warnings of={r.notes} />
      {r.probabilities && <><Bars value="Score" rows={Object.entries(r.probabilities).map(([name, value]) => ({ name, value }))} /><p class="quiet">These are the model's scores, not calibrated chances.</p></>}
      {r.predicted_value != null && a.model.evaluation.rmse != null && <p class="quiet">On test rows it was typically off by {fig(a.model.evaluation.rmse)}.</p>}
      {why && (
        <>
          <h3>Why</h3>
          {why.drivers.length ? <ul class="plain">{why.drivers.map((d) => <li key={d.feature}>{d.feature} {d.direction} the estimate for {why.toward} ({signed(d.effect)} log-odds)</li>)}</ul> : <p class="quiet">Nothing stood out.</p>}
          {why.not_given.length > 0 && <p class="quiet">Left empty, so not counted: {why.not_given.join(", ")}.</p>}
          <p class="quiet">{why.note}</p>
        </>
      )}
      {a.caveats.length > 0 && <ul class="plain">{a.caveats.map((c) => <li key={c}>{c}</li>)}</ul>}
      <p class="quiet">{a.model.name}, version {a.model.version} · {at(a.generated_at)} · request {a.request_id}. What you typed is not stored.</p>
    </div>
  );
}

function Case({ ask, slug }: { ask: Ask; slug: string }) {
  const from = useLoaded(() => ask<Form>("GET", `/v1/predict/${slug}`), slug);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  useEffect(() => { setAnswer(null); setNote(null); }, [slug]);

  async function estimate(event: Event, model: Form) {
    event.preventDefault();
    const sent = new FormData(event.currentTarget as HTMLFormElement);
    const record: Record<string, string | number> = {};
    for (const n of model.features.numeric) if (sent.get(`f:${n}`)) record[n] = Number(sent.get(`f:${n}`));
    for (const c of model.features.categorical) if (sent.get(`f:${c.name}`)) record[c.name] = String(sent.get(`f:${c.name}`));
    setNote(null);
    setAnswer(null);
    try { setAnswer(await ask<Answer>("POST", `/v1/predict/${slug}`, { body: { records: [record] } })); } catch (error) { setNote({ kind: "err", text: problemOf(error) }); }
  }
  return (
    <Part from={from}>
      {(m) => (
        <>
          <p class="quiet"><b>For:</b> {m.intended_use ?? "not stated"}<br />Version {m.version}, approved by {m.approved_by ?? "unknown"}. Evidence: {m.clinical_validation_ref ?? "none"}. Test {m.evaluation.metric} {fig(m.evaluation.test)}, baseline {fig(m.evaluation.baseline)}, on {fig(m.evaluation.n_test)} rows.</p>
          <form class="card form" aria-label="One case" onSubmit={(e) => void estimate(e, m)}>
            <div class="form form--inline">
              {m.features.numeric.map((n) => <div key={n} class="field"><label for={`f:${n}`}>{n}</label><input id={`f:${n}`} name={`f:${n}`} type="number" step="any" inputMode="decimal" /></div>)}
              {m.features.categorical.map((c) => <div key={c.name} class="field"><label for={`f:${c.name}`}>{c.name}</label><select id={`f:${c.name}`} name={`f:${c.name}`}><option value="">Not known</option>{c.values.map((v) => <option key={v}>{v}</option>)}</select></div>)}
            </div>
            <Message note={note} />
            <div class="actions"><button class="btn btn--primary" type="submit">Estimate</button></div>
          </form>
          {answer && <Estimate of={answer} />}
        </>
      )}
    </Part>
  );
}

export function PredictPage({ ask }: View) {
  const from = useLoaded(() => ask<{ safety_notice: string; models: Model[] }>("GET", "/v1/predict"));
  const [picked, setPicked] = useState("");
  return (
    <Page title="Predict" from={from}>
      {({ models, safety_notice }) => {
        const slug = models.find((m) => m.slug === picked)?.slug ?? models[0]?.slug;
        return (
          <>
            <p class="warn">{safety_notice} Type measurements only, never names, phone or ID numbers.</p>
            {slug ? <><Select label="Model" options={models.map((m) => [m.slug, `${m.name}, version ${m.version}`])} value={slug} onPick={setPicked} /><Case ask={ask} slug={slug} /></>
              : <Empty title="No model is deployed">One can answer only after a clinical reviewer approved it and an admin deployed it, in the registry.</Empty>}
          </>
        );
      }}
    </Page>
  );
}
