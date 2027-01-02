import type { ComponentChildren } from "preact";
import { Live } from "./frame";

const UPDATED = "2 January 2027";
type Part = [id: string, title: string, says: ComponentChildren];
export interface Legal { id: string; title: string; lead: string; first: ComponentChildren; strong?: boolean; parts: Part[] }

const P = ({ children }: { children: ComponentChildren }) => <p>{children}</p>;
const List = ({ children }: { children: ComponentChildren }) => <ul>{children}</ul>;
const CONTACT = <>Questions or requests? <Live part="contact" /></>;

export const LEGAL: Legal[] = [
  {
    id: "privacy", title: "Privacy Policy", lead: "What this site and the Chakudya API collect, why, and the choices you have.",
    first: <><strong>In short:</strong> we collect only what is needed to run the service and your account. We do not sell personal data, and there is no advertising and no tracker on this site.</>,
    parts: [
      ["collect", "What we collect", <List>
        <li><strong>An account, if you make one.</strong> Your email address, and a password that is kept only in a form nobody can read back. If you sign in with Google or Facebook, the email address of that account.</li>
        <li><strong>API requests.</strong> How often each route is used, and a short line for requests that fail or are slow: the route, its result, how long it took and a request ID. They are used to keep the service safe and working.</li>
        <li><strong>FHIR audit events.</strong> Requests under <code>/fhir</code> leave a record with the route, the result, the request ID and the name of the key. What was sent and answered, tokens and full IP addresses are not in it.</li>
        <li><strong>NutriMind.</strong> Your question, and the last few messages of the chat, are sent to our API to be answered. Your chats are kept only in your browser. A short note of each question is kept by us under a random ID, with no name or account, unless you switch that off. If you rate an answer, we keep the question, the answer and your rating.</li>
        <li><strong>Foods you submit.</strong> The barcode and the values, and who reviewed them. Photos are read and then dropped. We don't ask who you are.</li>
        <li><strong>What you send to a calculator.</strong> It is used to answer you. Calculators keep nothing, unless a route says that it stores data.</li>
      </List>],
      ["browser", "Kept on your device", <><P>A few things are kept in your browser so that the site works the way you left it. None of them tells us who you are.</P><List>
        <li>The theme you chose, dark or light.</li>
        <li>Your NutriMind chats and the topics you ask about. Delete them under its clock button.</li>
        <li>Your session, only if you sign in.</li>
        <li>The public pages you have opened, so that you can read them without a connection.</li>
        <li>The language you chose for code samples. An API key typed into "Try it" is kept until you close that tab, and goes only to our API.</li>
      </List></>],
      ["third", "Services we rely on", <><List>
        <li><strong>Groq</strong> and <strong>Cohere</strong> run the AI models that read label photos, search our documents and write NutriMind's answers.</li>
        <li><strong>Food databases.</strong> When a food or a barcode is not in our own tables, its name or number may be looked up in USDA FoodData Central, Open Food Facts or FatSecret.</li>
        <li><strong>Google</strong> and <strong>Facebook</strong> sign you in, if you choose that. Google also delivers our emails.</li>
        <li><strong>PayChangu</strong> handles contributions. Your name and email go to it only if you fill them in, and we don't keep them. We keep the amount, the time and whether it was paid.</li>
        <li><strong>Apps you connect</strong>, such as an AI assistant, get what you ask them to look up here, and can read your food log and favourites. You choose them, and can remove them on your account page.</li>
      </List><P>Each of them handles data under its own policy.</P></>],
      ["use", "How we use data", <><List><li>To run, protect and improve the API and this site.</li><li>To manage accounts and API keys, and to keep limits fair.</li><li>To answer questions and fix problems.</li></List><P>We do not sell personal data or use it for advertising.</P></>],
      ["health", "Do not send patient identifiers", <p class="warn">Chakudya gives references and calculations. It is not a patient record system. Please do not send names, national IDs, phone numbers or anything else that identifies a patient. Send only the measurements a calculation needs. If you build a clinical app on the API, you are responsible for protecting patient data in your own system and for the health-data and data-protection law that applies to you.</p>],
      ["keep", "How long, and your choices", <><P>Account details are kept while your account is active. Request records are kept for 30 days, and daily counts for about a year. You can ask us at any time to see, correct or delete your account data, or to revoke a key.</P><p>{CONTACT}</p></>],
      ["children", "Children", <P>Accounts are for adults and professionals. Growth routes work with measurements of children that the caller sends. See the note above about identifiers.</P>],
      ["changes", "Changes", <P>We may update this policy as the service changes. The date at the top shows the latest version.</P>],
    ],
  },
  {
    id: "terms", title: "Terms of Use", lead: "The rules for using the Chakudya site, API and data.",
    first: "By using the Chakudya website, API or data you agree to these terms. If you do not agree, please do not use the service.",
    parts: [
      ["service", "The service", <P>Chakudya Nutrition Registry provides food composition data, WHO growth assessment, clinical nutrition calculators, FHIR workflows and documentation for Malawi and beyond. Features may change, and we may add, limit or remove routes, with reasonable notice where possible.</P>],
      ["use", "Acceptable use", <List>
        <li>Keep within the published rate limits. Do not try to get around them or overload the service.</li>
        <li>Keep your API keys secret. You are responsible for what is done with them. Never put a key in browser code.</li>
        <li>Do not try to reach data you are not allowed to see, look for weaknesses without permission, or disrupt the service.</li>
        <li>Do not use the service to build tools that mislead people about their health, or that present screening results as a diagnosis.</li>
        <li>Do not extract, republish or pass on licensed data in ways its licence forbids. See <a href="/legal/data-sources/">Data Sources and Attribution</a>.</li>
      </List>],
      ["clinical", "Not medical advice", <P>Results are for screening and decision support only. They are not a diagnosis or a treatment plan and do not replace professional judgment. Read the <a href="/legal/disclaimer/">Clinical Disclaimer</a>.</P>],
      ["accounts", "Accounts and keys", <P>We may suspend or revoke accounts and keys that break these terms, put the service at risk or are not used for a long time. You may stop using the service, or ask us to delete your account, at any time.</P>],
      ["ip", "Content and licences", <P>The documentation, branding and original code belong to Chakudya Nutrition Registry unless a file says otherwise. Data from others keeps the licence of its source. Please credit it as described in <a href="/legal/data-sources/">Data Sources and Attribution</a>.</P>],
      ["availability", "Availability and changes", <P>We work to keep the API reliable but do not promise that it is never interrupted or wrong. We may change or retire routes, and we try to announce breaking changes in the documentation.</P>],
      ["warranty", "No warranty", <P>The service and data are provided <strong>as is</strong> and <strong>as available</strong>, without warranties of any kind. Food composition values are reference values. Real foods vary by variety, season, preparation and brand.</P>],
      ["liability", "Limitation of liability", <P>To the fullest extent permitted by law, Chakudya Nutrition Registry and its contributors are not liable for indirect or consequential loss, or for decisions made using the service. Nothing here limits liability that cannot be limited by law.</P>],
      ["law", "Governing law", <><P>These terms are governed by the laws of Malawi.</P><p>{CONTACT}</p></>],
      ["changes", "Changes to these terms", <P>We may revise these terms. If you go on using the service after an update, you accept the revised terms.</P>],
    ],
  },
  {
    id: "data-sources", title: "Data Sources and Attribution", lead: "Where the data comes from, how it is licensed and how to credit it.",
    first: <>Data is shown with its source wherever possible. Routes return citations, and <code>/fenton-preterm/references</code> returns the full Fenton citation and licence.</>,
    parts: [
      ["food", "Food composition and serving sizes", <P>Food records come from food composition tables for Malawian and commonly eaten foods, with values per 100 g or 100 ml. Household servings say where they come from: the food's own table, a match in our list of local foods, or a general estimate for its category. Always check the <code>source</code> of a serving size.</P>],
      ["who", "WHO growth references", <P>Growth routes use the World Health Organization references: weight-for-age, length or height-for-age, weight-for-length or height, BMI-for-age, head circumference-for-age and arm circumference-for-age. Credit the WHO when you republish results.</P>],
      ["fenton", "Fenton preterm growth charts", <><P>Preterm growth uses the 2013 (Fenton and Kim, <em>BMC Pediatrics</em> 2013;13:59) and 2025 (Fenton, Elmrayed and Alshaikh, <em>Paediatric and Perinatal Epidemiology</em>) references. The values behind them were provided by Dr. Tanis Fenton, University of Calgary, under <a href="https://creativecommons.org/licenses/by-nc-nd/4.0/">CC BY-NC-ND 4.0</a>, for non-commercial use in this app only.</P><p class="warn"><strong>Restricted.</strong> The Fenton L, M and S values are never returned and must not be extracted or shared. The API returns only computed results, fixed descriptions and drawn charts.</p></>],
      ["gi", "Glycaemic index and load", <P>Glycaemic values are included only where a published figure exists, and each carries its citation. The values for Malawian nsima come from Mlotha et al. (2016). Where nothing is published, the API says so and does not estimate.</P>],
      ["clinical", "Clinical reference tables", <P>Exchange lists, formulas, drug-nutrient interactions and other clinical tables carry the citation stored with each record. Treat a record without one as informational.</P>],
      ["standards", "Standards", <P>FHIR resources follow HL7 FHIR R4. Observations use LOINC codes where one fits, and our own code systems where none does. HL7 and FHIR are registered trademarks of Health Level Seven International. LOINC is a registered trademark of Regenstrief Institute.</P>],
      ["credit", "How to credit us", <><P>When you show Chakudya data, please credit <strong>Chakudya Nutrition Registry</strong> and keep the citations that come with it. </P><p>Found an error or a missing source? <Live part="contact" /></p></>],
    ],
  },
  {
    id: "disclaimer", title: "Clinical Disclaimer", lead: "Chakudya supports clinical decisions. It does not make them.", strong: true,
    first: <strong>Chakudya provides screening and decision support only. It does not diagnose, treat or replace a qualified health professional.</strong>,
    parts: [
      ["scope", "What the tools are", <P>Growth assessment, malnutrition screening, energy and protein estimates, dosing references and the other calculators return calculated values and reference information. They are aids for trained users.</P>],
      ["judgment", "Professional judgment comes first", <List><li>Always check results against the full clinical picture, current local guidelines and your own assessment.</li><li>Do not delay or skip care because of a result from this service.</li><li>A normal result does not rule out a problem, and an abnormal one does not confirm it.</li></List>],
      ["nutrimind", "NutriMind's answers", <P>NutriMind writes its answers with AI, using the registry's data and documents. They can be incomplete or wrong. Check anything important against the sources shown and with a qualified health professional, and do not share personal or patient details in the chat.</P>],
      ["accuracy", "Accuracy and inputs", <P>Results depend on the measurements and units you give. Check them carefully, including age, sex, gestational age and how the measurement was taken. Reference data may change as new editions are published, and food composition values are averages.</P>],
      ["emergency", "Emergencies", <P>If somebody is seriously unwell, get urgent care at the nearest health facility. Do not use this service in an emergency.</P>],
      ["developers", "If you build on the API", <P>If you show Chakudya results to patients or clinicians, keep a clear notice with them that they are a screening aid, and do not present them as a diagnosis. You are responsible for checking that your tool suits its use, and for any regulation that applies to you.</P>],
    ],
  },
];

export const LegalPage = ({ of: l }: { of: Legal }) => (
  <article class="read">
    <header><p class="eyebrow">Legal</p><h1>{l.title}</h1><p class="lead">{l.lead}</p><p class="quiet">Last updated {UPDATED}</p></header>
    <nav class="chips" aria-label="Legal pages">{LEGAL.map((x) => <a key={x.id} href={`/legal/${x.id}/`} aria-current={x.id === l.id ? "page" : undefined}>{x.title}</a>)}</nav>
    <p class={l.strong ? "note note--err" : "warn"}>{l.first}</p>
    {l.parts.map(([id, title, says]) => <section key={id} id={id}><h2>{title}</h2>{says}</section>)}
  </article>
);
