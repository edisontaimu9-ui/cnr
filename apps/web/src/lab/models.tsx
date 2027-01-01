import { useLoaded } from "../admin/data";
import { Entry, Page } from "../admin/parts";
import { words, type View } from "./lab";

interface Model { slug: string; name: string; task_type: string; description: string; status: string }
interface Version { model_slug: string; version: number; status: string }

export function ModelsPage({ ask, can }: View) {
  const from = useLoaded(() => Promise.all([
    ask<Model[]>("GET", "/v1/catalog"),
    can("read:models") ? ask<Version[]>("GET", "/v1/models/versions?limit=200") : Promise.resolve([])]));
  return (
    <Page title="Models" from={from}>
      {([models, versions]) => (
        <>
          <p class="lead">What the laboratory is meant to predict. A model can be used only after evaluation, outside validation and a clinical reviewer's approval.</p>
          <div class="list">
            {models.map((m) => {
              const ready = versions.filter((v) => v.model_slug === m.slug && (v.status === "deployed" || v.status === "approved"));
              return (
                <Entry key={m.slug} title={m.name} mark={words(m.status)} mood={ready.some((v) => v.status === "deployed") ? "good" : undefined}>
                  {m.description}<br />Task: {words(m.task_type)}{ready.map((v) => ` · version ${v.version} ${v.status}`)}
                </Entry>
              );
            })}
          </div>
        </>
      )}
    </Page>
  );
}
