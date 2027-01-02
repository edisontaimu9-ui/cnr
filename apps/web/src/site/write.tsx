/** Runs after the build. Writes each page as plain HTML into dist, so it can be read at once, by
 * anybody and by search engines, without JavaScript. main.ts then brings the few live parts to life. */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { render } from "preact-render-to-string";
import { Frame } from "./frame";
import { docsOf } from "../docs/pages";
import { PAGES, type SitePage } from "./pages";

const SITE = "https://chakudya.xyz", NAME = "Chakudya Nutrition Registry", OUT = "dist";
const shell = readFileSync(`${OUT}/site/index.html`, "utf-8");

function head({ path, title, description, hidden }: SitePage) {
  const full = title ? `${title} | ${NAME}` : `${NAME} | Open nutrition data for Malawi`;
  const image = `${SITE}/images/og-chakudya.jpg`;
  return render(
    <>
      <title>{full}</title>
      <meta name="description" content={description} />
      {hidden ? <meta name="robots" content="noindex" /> : <link rel="canonical" href={SITE + path} />}
      <meta property="og:type" content="website" />
      <meta property="og:site_name" content={NAME} />
      <meta property="og:url" content={SITE + path} />
      <meta property="og:title" content={full} />
      <meta property="og:description" content={description} />
      <meta property="og:image" content={image} />
      <meta name="twitter:card" content="summary_large_image" />
    </>);
}

const docs = docsOf(JSON.parse(readFileSync(`${OUT}/openapi.json`, "utf-8")));
const pages = [...PAGES, ...docs.pages];
for (const page of pages) {
  const html = shell.replace("<!--head-->", () => head(page)).replace("<!--page-->", () => render(<Frame wide={page.wide}>{page.view}</Frame>));
  const file = page.path.endsWith("/") ? `${page.path}index.html` : page.path;
  mkdirSync(OUT + file.slice(0, file.lastIndexOf("/")), { recursive: true });
  writeFileSync(OUT + file, html);
}
rmSync(`${OUT}/site`, { recursive: true });
const shown = [...pages.filter((p) => !p.hidden).map((p) => p.path), "/nutrimind/", "/account/"];
writeFileSync(`${OUT}/search.json`, JSON.stringify(docs.search));
writeFileSync(`${OUT}/sitemap.xml`, `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${shown.map((p) => `  <url><loc>${SITE}${p}</loc></url>`).join("\n")}\n</urlset>\n`);

// ── for AI tools: what is here, in plain words ──────────────

const line = ({ path, title, says }: { path: string; title: string; says: string }) => `- [${title}](${SITE}${path}): ${says}`;
writeFileSync(`${OUT}/llms.txt`, `# ${NAME}

> Open nutrition data and intelligence for Malawi: food composition, growth assessment, clinical nutrition tools and an API for health professionals, researchers, students and developers.

Chakudya means "food" in Chichewa. Everything is served by one JSON API, described by an OpenAPI file. Results are for screening and decision support, and are not a diagnosis.

## Guides

${docs.guides.map(line).join("\n")}

## API reference

- [OpenAPI file](${SITE}/openapi.json): Every route, with its inputs, limits and examples
${docs.lists.map(line).join("\n")}

## More

- [NutriMind](${SITE}/nutrimind/): Assistant that answers with its sources
- [Data sources](${SITE}/legal/data-sources/): Where the data comes from and how to credit it
- [Clinical disclaimer](${SITE}/legal/disclaimer/): What the tools are for
`);

// ── for the service worker: what to save at once ────────────

const first = ["/", "/offline.html", "/nutrimind/", ...docs.guides.map((g) => g.path)];
const text = (path: string) => readFileSync(`${OUT}${path.endsWith("/") ? `${path}index.html` : path}`, "utf-8");
const named = /(?:assets|\.)\/[\w-]+-[\w-]{8}\.(?:js|css|woff2)/g; // files of the build, in pages, scripts and styles
const HEAVY = 100_000; // the barcode reader is saved only once it has been used
const parts = new Set<string>();
function add(path: string) {
  for (const found of text(path).match(named) ?? []) {
    const part = `/assets/${found.split("/")[1]}`;
    if (parts.has(part) || statSync(OUT + part).size > HEAVY) continue;
    parts.add(part);
    if (!part.endsWith(".woff2")) add(part); // what this one loads in turn
  }
}
add("/");
add("/nutrimind/");
const saved = [...first, ...parts, "/theme.js", "/favicon.svg", "/search.json", "/images/icon-192.png", "/images/nutrimind-logo-420.webp"];
for (const path of saved) text(path); // one missing file would stop all of it from being saved
const build = createHash("sha256").update([...pages.map((p) => text(p.path)), text("/nutrimind/"), ...parts].join()).digest("hex").slice(0, 12);
const sw = text("/sw.js");
if (!sw.includes("__BUILD__") || !sw.includes("__SHELL__")) throw new Error("sw.js has no place for its list");
writeFileSync(`${OUT}/sw.js`, sw.replace("__BUILD__", build).replace("__SHELL__", saved.join(" ")));

console.log(`${pages.length} pages written`);
