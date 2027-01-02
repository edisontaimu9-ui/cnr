import { useState } from "preact/hooks";
import { when } from "../lib/show";
import { useLoaded, type Ask } from "./data";
import { labelOf } from "./food-fields";
import { FoodHistory } from "./food-history";
import { Chips, Entry, Long, Page, type Mood } from "./parts";

type Kind = "key_created" | "key_revoked" | "packaged_approved" | "packaged_rejected" | "food_added" | "food_changed" | "food_deleted";
interface Event { type: Kind; at: string; actor: string | null; subject: string; detail: string; ref: string }
interface Activity { sources: { api_keys: boolean; packaged_reviews: boolean; food_changes: boolean }; events: Event[] }
type Group = "all" | "key" | "packaged" | "food";
const SAYS: Record<Kind, [string, Mood]> = {
  key_created: ["key created", "good"], key_revoked: ["key revoked", "bad"], packaged_approved: ["food approved", "good"], packaged_rejected: ["food rejected", "bad"],
  food_added: ["food added", "good"], food_changed: ["food changed", "fair"], food_deleted: ["food deleted", "bad"] };
const detailOf = (e: Event) => (e.type === "food_changed" ? e.detail.split(", ").map(labelOf).join("; ") : e.detail);

export function ActionsPage({ ask }: { ask: Ask }) {
  const [group, setGroup] = useState<Group>("all");
  const [fresh, setFresh] = useState(0); // the button, and not the minute, starts the list of foods again
  const from = useLoaded(() => ask<{ data: Activity }>("GET", "/admin/activity?limit=100").then((r) => r.data));
  return (
    <Page title="Admin actions" from={{ ...from, reload: async () => { setFresh((n) => n + 1); await from.reload(); } }} choose={<Chips label="Kind" options={[["all", "All"], ["key", "Keys"], ["packaged", "Food reviews"], ["food", "Foods"]]} value={group} onPick={setGroup} />}>
      {(a) => (group === "food" ? <FoodHistory key={fresh} ask={ask} /> :
        <>
          {!Object.values(a.sources).every(Boolean) && <p class="warn">Some actions could not be read, so this list is not complete.</p>}
          <Long key={group} items={a.events.filter((e) => group === "all" || e.type.startsWith(group))} step={15} none="No admin actions yet.">
            {(e) => (
              <Entry key={`${e.type} ${e.ref}`} title={e.subject} mark={SAYS[e.type][0]} mood={SAYS[e.type][1]}>
                {when(e.at)}{e.detail && ` · ${detailOf(e)}`}{e.actor && ` · by ${e.actor}`}
              </Entry>
            )}
          </Long>
          <p class="quiet">The latest 100. Keys that developers make for themselves are not listed, and older keys do not say who made them.</p>
        </>
      )}
    </Page>
  );
}
