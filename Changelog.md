# Changelog

## Unreleased

- **Behavior change:** update/delete requires ownership **and** the role permission (before: ownership only); reads unchanged
- `userByEmail` (superuser): find an account by e-mail, then `assignRole` / `removeRole`
- **Behavior change:** printing job follows its exam (read/delete by exam owner) instead of the user who created it
- `app/gql/permissions.py` split into `app/access.py`, `app/rbac.py`, `app/gql/auth.py`, `app/gql/validation.py`
- `MAIL_BACKEND=console` needs `MAIL_CONSOLE_ALLOWED=1`; bad mail config stops app startup and deploy
- **API change:** permissions renamed `*.create` -> `*.write` (migration `b3d7e1f40c92`)
- Shared `update_resource` / `delete_resource` in `app/gql/mutations/crud.py`
- Tests: every mutation must have an access gate (`test/test_access.py`); all migrations frozen by hash, teacher role must have every permission the code asks for; helpers in `test/helpers.py`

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
