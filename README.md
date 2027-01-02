<p align="center"><img src="docs/images/banner.svg" alt="Chakudya: the intelligence behind better nutrition and healthier lives" width="100%"></p>

<p align="center">
  <a href="https://github.com/edisontaimu9-ui/cnr/actions/workflows/ci.yml"><img src="https://github.com/edisontaimu9-ui/cnr/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/API-Python%20%2B%20FastAPI-1a6f45" alt="API: Python and FastAPI">
  <img src="https://img.shields.io/badge/web-TypeScript%20%2B%20Preact-b25d04" alt="Web: TypeScript and Preact">
  <img src="https://img.shields.io/badge/data-PostgreSQL%20%2B%20pgvector-a8321f" alt="Data: PostgreSQL and pgvector">
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#where-things-are">Structure</a> ·
  <a href="#run-it">Run it</a> ·
  <a href="#work-on-it">Work on it</a> ·
  <a href="#safety-and-privacy">Safety</a>
</p>

# Chakudya Nutrition Registry

*Chakudya* means "food" in Chichewa. This repository holds the whole registry: the API, the website, the
NutriMind assistant, the admin dashboard and the machine-learning laboratory. It runs on one server
with Docker Compose.

> [!IMPORTANT]
> Results are for screening and decision support. They are not a diagnosis, and do not replace a
> qualified health professional.

<p align="center"><img src="docs/images/home.webp" alt="The home page" width="100%"></p>

<table>
  <tr>
    <td width="33%"><img src="docs/images/nutrimind.webp" alt="NutriMind answering a question, with its sources"></td>
    <td width="33%"><img src="docs/images/admin.webp" alt="The admin dashboard, showing who changed a food and the old values"></td>
    <td width="33%"><img src="docs/images/lab.webp" alt="The laboratory, showing how well a trained model did"></td>
  </tr>
  <tr>
    <td align="center"><b>NutriMind</b><br>answers with sources</td>
    <td align="center"><b>Admin</b><br>every food change, reversible</td>
    <td align="center"><b>Laboratory</b><br>models and their limits</td>
  </tr>
</table>
<p align="center"><sub>The values, names and results in these pictures are made up.</sub></p>

## What it does

| Area | What is in it |
| --- | --- |
| **Foods** | Malawian food composition, packaged foods, barcodes, labels, household measures, comparison and substitutes |
| **Growth** | WHO growth standards from birth to 19 years, growth velocity, MUAC, Fenton preterm charts |
| **Clinical tools** | Energy and protein needs, diabetes, kidney disease, pregnancy, children, critical care, burns, refeeding, enteral feeding, and a one-call ADIME care plan |
| **Health systems** | FHIR R4 operations and audit log, OpenMRS, DHIS2 and OpenHIM |
| **Research** | Harmonising study data, longitudinal and survey analysis, data quality checks, dataset export |
| **Surveillance** | District trends and hotspots from counts, and a weekly report |
| **AI** | Questions answered from numbered sources, document search, label scanning, session memory |
| **Assistants** | Claude and others connect at `/mcp`, each person with their own account |
| **Machine learning** | De-identified datasets, training, fair comparison, clinical review, deployment and rollback |

Developers have over 230 documented routes, each with examples and a "Try it" form.

<p align="center"><img src="docs/images/reference.webp" alt="A page of the API reference" width="100%"></p>

## Architecture

<p align="center"><img src="docs/images/architecture.svg" alt="People and apps reach Caddy, which serves the web pages and passes requests to the API and the ML laboratory. Each has a worker. The registry uses PostgreSQL and Valkey, and the laboratory has its own PostgreSQL database." width="820"></p>

- **One way in.** Only Caddy is open to the internet. It serves the built pages and passes the rest on.
- **Slow work is done elsewhere.** The API and the laboratory answer requests, and their workers do
  everything that takes time.
- **The laboratory is kept apart.** It has its own database and login, and cannot open the registry's.
- **Valkey can be lost.** It holds only counts and cached answers. All that matters is in PostgreSQL.

### How a request is checked

Every request passes one gate before any route sees it (`apps/api/src/cnr_api/auth`).

