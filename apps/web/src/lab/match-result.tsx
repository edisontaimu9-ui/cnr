import { count, number } from "../lib/show";
import { Bars } from "./charts";
import { fig, range, share, signed } from "./lab";
import { Figure, Words } from "./parts";

interface Hits { top1: number; top3: number; top5?: number | null; top1_95_range?: [number, number] }
/** What an evaluation of food-name matching found. */
export interface Matching {
  n_registry_foods: number; n_foods_in_queries: number; n_train: number; n_test: number; learned: Hits; names_only: Hits; warnings?: string[]; note: string;
  cleaning: { rows_in: number; rows_used: number; dropped_empty_or_too_long: number; dropped_unknown_food_code: number; dropped_conflicting_labels: number };
  exact_match_rule: { coverage: number; answered_accuracy: number | null }; learning_effect: { top1_difference: number | null; "95_range": [number, number] | null; verdict: string; note: string };
  not_already_a_registry_name: { trivial_share: number; note?: string; learned?: Hits; names_only?: Hits };
  abstention: { threshold_chosen_on_training: number | null; holdout_at_threshold?: { coverage: number; answered_accuracy: number | null } | null; holdout_table: { threshold: number; answered: number; coverage: number; answered_accuracy: number | null }[] };
  groups?: { group: string; n_test: number; note?: string; learned_top1?: number | null; names_only_top1?: number | null }[] | null; most_confused_foods: { true_food_code: string; predicted_food_code: string; count: number }[];
}
const VERDICT: Record<string, string> = { learning_helps: "Learning from labelled names helps", learning_hurts: "Learning from labelled names does harm", no_clear_difference: "No clear gain over the registry's own names" };

export function MatchResult({ of: r }: { of: Matching }) {
  const { learning_effect: gain, not_already_a_registry_name: hard, abstention: a, cleaning: c } = r;
  const sides = (one: Hits, two: Hits) => [["the first", "top1"], ["the first 3", "top3"], ["the first 5", "top5"]].filter(([, k]) => one[k as "top1"] != null).map(([name, k]) => ({ name: `Right food in ${name}`, value: one[k as "top1"], beside: two[k as "top1"] }));
  return (
    <>
      <div class="tiles">
        <Figure label="Right first time" note={`95% range ${range(r.learned.top1_95_range, share)}`}>{share(r.learned.top1)}</Figure>
        <Figure label="With the registry's names only" note={`95% range ${range(r.names_only.top1_95_range, share)}`}>{share(r.names_only.top1)}</Figure>
        <Figure label="Names an exact match can answer" note={`right ${share(r.exact_match_rule.answered_accuracy)}`}>{share(r.exact_match_rule.coverage)}</Figure>
      </div>
      <p class="warn"><b>{VERDICT[gain.verdict] ?? gain.verdict}.</b> The gap is {signed(gain.top1_difference == null ? null : Math.round(gain.top1_difference * 1000) / 10)} points, 95% range {range(gain["95_range"], share)}. {gain.note}</p>
      <div class="card"><h3>All {number(r.n_test)} test names</h3><Bars value="Learned" beside="Registry names only" rows={sides(r.learned, r.names_only)} /></div>
      <div class="card">
        <h3>Only names that are not already in the registry</h3>
        {hard.learned && hard.names_only ? <Bars value="Learned" beside="Registry names only" rows={sides(hard.learned, hard.names_only)} /> : <p class="quiet">{hard.note}</p>}
        <p class="quiet">{share(hard.trivial_share)} of the test names are exactly a registry name.</p>
      </div>
      <h3>When to ask a person to look again</h3>
      <p class="quiet">{a.threshold_chosen_on_training == null ? "No similarity reached the accuracy asked for, so a person must check every match." : `Below a similarity of ${a.threshold_chosen_on_training}, chosen on training names only.`}
        {a.holdout_at_threshold && ` Above it were ${share(a.holdout_at_threshold.coverage)} of the test names, and ${share(a.holdout_at_threshold.answered_accuracy)} of those were right.`} A similarity is not a probability.</p>
      <details><summary>Other limits</summary><Words label="Similarity limits" head={["Similarity", "Above it", "Share", "Right"]} rows={a.holdout_table.map((t) => [fig(t.threshold), number(t.answered), share(t.coverage), share(t.answered_accuracy)])} /></details>
      {r.groups && r.groups.length > 0 && <><h3>By group</h3><Words label="By group" head={["Group", "Test names", "Learned", "Registry names only"]} rows={r.groups.map((g) => [g.group, number(g.n_test), g.learned_top1 == null ? g.note : share(g.learned_top1), share(g.names_only_top1)])} /></>}
      {r.most_confused_foods.length > 0 && <><h3>Foods it mixes up</h3><Words label="Foods it mixes up" head={["Right code", "It said", "Times"]} rows={r.most_confused_foods.map((f) => [f.true_food_code, f.predicted_food_code, f.count])} /></>}
      <p class="quiet">{number(r.n_registry_foods)} registry foods. {count(r.n_train, "name")} to learn from and {number(r.n_test)} for the test, used from {number(c.rows_in)} rows. Dropped: {c.dropped_empty_or_too_long} empty or too long, {c.dropped_unknown_food_code} with an unknown code, {c.dropped_conflicting_labels} that disagree. {r.note}</p>
    </>
  );
}
