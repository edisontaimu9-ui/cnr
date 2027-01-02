import preact from "@preact/preset-vite";
import { defineConfig } from "vite";

// One entry per page, so each page loads only its own code.
export default defineConfig({
  plugins: [preact()],
  appType: "mpa",
  build: { target: "es2022", rollupOptions: { input: { account: "account/index.html", admin: "admin/index.html", lab: "lab/index.html", nutrimind: "nutrimind/index.html", site: "site/index.html" } } },
});