```mermaid
flowchart TB
  R([Request]) --> W{"From the website,<br/>under /p/ ?"}
  W -- yes --> L{"On the short list<br/>of what it may ask?"}
  L -- no --> X403["403"]
  L -- yes --> V["Limited per visitor<br/>and for all visitors together"]
  W -- no --> K{"Does this route<br/>need a key?"}
  K -- "no, it is open" --> C
  K -- yes --> A{"Valid key, with<br/>the right role?"}
  A -- no --> X401["401"]
  A -- yes --> C["Limited per key,<br/>or per address"]
  V --> Route["The route runs"]
  C --> Route
  Route --> Log["Response with a request ID.<br/>FHIR requests are audited"]
  V -. too many .-> X429["429"]
  C -. too many .-> X429
  classDef stop fill:#a8321f,color:#fff,stroke:#a8321f
  classDef go fill:#1a6f45,color:#fff,stroke:#1a6f45
  class X401,X403,X429 stop
  class Route,Log go
```

### How NutriMind answers

The model is told to use only what was found, and to number it. Earlier messages settle what a question
refers to, and are not a source.

```mermaid
flowchart TB
  Q([Question]) --> S["Made to stand alone,<br/>if it follows another"]
  S --> I{"What is it about?"}
  I -- "a food or barcode" --> F["Foods, packaged foods,<br/>then outside sources"]
  I -- "an exchange, formula<br/>or medicine" --> T["Exchange lists, renal foods,<br/>formulas, drug interactions"]
  I -- "a nutrition question" --> D["Foods table"]
  Q2["Knowledge base and<br/>this session's memory<br/>(pgvector)"] --> RR
  S --> Q2
  F --> RR["Reranked, and the best kept"]
  T --> RR
  D --> RR
  RR --> G["Written from the<br/>numbered snippets only"]
  G --> O([Answer with its sources])
  classDef go fill:#1a6f45,color:#fff,stroke:#1a6f45
  class O go
```

### How a model reaches the registry

Training never makes a model available. A clinical reviewer and an administrator stand in between.

```mermaid
flowchart TB
  U([Upload]) --> P["Identifiers dropped<br/>or pseudonymised"]
  P --> T["Trained by the worker,<br/>beside a simple baseline"]
  T --> E{"Good enough<br/>to propose?"}
  E -- no --> P
  E -- yes --> R{"Clinical review"}
  R -- rejected --> T
  R -- approved --> Dep["Deployed by an admin"]
  Dep --> CNR(["The registry may ask it"])
  Dep -. "rolled back or withdrawn" .-> Off["No longer used"]
  classDef go fill:#1a6f45,color:#fff,stroke:#1a6f45
  classDef ask fill:#b25d04,color:#fff,stroke:#b25d04
  class CNR go
  class E,R ask
```

### What the registry's worker does

| When | Work |
| --- | --- |
| As they arrive | Turns uploaded documents into searchable passages |
| Every 5 minutes | Checks that each service works, and asks PayChangu about unfinished payments |
| Every hour | Condenses assistants' session memory, and removes old request counts |
| Daily and weekly | Sends the summary emails and the surveillance report |
| Monthly | Sends totals to DHIS2, if switched on |

## Where things are

```text
cnr/
│
├── apps/
│   ├── api/                     # the API and its worker: Python, FastAPI
│   │   ├── src/cnr_api/
│   │   │   ├── accounts/        # sign-in, developer keys, emails
│   │   │   ├── ai/              # documents, search and answers with sources
│   │   │   ├── auth/            # the gate: keys, roles and limits
│   │   │   ├── careplan/        # ADIME care plans and NCP terms
│   │   │   ├── clinical/        # calculators and growth
│   │   │   ├── core/            # settings, health checks, summaries
│   │   │   ├── fhir/            # FHIR R4 and its audit log
│   │   │   ├── foods/           # search, labels, packaged foods, history
│   │   │   ├── mcp/             # the tools for Claude and other assistants
│   │   │   ├── ml/              # asks the laboratory
│   │   │   ├── ncp/             # finding NCP terms
│   │   │   ├── research/        # study data, statistics, export
│   │   │   ├── surveillance/    # district trends, DHIS2
│   │   │   ├── main.py          # where the API starts
│   │   │   └── worker.py        # where the worker starts
│   │   └── tests/
│   │
│   ├── web/                     # all the pages: TypeScript, Preact
│   │   ├── public/              # icons, the API's description, clients
│   │   ├── src/
│   │   │   ├── account/
│   │   │   ├── admin/
│   │   │   ├── app/             # installing, and the offline copy
│   │   │   ├── docs/            # guides and the API reference
│   │   │   ├── lab/             # the laboratory's dashboard
│   │   │   ├── lib/
│   │   │   ├── nutrimind/
│   │   │   ├── site/            # home, support and legal pages
│   │   │   ├── styles/
│   │   │   └── ui/              # parts that the pages share
│   │   └── tests/
│   │
│   └── ml-lab/                  # the laboratory: Python, FastAPI
│       ├── api/                 # its API and worker
│       ├── docs/
│       └── training/            # fine-tuning on a rented GPU
│
├── clients/                     # the API for other programs
│   ├── dart/
│   ├── javascript/
│   └── python/
│
├── docs/
│   ├── images/
│   ├── database-move.md
│   ├── golden-review.md         # clinical answers to check by hand
│   ├── ncp-codes.md             # which NCP code the care plan gives to what
│   ├── porting-queue.md
│   ├── roadmap.md
│   └── server-day.md            # from an empty server to live
│
├── infra/
│   ├── backup/                  # encrypted backups, and a restore test
│   ├── caddy/                   # web server and HTTPS
│   ├── db/                      # the laboratory's database
│   └── sql/                     # the registry's tables
│
├── tests/
│   └── golden/                  # clinical answers checked by hand
│
├── tools/                       # moving data, loading terms, checks
│
├── .github/workflows/           # tests on every push
├── .env.example                 # every setting, explained
├── lab.env.example
├── compose.yaml                 # the whole system
├── Makefile                     # the commands below
├── pyproject.toml
└── README.md
```

