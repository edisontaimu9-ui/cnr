import { h, render, type FunctionComponent } from "preact";
import { Install, startApp } from "../app/install";
import { ThemeButton } from "../ui/layout";
import "../styles/main.css";
import "../styles/site.css";
import "../styles/docs.css";
import { Contact } from "./contact";
import { Health, Lookup, Numbers } from "./live";
import { movedTo } from "./old-links";

/** The live parts of the written pages. Each fills the element that names it. */
type Part = FunctionComponent<any>;
const PARTS: Record<string, () => Part | Promise<Part>> = {
  theme: () => ThemeButton, install: () => Install, contact: () => Contact, health: () => Health, lookup: () => Lookup, numbers: () => Numbers,
  submit: () => import("./submit").then((m) => m.Submit),
  support: () => import("./support").then((m) => m.Support),
  find: () => import("../docs/live").then((m) => m.Find), samples: () => import("../docs/live").then((m) => m.Samples),
  status: () => import("../docs/live").then((m) => m.Status), try: () => import("../docs/try").then((m) => m.Try),
};

startApp();
const moved = movedTo(location.hash);
if (moved) location.replace(moved);

for (const place of document.querySelectorAll<HTMLElement>("[data-part]")) {
  void Promise.resolve(PARTS[place.dataset.part!]?.()).then((Part) => {
    if (!Part) return;
    place.replaceChildren();
    render(h(Part, JSON.parse(place.dataset.props ?? "{}")), place);
  });
}
