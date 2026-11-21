# Changelog

## 0.0.10

- CI cleanup: Contabo logic in `ci/remote_contabo.sh`, SSH in `ci/ssh_setup.sh`
- DinD only on docker jobs; Magidoc builds in /tmp without touching `docs/`

## 0.0.9

- CI `test` stage (pytest + Alembic upgrade/downgrade) before migrate/deploy
- Initial Alembic revision rewritten as real `op.create_table` DDL (same rev `873df25614ea`)
- Local compose init creates `api_test` and `api_migrate` databases

## 0.0.8

- Magidoc `siteRoot` empty string for Pages unique-domain root (SvelteKit)

## 0.0.7

- Magidoc `siteRoot` set to `/` for GitLab Pages unique domain

## 0.0.6

- Magidoc: add queryGenerationFactories for UUID, Date, DateTime, Decimal

## 0.0.5

- Fix Magidoc config: remove unsupported `appDescription` option

## 0.0.4

- GraphQL autodocs in CI: export SDL + Magidoc → GitLab Pages
- GraphiQL enabled on `/graphql`; `scripts/export_graphql_schema.py`

## 0.0.3

- Fix Docker image tags in CI (`GL_REGISTRY_URI` / `$CI_REGISTRY_IMAGE`)

## 0.0.2

- Added Alembic (async) with initial schema migration; removed lifespan `create_all`
- CI/CD: build → migrate → deploy on Contabo; dedicated Postgres container on `api_v3_net`
- API production port **5430** (`api.testforge.pl`); deploy stops legacy `exam-project-api-main`
- Scheduled cleanup job for old pipelines/artifacts
- Dockerfile includes alembic; docs list required GitLab CI variables

## 0.0.1

- Cloned `egzaminy/api_v3` from GitLab into this workspace
- Added `Project.md` with structure and stack notes
