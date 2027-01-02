# Roadmap

1. Foundation: monorepo, Docker, CI, tested backups  (done)
2. Reference tests from the live API, clinical answers checked by hand  (done)
3. Move the database off Supabase and verify row counts and records  <- waits for the server.
   Rehearsed in CI. See [database-move.md](database-move.md)
4. Knowledge base: keep Cohere's embeddings, so nothing is embedded again  (decided)
5. Port foods and search, calculators, care plans and FHIR  (done)
6. Move everything around the API
   - 6.1 Website, docs, NutriMind, account and admin pages  (done)
   - 6.2 ML laboratory and its dashboard  (done; its data on Render waits for the server)
   - 6.3 MCP server, with all its 170 tools  (done)
   - 6.4 JavaScript, Python and Dart clients  (done)
   - 6.5 The steps for the server, in [server-day.md](server-day.md)  (done)
7. Switch traffic; retire old services once the new ones match

Rules: no clinical module goes live unverified; old services stay up until
replacements are proven; secrets never enter Git.

Route-by-route status is in [porting-queue.md](porting-queue.md).
