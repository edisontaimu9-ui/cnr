# Deployment

The laboratory runs in cnr's Docker stack. `compose.yaml` starts two containers from `api/`:

- `lab`: the API. Caddy serves it at `/lab/api` on the web address, beside the dashboard at `/lab/`.
- `lab-worker`: training, explorations, hotspot analyses, NLP training, RAG evaluations and the syncs with the registry.
  Heavy jobs run one at a time. If it restarts, the job it was doing is marked failed and queued ones still run.

## Settings
In `.env`: `LAB_DB_PASSWORD`, `LAB_ADMIN_KEY` (32+ characters, opens the dashboard the first time), `LAB_PSEUDONYM_KEY`
(32+ characters, never change it) and `ML_LAB_WEBHOOK_SECRET` (shared with the registry). Optional features are in
`lab.env`; `lab.env.example` lists them, and `api/app/config.py` has every setting.

## Link it to the registry
1. In the dashboard, under Access, make a key with the role `service`.
2. Put it in `.env` as `ML_LAB_KEY`, then `make up`. The registry finds the laboratory at `http://lab:8000` by itself.

## Data
The laboratory has its own database, `lab`, whose user cannot open the registry's. Datasets and trained models are files in
the `labdata` volume. `make backup` copies both, and `make restore-test` proves that they can be restored. A server whose
database is older than the laboratory's move needs `make lab-database` once.

The datasets and models of the laboratory on Render are not copied yet. It keeps running from its old repository until then. Part 7 of cnr's `docs/server-day.md` copies them.
