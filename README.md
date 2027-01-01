# Chakudya Nutrition Registry (monorepo)

Self-hosted: FastAPI, PostgreSQL + pgvector, Valkey, Caddy, Docker Compose.

## Run
    cp .env.example .env   # then edit it
    make up
    curl http://localhost:8080/ready

See `docs/roadmap.md` for the phases.

## Web pages
`apps/web` is TypeScript and Preact, built into the Caddy image and served on port 8081.

    cd apps/web && npm ci
    npm run dev            # needs the API at the address in public/config.json
    npm run build && npm test
