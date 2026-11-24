# TestforgeApiandDB / api_v3

## Idea

Backend API for the **egzaminy** / Testforge platform (courses, exams, questions, organizations, groups, printing). FastAPI + Strawberry GraphQL + SQLAlchemy, JWT auth via fastapi-users. Schema managed with **Alembic**. Production runs behind Traefik at **`https://api.testforge.pl`** (host port **5430**).

## Source

- GitLab: https://gitlab.com/egzaminy/api_v3
- Traefik: https://gitlab.com/egzaminy/traefik (`api-testforge` → `http://45.85.146.163:5430`)
- GraphQL docs (Pages, **private** — musisz być zalogowany na gitlab.com): https://api-v3-cb749f.gitlab.io/
- Live GraphiQL: https://api.testforge.pl/graphql

## Structure

```
.
├── main.py                 # uvicorn entry: app.app:app
├── Dockerfile              # image includes app + alembic + scripts
├── docker-compose.yaml     # local Postgres 17 only
├── alembic.ini
├── alembic/                # migrations (async env)
├── magidoc.mjs             # Magidoc static GraphQL docs config
├── scripts/export_graphql_schema.py
├── pyproject.toml / uv.lock
├── .gitlab-ci.yml          # build → test → migrate → deploy → docs → cleanup
├── ci/                     # ssh_setup.sh, remote_contabo.sh (Contabo ops)
├── .env.example
├── app/
│   ├── app.py              # FastAPI app, auth routes, GraphQL, CORS
│   ├── db.py               # async engine / session / User db adapter
│   ├── users.py            # fastapi-users auth backend
│   ├── schemas.py
│   ├── routes.py
│   ├── access.py           # access model: resources, owners, read/write rules
│   ├── rbac.py             # permission names + role check
│   ├── models/
│   └── gql/
├── test/
└── docs/schema.svg         # DB diagram (not Magidoc output)
```

## Stack

- Python >= 3.12, uv
- FastAPI, uvicorn, Strawberry GraphQL (`/graphql` + GraphiQL)
- fastapi-users (JWT)
- SQLAlchemy + asyncpg, Alembic
- Postgres 17
- Magidoc → GitLab Pages for GraphQL autodocs

## Local run

1. Copy `.env.example` → `.env`
2. `docker compose up -d` (Postgres)
3. `uv sync`
4. `uv run alembic upgrade head`
5. `uv run python main.py`
6. Optional schema export: `uv run python scripts/export_graphql_schema.py`
7. Optional docs: `npx @magidoc/cli generate` (needs `graphql/schema.graphql`)

## CI/CD (GitLab → Contabo + Pages)

Stages: **build** → **test** → **migrate** → **deploy** → **docs**; **cleanup** on schedule.

| Stage | What |
|-------|------|
| build | Docker build/push to GitLab registry (`PORT=5430`) |
| test | pytest + Alembic upgrade/downgrade against Postgres service (blocks migrate/deploy) |
| migrate | SSH: ensure Docker network + Postgres container, `alembic upgrade head` |
| deploy | SSH: remove legacy `exam-project-api-main` and previous v3, run API on `:5430` on `api_v3_net` |
| docs | Export GraphQL SDL from image; Magidoc → GitLab Pages (`public/`) |
| cleanup | Keep newest pipeline per branch; delete older pipelines/artifacts (`GITLAB_TOKEN`) |

### Migrations

- Revisions live in `alembic/versions/` as real DDL (`op.create_table`), not `metadata.create_all`
- Released revisions are frozen: never edit them (incl. `873df25614ea` and the RBAC seed `c4f1a2b9d7e3`), add a new revision; `test/test_migrations.py` enforces it by hash (every revision must be listed there)
- Permission names live in `app/rbac.py`; changing them needs a new revision (test compares DB with code)
- New model changes: `uv run alembic revision --autogenerate -m "..."` then review + `upgrade head`
- Do **not** rotate `SECRET` casually — invalidates all JWTs and reset/verify tokens

Production containers:

- `exam-project-api-v3-db` — Postgres 17, volume `exam-project-api-v3-pgdata`, network `api_v3_net` (no host port)
- `exam-project-api-v3-main` — API, `-p 5430:5430`, same network

`DATABASE_URL` in production: `postgresql+asyncpg://app:<POSTGRES_PASSWORD>@exam-project-api-v3-db:5432/api`

### Required GitLab CI/CD variables (`egzaminy/api_v3`)

| Variable | Notes |
|----------|--------|
| `CONTABO_SSH_KEY` | base64 private key |
| `CONTABO_SERVER_USER` | SSH user |
| `CONTABO_SERVER_IP` | Contabo host |
| `SECRET` | app JWT/secret (fallback, gdy brak poniższych) |
| `JWT_SECRET` | podpis tokenów logowania |
| `RESET_SECRET` | tokeny resetu hasła |
| `VERIFY_SECRET` | tokeny weryfikacji maila |
| `FORWARDED_ALLOW_IPS` | IP reverse proxy, któremu uvicorn ufa w `X-Forwarded-For` (domyślnie `127.0.0.1`) |
| `MAIL_BACKEND` | `none` (domyślnie, nic nie wysyła) / `console` (tylko lokalnie, loguje treść z tokenem; wymaga `MAIL_CONSOLE_ALLOWED=1`, inaczej aplikacja nie startuje, a deploy się zatrzymuje) |
| `FRONTEND_URL` | baza linków w mailach (reset hasła, weryfikacja), domyślnie `https://testforge.pl` |
| `REQUIRE_VERIFIED_EMAIL` | `1` = logowanie wymaga potwierdzonego maila; domyślnie `0` |
| `POSTGRES_PASSWORD` | masked; URL-safe preferred |
| `GITLAB_TOKEN` | for cleanup job (API delete pipelines) |
| `GL_REGISTRY_URI` | `registry.gitlab.com/egzaminy/api_v3` |

Optional overrides (defaults in `.gitlab-ci.yml`): `POSTGRES_USER` (`app`), `POSTGRES_DB` (`api`), `PORT_EXPOSE` (`5430`).

Registry auth uses built-in `CI_REGISTRY_*`.

## Traefik

No Traefik repo change required: `api.testforge.pl` already routes to port **5430**. Deploying api_v3 on that port replaces the legacy Node API for that URL.
