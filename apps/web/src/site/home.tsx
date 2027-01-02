import type { ComponentChildren } from "preact";
import { Live } from "./frame";
import { Icon, type IconName } from "./icons";
import { at } from "./old-links";

const GUIDE = at("/docs/getting-started/"), ROUTES = at("/docs/api-reference/");

const PILLARS: [IconName, string, string, string][] = [
  ["leaf", "Food composition and dietary data", "Explore the nutritional composition of Malawian foods, packaged products, glycaemic index data, food exchange lists and other dietary references, with international sources for broader coverage.", "/api/get-foods/"],
  ["child", "Growth and anthropometric intelligence", "Interpret height, weight, BMI, MUAC and other measurements with the relevant growth references and age-specific indicators, across the stages of life.", "/api/get-growth-assess/"],
  ["calc", "Nutritional computation", "Estimate energy and protein requirements, analyse meals and recipes, and compare intake with dietary reference values, to support evidence-informed nutrition assessment.", "/api/post-meals-analyze/"],
  ["steth", "Clinical and disease-specific nutrition", "Find structured nutrition information for conditions that need tailored dietary management, including renal disease and diabetes.", "/api/get-exchange/"],
  ["spark", "Nutrition intelligence and AI infrastructure", "Build applications that connect nutrition data, computational tools and structured knowledge: AI-assisted nutrition experiences, research tools and digital health solutions.", "/api/post-rag-ask/"],
  ["network", "Open API and shared infrastructure", "Bring nutrition data and tools into websites, applications, research and digital health systems through one API, with no need to rebuild common datasets and calculations.", "/docs/getting-started/"]];
const FLOW = ["Food data", "Assessment", "Computation", "Clinical knowledge", "AI infrastructure", "Open API"];
const PEOPLE: [IconName, string, string, string, string][] = [
  ["heart", "Everyone", "Look up what is in everyday Malawian meals, from nsima to relish, in familiar portions.", "#try", "Try a lookup"],
  ["book", "Students", "Learn with real composition data, glycaemic index, exchange lists and growth references.", "/docs/api-reference/", "Browse the data"],
  ["steth", "Health professionals", "Support nutrition care with growth assessment and with renal, tube-feeding and drug-interaction information.", "/api/get-growth-assess/", "See growth assessment"],
  ["flask", "Researchers", "Find consistent, citable food and growth reference data with documented sources.", "/legal/data-sources/", "See the sources"],
  ["store", "Food businesses", "Standard nutrition labels, barcode lookup and nutrition totals for recipes, products and menus.", "/api/get-foods-id-label/", "See label data"],
  ["code", "Developers", "Build on the same data with an open API, interactive documentation and free keys.", "#developers", "For developers"]];
const USES: [string, string, string][] = [["food-staples", "Nsima served with a tomato stew and greens", "Nutrition and dietetics apps"], ["food-legumes-protein", "Bowls of beans, lentils and whole grains", "Meal planning systems"], ["food-fruit-veg", "Fresh fruit and vegetables", "Health and fitness apps"], ["food-barcode", "A phone scanning the barcode on a pack of tomatoes in a shop", "Food and barcode scanners"]];
const CURL = `curl "https://api.chakudya.xyz/foods/lookup?q=nsima" \\
  -H "Authorization: Bearer YOUR_API_KEY"`;

const Part = ({ id, over, title, children, lead }: { id?: string; over: string; title: string; lead?: ComponentChildren; children?: ComponentChildren }) => (
  <section id={id}><header><p class="eyebrow">{over}</p><h2>{title}</h2>{lead}</header>{children}</section>
);