Tables from books and the NCP terms are not here. They belong to their publishers, and are kept only in the database.

## Run it

You need Docker with Compose, and `make`.

```sh
cp .env.example .env      # the file explains each value
python3 tools/fill_secrets.py   # random passwords and keys
make up                   # builds and starts everything
make tables               # creates the registry's tables
curl http://localhost:8080/ready
```

| Address | What is there |
| --- | --- |
| <http://localhost:8081> | The website, with `/nutrimind/`, `/account/`, `/admin/` and `/lab/` |
| <http://localhost:8080> | The API |

A new database has tables but no food or growth data. [docs/database-move.md](docs/database-move.md)
says how to copy it in.

| Command | What it does |
| --- | --- |
| `make up`, `make down` | Start or stop everything |
| `make tables` | Create tables that are missing. Needed after an update that adds a file to `infra/sql` |
| `make test` | Check and test the API |
| `make backup` | Write encrypted copies of both databases and their files to `backups/` |
| `make restore-test` | Prove that a backup can be restored |
| `make copy-database` | Copy the registry's data from Supabase |

On a server, follow [docs/server-day.md](docs/server-day.md): every step from an empty machine to the
domain switch.

## Work on it

```sh
uv sync --all-packages && make test                    # the API
cd apps/web && npm ci && npm run build && npm test     # the web pages
```

- `npm run dev` shows the pages as you edit. The website's own pages are written as plain HTML at build
  time, so see those with `npm run build && npm run preview`.
- Tests that need a database run only if `TEST_DATABASE_URL` points to a throwaway one.
- The laboratory has its own tests. See [apps/ml-lab](apps/ml-lab/README.md).

Every push to `main` runs four jobs:

| Job | What it proves |
| --- | --- |
| `test` | The API's answers, on a real PostgreSQL |
| `lab` | The laboratory's API and worker |
| `web` | Every page, at phone and desktop size |
| `stack` | The whole system starts, a model trains, and a backup restores |

Some rules are checked by tests, so a mistake stops the build:

- A new route must be described in the public reference or in the admin one, and in the right one.
- Each example in the public reference must be one the API accepts.
- Every column of the foods table must have a box on the admin page.

## What is left

- [ ] Put it on its server and copy the live data in
- [ ] Compare its answers with the live API, then move the traffic

## Safety and privacy

- **Clinical answers:** 30 were recorded and checked by hand
  ([docs/golden-review.md](docs/golden-review.md)). Tests compare new code with them.
- **Patient data** never belongs in this repository. Tests use made-up people only.
- **Copyrighted reference tables** are kept in the database and never in the code.
- **Secrets** live in `.env`, which Git ignores.
- **Backups** are encrypted before they are written.
- **People's details:** names and emails given with a contribution go only to PayChangu.

## More

| Document | About |
| --- | --- |
| [Roadmap](docs/roadmap.md) | The phases, and which are done |
| [Porting queue](docs/porting-queue.md) | Every part, where it lives and what is left |
| [Server day](docs/server-day.md) | Every step from an empty server to the domain switch |
| [Moving the database](docs/database-move.md) | Copying the live data in |
| [ML laboratory](apps/ml-lab/README.md) | Datasets, models and how they are governed |

Built and run by Edison Taimu. No licence has been chosen yet, so please ask before you reuse the code.
Food and reference data keep the terms of their sources.
