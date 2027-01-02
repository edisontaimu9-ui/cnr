# Porting queue

What is still to move from `chakudya-api` into `cnr`. Audit of 29 December 2026, comparing
routes only (not the output of routes already ported). Work from the top, and tick items off
in the same commit that ports them.

## Already ported
- FHIR POST operations, `GET /fhir/Questionnaire`, `GET /fhir/ConceptMap/{name}`
- `/care-plan/adime`, which runs biochemistry, NFPE, dietary assessment and meal plan
- Foods: search, autocomplete, categories, local-categories
- Paediatric: energy, protein, fluid, preterm, catch-up, plan, reference, growth-velocity,
  enteral-feeds (the last two need private rows, condition `paediatric`). Refeeding calculators. Growth and MUAC assessment

## 1. Access control
- [x] API keys, admin key management, rate limits, FHIR scopes
- [x] Email and password accounts (`/auth`), developer keys (`/developer/keys`), user import
- [x] Google and Facebook sign-in
- [x] Account pages, in `apps/web` (`/account/`), with `/auth` instead of Supabase
- [x] Admin sign-in by email (`ADMIN_EMAILS`), which the gateway did
- [x] Admin pages (`/admin/`). Keys now record which admin made or revoked them
- [x] NutriMind, at `/nutrimind/`, and its feedback table. Its pages ask the API at `/p/...`, which
      replaces the gateway: no key, only what `policy.WEBSITE` lists, limited per visitor and in all.
      Admins read the ratings at `/admin/#ratings`
- [x] The website's home page, food submission, support, legal and "not found" pages
- [x] Contributions through PayChangu, in place of the separate Cloudflare Worker: `/p/support`,
      `POST /hooks/paychangu` and `/admin/#contributions`. The `worker` checks unfinished payments.
      Schema in `infra/sql/contributions.sql`. Set `PAYCHANGU_SECRET_KEY` and
      `PAYCHANGU_WEBHOOK_SECRET`; `SUPPORT_URL` is gone
- [x] The guides and the API reference, with search and "Try it". `apps/web/public/openapi.json` has the
      routes for developers. Those that need more than an ordinary key are in
      `apps/api/src/cnr_api/auth/admin_openapi.json`, shown only at `/admin/#routes`. A new route goes
      in one of them, and `tests/test_reference.py` checks that it is the right one
- [x] The installable app: manifest, offline copy and `llms.txt`
- [x] Foods page for admins (`/admin/#foods`): search, add, change and delete. A new column in
      `infra/sql/foods.sql` needs a box in `apps/web/src/admin/food-fields.ts`, and a test checks it
- [x] History of each food: who changed what, with the old values put back from Admin actions or the
      food itself. Schema in `infra/sql/food_changes.sql`. SQL typed on the server is not recorded
- [x] MCP server for Claude and other assistants, at `/mcp` in the API (`apps/api/src/cnr_api/mcp`), in
      place of the Cloudflare Worker. People sign in and allow each app, which gets its own key
      (`/connect/...`)
- [x] All 170 of its tools. The 50 that calculate by themselves are in `mcp/local`: screening, NACS,
      GLIM, SGA, stature, body weight, WHO and INTERGROWTH z-scores. Printed tables are private rows of
      `clinical_reference_values` with the condition `bedside_tools` (separate seed file). The five DRI
      tools answer from our own DRI table, because the old server's copy had wrong values.
      `nutrition_status_classification` no longer calls every disease malnutrition: `status` keeps being
      at risk apart from a diagnosis, which needs the GLIM criteria (`evaluate_glim`)
- [x] The JavaScript, Python and Dart clients, in `clients`, version 2.0.0. One script makes their
      methods from `openapi.json`, so they have every route for developers and none for admins. All the
      old names stay. The docs offer them from our own site (`/clients/...`)
- [x] ML laboratory into `apps/ml-lab` with its history: Python API and worker, own database, backup
- [x] Its dashboard, all 20 pages, in TypeScript (`apps/web/src/lab`, at `/lab/`)
- [ ] Copy the laboratory's database and files from Render
- [x] FHIR audit log (AuditEvent), with `GET /fhir/AuditEvent`
- [x] CORS headers
- [x] Security alerts (Telegram) and key usage figures (`GET /admin/overview`)

