import { useLoaded } from "../admin/data";
import { Page, Tile } from "../admin/parts";
import { Empty } from "./parts";
import type { View } from "./lab";

interface Overview {
  service: { version: string; environment: string }; safety_notice: string;
  counts: Record<"model_definitions" | "datasets" | "dataset_versions" | "experiments" | "explorations" | "hotspot_analyses" | "model_versions" | "deployed_models", number>;
}

const DOES: [string, string][] = [
  ["Prepares data", "Finds identifiers in an uploaded file, so they can be dropped or replaced. Only the de-identified table is kept."],
  ["Explores", "Looks for groups and unusual records without labels. An exploration is never deployed."],
  ["Trains and compares", "XGBoost, a neural network and logistic regression on the same split, each beside a trivial baseline."],
  ["Judges", "Hold-out and cross-validation, ranges, results per class, and guards against features that give the answer away."],
  ["Watches districts", "Hotspots and trends from aggregated counts, never from individual children."],
  ["Keeps models", "Every version is recorded with its seed and hash. None is used before a clinical review."],
  ["Reads text", "Foods, conditions, symptoms and measurements in English, Chichewa, Tumbuka and Yao, by rules."],
  ["Remembers", "Decisions, findings and warnings, next to the data and models they are about."],
  ["Serves the registry", "An approved and deployed model answers the registry, and nothing else does."],
];

export function OverviewPage({ ask }: View) {
  const from = useLoaded(() => ask<Overview>("GET", "/v1/overview"));
  return (
    <Page title="Overview" from={from}>
      {({ counts: c, service, safety_notice }) => (
        <>
          <p class="lead">Where nutrition data becomes tested models for research, clinical decision support and public health in Malawi.</p>
          <p class="warn">{safety_notice}</p>
          <div class="tiles">
            <Tile label="Planned models" value={c.model_definitions} href="#models" />
            <Tile label="Datasets" value={c.datasets} href="#datasets" />
            <Tile label="Experiments" value={c.experiments} href="#experiments" />
            <Tile label="Explorations" value={c.explorations} href="#explorations" />
            <Tile label="Hotspot analyses" value={c.hotspot_analyses} href="#hotspots" />
            <Tile label="Model versions" value={c.model_versions} href="#registry" />
            <Tile label="Deployed models" value={c.deployed_models} href="#registry" />
          </div>
          {c.datasets === 0 && <Empty title="No datasets yet">Nothing has been trained, and no model can make predictions. It starts with a file under <a href="#datasets">Datasets</a>.</Empty>}
          <h2>What the laboratory does</h2>
          <dl class="does">{DOES.map(([name, what]) => <div key={name}><dt>{name}</dt><dd>{what}</dd></div>)}</dl>
          <p class="warn">A model is experimental until it is validated and approved for its stated use. The laboratory does not yet check fairness between groups, such as sex or district, and does not replace validation in a clinic.</p>
          <p class="quiet">Version {service.version}, {service.environment}.</p>
        </>
      )}
    </Page>
  );
}