export const Home = () => (
  <div class="home">
    <section class="hero">
      <div>
        <p class="hero__pill"><Live part="health"><i class="dot" /></Live>Malawi's open nutrition intelligence platform</p>
        <h1>The intelligence behind better nutrition and <em>healthier lives.</em></h1>
        <p class="lead">Chakudya brings together food composition data, nutrition computation, growth and anthropometric assessment, disease-specific nutrition information and clinical decision support in one connected platform. Built for Malawi, designed for wider impact, and open to developers, students, researchers, health professionals and innovators.</p>
        <div class="actions"><a class="btn btn--primary" href="#try">Look up a food</a><a class="btn" href="/nutrimind/">Ask NutriMind</a><a class="link" href="/account/">Get an API key</a></div>
      </div>
      <img src="/images/hero-malawian-meal.webp" srcset="/images/hero-malawian-meal-600.webp 600w, /images/hero-malawian-meal-800.webp 800w, /images/hero-malawian-meal.webp 1000w" sizes="(max-width: 900px) 92vw, 520px" width="1000" height="750" fetchpriority="high" alt="A Malawian meal of nsima with fried fish, beans, greens and relish on a tray" />
    </section>

    <Part over="At a glance" title="Chakudya in numbers" lead={<p class="lead">How much data Chakudya holds, counted for you now.</p>}><Live part="numbers" block><p class="quiet">Counting…</p></Live></Part>

    <Part id="try" over="Try it" title="Look up a food, right now" lead={<p class="lead">Type a food to see its nutrients, straight from the registry.</p>}><Live part="lookup" block><p class="quiet">The lookup needs JavaScript.</p></Live></Part>

    <Part over="What is Chakudya?" title="A connected foundation for nutrition science and health intelligence" lead={<><p class="lead">Chakudya means “food” in Chichewa. The registry connects food composition data, nutritional computation, anthropometric assessment, clinical knowledge and computational tools through one shared infrastructure.</p><p class="lead">From the value of local foods to assessing growth, estimating requirements and disease-specific nutrition, it brings essential data and practical tools together for research, clinical practice, education and health innovation.</p></>}>
      <ul class="flow" aria-label="How it connects">{FLOW.map((f) => <li key={f}>{f}</li>)}</ul>
      <div class="cards">{PILLARS.map(([icon, title, says, to]) => <a key={title} class="card" href={at(to)}><Icon name={icon} /><h3>{title}</h3><p class="quiet">{says}</p></a>)}</div>
    </Part>

    <div class="cards cards--2">
      <section class="card feature"><img src="/images/nutrimind-logo-420.webp" width="96" height="96" alt="" loading="lazy" /><p class="eyebrow">Nutrition assistant</p><h2>Ask Chakudya NutriMind</h2><p class="lead">Ask about Malawian foods, nutrients and nutrition guidance, and get answers with their sources.</p><div class="actions"><a class="btn btn--primary" href="/nutrimind/">Start chatting</a></div></section>
      <section class="card feature"><p class="eyebrow">On WhatsApp</p><h2>Meet Thanzi Coach</h2><p class="lead">Nutrition and wellness coaching for Malawians, powered by the registry.</p><p class="quiet">Thanzi Coach gives general guidance. It does not replace advice from a qualified health professional.</p><div class="actions"><a class="btn btn--primary" href={`https://wa.me/265886295324?text=${encodeURIComponent("Hi Thanzi Coach")}`}>Chat on WhatsApp</a></div></section>
    </div>

    <Part over="Who it is for" title="Made for everyone who cares about nutrition">
      <div class="cards">{PEOPLE.map(([icon, who, says, to, name]) => <article key={who} class="card"><Icon name={icon} /><h3>{who}</h3><p class="quiet">{says}</p><a class="link" href={at(to)}>{name}</a></article>)}</div>
    </Part>

    <Part over="Community" title="Help the registry grow" lead={<p class="lead">Know a packaged food that is missing? Photograph its label or type in its details, and help others to find accurate nutrition information.</p>}>
      <ol class="cards steps">
        <li class="card"><h3>Submit</h3><p class="quiet">Take up to five photos of the pack, or type in the barcode and the numbers on its label.</p></li>
        <li class="card"><h3>Review</h3><p class="quiet">A person checks every entry, and whether its calories fit its protein, carbohydrate and fat.</p></li>
        <li class="card"><h3>Share</h3><p class="quiet">Approved foods join the registry, and everybody can find them through the API.</p></li>
      </ol>
      <div class="actions"><a class="btn btn--primary" href="/submit/">Submit a food</a></div>
    </Part>

    <Part over="Real-world uses" title="What Chakudya can power">
      <div class="gallery">{USES.map(([file, alt, name]) => <figure key={file}><img src={`/images/${file}.webp`} alt={alt} width="480" height="600" loading="lazy" /><figcaption>{name}</figcaption></figure>)}</div>
      <p class="pills">{["Clinical decision support", "Nutrition research", "AI nutrition assistants", "Education"].map((u) => <span key={u} class="pill">{u}</span>)}</p>
    </Part>

    <Part id="about" over="About Chakudya" title="Open nutrition infrastructure for Malawi" lead={<><p class="lead">Chakudya Nutrition Registry is an open nutrition data and intelligence infrastructure built for Malawi. It brings food composition data, nutrition reference systems, computational methods and disease-specific knowledge into one shared, interoperable platform.</p><p class="lead">Its goal is to make nutrition knowledge easier to reach, computation easier to reuse, and health technology better grounded in reliable, locally relevant data.</p></>} />

    <Part id="developers" over="For developers" title="Your first call takes one line" lead={<p class="lead">One API serves everything on this site. Make a free key, send it as a bearer token, and call it from a script, a terminal or a server.</p>}>
      <pre class="code" tabIndex={0}>{CURL}</pre>
      <p class="pills">{["OpenAPI", "Free keys", "Batched requests", "FHIR R4 care workflows", "Answers from documents, with sources"].map((u) => <span key={u} class="pill">{u}</span>)}</p>
      <div class="actions"><a class="btn btn--primary" href="/account/">Get an API key</a><a class="btn" href={GUIDE}>Read the docs</a><a class="btn" href={ROUTES}>API reference</a></div>
    </Part>
  </div>
);