## 2. Gaps in partly ported groups
- [x] Foods: list, read and change (`/foods`, `/foods/{id}`), by-category, baby-foods, label, bulk
- [x] Foods: convert (local foods only)
- [x] Foods: lookup, substitutes, compare, with USDA, Open Food Facts and FatSecret. Schema in
      `infra/sql/external_foods.sql`. FatSecret's answers are kept in Valkey for a day, as its terms
      allow no longer, so leave its rows behind when copying `external_foods_cache`. Recipes, meals
      and convert still use our own foods only
- [x] Paediatric: growth-velocity, enteral-feeds. Load their rows into
      `clinical_reference_values` (seed kept out of this repo)
- [x] FHIR reads: metadata, AuditEvent, CodeSystem, OperationDefinition, StructureDefinition
- [x] Reference routes: care plan, dietary assessment, NFPE, biochemistry, refeeding
- [x] Lists: `/nfpe/{sites,findings,systems,aspen}`, `/biochemistry/{lookup,analytes}`
- [x] Energy: factors, food-energy (factors leaves out the printed DRI EER table, REE protocol and
      walking miles, to be loaded from private data)
- [x] NCP terminology: 2020 edition only. Malnutrition is NC-4.1, by its cause when that is given. Old codes
      are refused with the new one named. The whole list (`/fhir/CodeSystem/ncp-diagnosis`) is for admins
- [x] The other NCP terms (assessment, intervention, monitoring, etiology categories): `/ncp/search` and
      `/ncp/terms/{code}`, and every term for admins at `/ncp/terms`. Schema in `infra/sql/ncp_terms.sql`
- [x] Use those terms in the care plan, `$intervene`, `$monitor` and `Goal/$evaluate`
- [ ] A dietitian checks the tables in [ncp-codes.md](ncp-codes.md)
- [x] Urea and BUN are two analytes. The old API read urea in mg/dL as BUN, more than twice too high
- [ ] Load the 2020 terms (`make ncp-terms`), once the Academy's licence allows it

## 3. Clinical calculators
- [x] Renal nutrition. Load its book tables into `clinical_reference_values` (condition
      `renal_nutrition`, seed kept out of this repo). food-plan reads `exchange_lists` and
      `renal_foods`
- [x] Diabetes. Load its book tables into `clinical_reference_values` (condition
      `diabetes_nutrition`, seed kept out of this repo). Reads `exchange_lists` and
      `glycaemic_index_data`
- [x] Carb counting. All its rows come from `clinical_reference_values` (condition
      `carb_counting`, seed kept out of this repo)
- [x] Enteral nutrition. calculate reads `enteral_formulas` only when a formula is named
- [x] Critical care
- [x] Burns. All its rows come from `clinical_reference_values` (condition `burns`, seed kept
      out of this repo)
- [x] Stress factors. All its rows come from `clinical_reference_values` (condition
      `stress_factors`, seed kept out of this repo)
- [x] Micronutrients
- [x] DRI
- [x] Fenton preterm. LMS rows live in `fenton_preterm_lms` (schema in `infra/sql`, licensed
      seed kept out of this repo)
- [x] Pregnancy. Its book tables and boxes come from `clinical_reference_values` (condition
      `pregnancy`, seed kept out of this repo)
- [x] Weight management. Its book tables come from `clinical_reference_values` (condition
      `weight_management`, seed kept out of this repo)
- [x] Sports. Its book tables and boxes come from `clinical_reference_values` (condition
      `sports_nutrition`, seed kept out of this repo)
- [x] Activity energy. The kcal per hour rows live in `activity_energy_expenditure` (schema in
      `infra/sql`, copyrighted table, seed kept out of this repo)

## 4. Food tools and growth tables
- [x] Recipes, meals, ingredients. Ingredient parsing asks Groq first and falls
      back to the rules
- [x] Measures: units, scoop sizes, unit conversion (printed reference tables left out:
      copied from books, to be loaded from private data)
- [x] Glycaemic index, exchange lists (with the renal list). `/glycaemic-index` has its schema in
      `infra/sql`; `exchange_lists` and `renal_foods` come across with the database move
- [x] Formulas, drug interactions, packaged foods (submit and review). `enteral_formulas` and
      `packaged_foods` come across with the database move
- [x] `/packaged/scan` (photo of a label). Groq retires vision models often; `GROQ_VISION_MODEL`
      overrides the default
- [x] Telegram notices for packaged submit, approve and reject
- [x] Per-indicator growth routes (weight-for-age and the like): lists, classify and bulk load.
      Schema in `infra/sql/who_growth.sql`; the WHO rows come across with the database move

