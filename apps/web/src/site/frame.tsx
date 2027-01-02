import type { ComponentChildren } from "preact";
import { Layout } from "../ui/layout";
import { LEGAL } from "./legal";
import { at } from "./old-links";

/** A part that main.ts brings to life. What is inside is shown until then. */
export const Live = ({ part, block = false, children }: { part: string; block?: boolean; children?: ComponentChildren }) =>
  (block ? <div data-part={part}>{children}</div> : <span data-part={part}>{children}</span>);

const Foot = () => (
  <footer class="foot">
    <div>
      <div>
        <img src="/images/chakudya-logo-192.webp" alt="" width="64" height="64" loading="lazy" />
        <p><strong>Chakudya Nutrition Registry</strong><br />Better food data. Healthier Malawi.</p>
        <p class="quiet"><Live part="contact" /></p>
      </div>
      <nav aria-label="Resources">
        <h2>Resources</h2>
        <a href="/nutrimind/">NutriMind</a>
        <a href="/account/">Get an API key</a>
        <a href="/submit/">Submit a food</a>
        <a href={at("/docs/getting-started/")}>Documentation</a>
        <a href={at("/docs/api-reference/")}>API reference</a>
        <a href="/support/">Support Chakudya</a>
        <a href="https://wa.me/265886295324">Thanzi Coach on WhatsApp</a>
      </nav>
      <nav aria-label="Follow">
        <h2>Follow</h2>
        <a href="https://www.linkedin.com/in/edison-taimu-a37415367">LinkedIn</a>
        <a href="https://x.com/edisontaimu">X</a>
        <a href="https://www.facebook.com/share/1GixAae4hT/">Facebook</a>
        <a href="https://github.com/edisontaimu9-ui/cnr">GitHub</a>
        <a href="https://edisontaimu.online">Edison Taimu</a>
      </nav>
      <nav aria-label="Legal">
        <h2>Legal</h2>
        {LEGAL.map((l) => <a key={l.id} href={`/legal/${l.id}/`}>{l.title}</a>)}
      </nav>
    </div>
    <p>For screening and decision support only, not a diagnosis. See the <a href="/legal/disclaimer/">Clinical Disclaimer</a>.</p>
    <p>© {new Date().getFullYear()} Chakudya Nutrition Registry</p>
  </footer>
);

export const Frame = ({ children, wide = false }: { children: ComponentChildren; wide?: boolean }) =>
  <Layout wide={wide} theme={<Live part="theme"><span class="icon-btn" /></Live>} foot={<Foot />}>{children}</Layout>;
