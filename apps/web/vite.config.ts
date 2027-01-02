import preact from "@preact/preset-vite";
import { defineConfig } from "vite";

// One entry per page, so each page loads only its own code. The service worker keeps its plain name.
export default defineConfig(({ isSsrBuild }) => ({
  plugins: [preact()],
  appType: "mpa",
  build: { target: "es2022", rollupOptions: { input: { account: "account/index.html", admin: "admin/index.html", lab: "lab/index.html", nutrimind: "nutrimind/index.html", site: "site/index.html", sw: "src/app/sw.ts" }, output: { entryFileNames: (entry) => (isSsrBuild ? "[name].js" : entry.name === "sw" ? "sw.js" : "assets/[name]-[hash].js") } } },
}));
