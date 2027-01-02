# Chakudya Nutrition Registry (monorepo)

Self-hosted: FastAPI, PostgreSQL + pgvector, Valkey, Caddy, Docker Compose.

## Run
    cp .env.example .env   # then edit it
    make up
    curl http://localhost:8080/ready

See `docs/roadmap.md` for the phases.

## Web pages
`apps/web` is TypeScript and Preact, built into the Caddy image and served on port 8081: the website,
`/nutrimind/`, `/account/`, `/admin/` and `/lab/`. The website's own pages (`src/site`) are written as
plain HTML by `npm run build`, so see them with `npm run build && npm run preview`.

    cd apps/web && npm ci
    npm run dev            # needs the API at the address in public/config.json
    npm run build && npm test

## ML laboratory
`apps/ml-lab` is Python: an API and a worker, with their own database. See its README.