## 5. Research
- [x] Research: `/research/variables` and `/research/convert`
- [x] Research: `/research/harmonise` and `/research/reference`. harmonise reads
      `ncp_diagnosis_terms` only when diagnoses are sent
- [x] Data quality: `/data-quality/audit` and `/data-quality/reference`. Only the child z-score
      function (from longitudinal) and two tests (from epidemiology statistics) were needed
- [x] Malnutrition: `/malnutrition/analyse` and `/malnutrition/reference`. Reuses data quality;
      the interval and grouping helpers from epidemiology are in `research/intervals.py`.
      Tested on made-up WHO rows; check with real rows after the database move
- [x] Epidemiology: `/epidemiology/analyse`, `/counts` and `/reference`. One change: Fisher's
      test is omitted for very large tables from `/counts`, which would tie up a worker
- [x] Longitudinal: `/longitudinal/analyse`, `/cohort` and `/reference`. Reads the WHO tables only. Numbers
      above 1e15 are refused (the old API answered with nulls). Tested on made-up rows; check with
      real WHO rows after the database move
- [x] Export: `/export/dataset`, `/verify` and `/reference`. Files and SHA-256 hashes match the old
      API on made-up records. Reuses harmonise

## 6. AI
- [x] RAG: `/rag/ingest`, `/rag/retrieve` and `DELETE /rag/source`. Schema in `infra/sql/rag_memory.sql`
- [x] RAG: `/rag/ask`. Searches the knowledge base, foods, packaged foods, exchange, renal, formula and
      interaction tables, then the external food sources
- [x] RAG: `/rag/upload`, `/enqueue`, `/jobs` and `/webhook`. Files are in the `ragfiles` volume, jobs in
      `rag_ingest_jobs` (`infra/sql/rag_jobs.sql`), and the `worker` container does the work. DOCX and
      HTML are converted locally instead of by Workers AI
- [x] Memory: `/memory/write`, `/recall` and `/consolidate`
- [x] ML: `/ml/status`, `/ml/models`, `/ml/assess/{slug}` and `POST /hooks/ml-lab`. Set `ML_LAB_*` in
      `.env`

## 7. Platform, integrations and scheduled jobs
- [x] `/favorites`, `/history`, `/log` and `/log/summary`. Schema in `infra/sql/user_data.sql`. Days are
      Malawi days; the old API used UTC, so its entries logged just after midnight sit a day early
- [x] `/batch`. Each request in it passes the gate and the limits by itself
- [x] Admin pages: `/admin/overview`, `/activity`, `/monitoring` and `/usage`. Schema in
      `infra/sql/monitoring.sql`
- [x] Telegram notices for API keys and sign-ups. `/hooks/signup` is not needed: accounts live here now
- [x] Telegram alerts for 5xx answers and failed Cohere or Groq calls, with daily counts of the latter
- [x] Welcome and new-key emails
- [x] `/surveillance` records, analyses and exports, and the Monday report. Schema in
      `infra/sql/surveillance.sql`; existing records must be copied. Training rows come sorted by what they
      hold, and a negative age is refused
- [x] DHIS2 push (`/surveillance/dhis2` and monthly in the `worker`, off unless `DHIS2_PUSH=true`) and
      OpenMRS push (`/openmrs/push`, `/openmrs/status`). Both need https. `DHIS2_STRATEGY` is gone:
      its DELETE would have removed values, so a push always creates or updates
- [x] Hourly session consolidation, in the `worker` container
- [x] Health checks: `GET /health`, a check every five minutes in the `worker`, `/admin/health-history` and
      Telegram or webhook alerts. If the whole server is down nothing here can say so: point an outside
      uptime monitor at `/health`
- [x] Daily and weekly summary emails and `/admin/summary` (root key only). Set `SUMMARY_EMAIL_TO`

## How we work
- The assistant clones or pulls, ports, runs `make test` and gives a ZIP. It never pushes.
- ZIP paths are relative to the repo root; the ZIP is named after the change.
- Give all Termux commands in one code block, joined with `&&`.
- No co-author or session trailers in commit messages.
- Be concise, no em dashes, no pop-up questions.
- Test ports against the JavaScript's own answers as fixtures (made-up terms and rows).
- Before porting a route, find the handler that is live in `src/index.js`.
- `chakudya-api` is public: clone it directly.
- This repo is public: no copyrighted reference seeds and no secrets.
