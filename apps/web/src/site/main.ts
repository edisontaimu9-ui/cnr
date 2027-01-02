import { h, render, type FunctionComponent } from "preact";
import { ThemeButton } from "../ui/layout";
import "../styles/main.css";
import "../styles/site.css";
import { Contact } from "./contact";
import { Health, Lookup, Numbers } from "./live";
import { movedTo } from "./old-links";

/** The live parts of the written pages. Each fills the element that names it. */
const PARTS: Record<string, () => FunctionComponent | Promise<FunctionComponent>> = {
  theme: () => ThemeButton, contact: () => Contact, health: () => Health, lookup: () => Lookup, numbers: () => Numbers,
  submit: () => import("./submit").then((m) => m.Submit),
  support: () => import("./support").then((m) => m.Support),
};

const moved = movedTo(location.hash);
if (moved) location.replace(moved);

for (const place of document.querySelectorAll<HTMLElement>("[data-part]")) {
  void Promise.resolve(PARTS[place.dataset.part!]?.()).then((Part) => {
    if (!Part) return;
    place.replaceChildren();
    render(h(Part, null), place);
  });
}
