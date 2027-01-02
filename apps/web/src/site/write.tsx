/** Runs after the build. Writes each page as plain HTML into dist, so it can be read at once, by
 * anybody and by search engines, without JavaScript. main.ts then brings the few live parts to life. */
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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
console.log(`${pages.length} pages written`);
