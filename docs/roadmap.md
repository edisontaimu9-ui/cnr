# Roadmap

1. Foundation: monorepo, Docker, CI, tested backups  (done)
2. Reference tests from the current API, clinical answers checked by hand  (done)
   - 2.1 Record calculator answers
   - 2.2 Check them by hand
   - 2.3 Add foods, care plan and FHIR cases
   - 2.4 Check the additions and lock them in CI
3. Move the database off Supabase and verify row counts and records  <- current, see
   [database-move.md](database-move.md)
4. Re-embed the knowledge base and compare search quality
5. Port foods and search, then calculators, then care plans and FHIR
6. Move the ML Lab, MCP server, SDKs, web apps and docs
7. Switch traffic route by route; retire old services once they match

Rules: no clinical module goes live unverified; old services stay up until
replacements are proven; secrets never enter Git.

Route-by-route status is in [porting-queue.md](porting-queue.md).
