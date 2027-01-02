import type { ComponentChildren } from "preact";
import { Live } from "./frame";
import { Home } from "./home";
import { LEGAL, LegalPage } from "./legal";

export interface SitePage { path: string; title: string; description: string; view: ComponentChildren; wide?: boolean; hidden?: boolean }

const Head = ({ over, title, children }: { over: string; title: string; children: ComponentChildren }) => <header><p class="eyebrow">{over}</p><h1>{title}</h1><p class="lead">{children}</p></header>;
const NEEDS = <noscript><p class="warn">This form needs JavaScript.</p></noscript>;

const SubmitPage = () => (
  <section>
    <Head over="Community" title="Submit a packaged food">Add a packaged product that is missing. Every submission is checked by a person before it is published, then everybody can find it.</Head>
    <div class="columns-2">
      <div class="card"><h2>How it works</h2><ol class="plain"><li><strong>Choose a way.</strong> Photograph the pack, or type in what its label says.</li><li><strong>Fill in what is required.</strong></li><li><strong>Press Submit.</strong> A reviewer checks it, and whether its calories fit its protein, carbohydrate and fat.</li></ol></div>
      <div class="card"><h2>What you need</h2><ul class="plain"><li>The barcode, 8 to 14 digits</li><li>For photos: one to five, sharp and well lit, with the whole nutrition label</li><li>To type it in: the product's name and its energy in kcal</li></ul></div>
    </div>
    <Live part="submit" block>{NEEDS}</Live>
  </section>
);

const SupportPage = () => (
  <section>
    <Head over="Support" title="Support Chakudya">Chakudya is a free nutrition registry for Malawi, built and run by Edison Taimu. If it is useful to you, a contribution helps to keep it online and its food data growing.</Head>
    <Live part="support" block>{NEEDS}</Live>
    <div class="columns-2">
      <div class="card"><h2>How it works</h2><ol class="plain"><li><strong>Choose an amount</strong> and press the button.</li><li><strong>Pay on PayChangu's secure page</strong> with mobile money, bank transfer or card.</li><li><strong>Come back here</strong>, and we confirm the payment.</li></ol></div>
      <div class="card"><h2>Good to know</h2><ul class="plain"><li>PayChangu handles the payment. Your card or mobile money details never touch this site.</li><li>A contribution is a gift. It does not change your API access or limits.</li><li>Chakudya stays free whether or not you contribute.</li></ul></div>
    </div>
  </section>
);

const Missing = () => (
  <section class="narrow">
    <Head over="404" title="There is nothing here">The page may have moved, or its address was mistyped.</Head>
    <div class="actions"><a class="btn btn--primary" href="/">Home page</a><a class="btn" href="/nutrimind/">Ask NutriMind</a></div>
  </section>
);

const Offline = () => (
  <section class="narrow">
    <Head over="No connection" title="You are offline">This page is not saved on your device yet. The guides, and any page you have opened before, can be read without a connection. Answers from NutriMind and the API always need one.</Head>
    <div class="actions"><a class="btn btn--primary" href="/docs/getting-started/">Read the guides</a><a class="btn" href="/nutrimind/">My NutriMind chats</a></div>
  </section>
);

export const PAGES: SitePage[] = [
  { path: "/", title: "", wide: true, view: <Home />, description: "Open nutrition data and intelligence for Malawi: food composition, growth assessment, nutrition calculators and clinical nutrition, with a free API." },
  { path: "/submit/", title: "Submit a packaged food", view: <SubmitPage />, description: "Add a missing packaged product to the Chakudya Nutrition Registry by photographing its label or typing in its details." },
  { path: "/support/", title: "Support Chakudya", view: <SupportPage />, description: "Help to keep the Chakudya Nutrition Registry free and online with a contribution by mobile money, bank transfer or card." },
  ...LEGAL.map((l): SitePage => ({ path: `/legal/${l.id}/`, title: l.title, description: l.lead, view: <LegalPage of={l} /> })),
  { path: "/offline.html", title: "Offline", hidden: true, view: <Offline />, description: "You are offline, and this page is not saved on your device." },
  { path: "/404.html", title: "Not found", hidden: true, view: <Missing />, description: "There is nothing at this address." },
];
