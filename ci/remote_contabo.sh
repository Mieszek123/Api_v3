#!/usr/bin/env bash
# Runs on Contabo via: ssh ... 'export ...; bash -s -- <cmd>' < ci/remote_contabo.sh
set -euo pipefail

cmd="${1:?usage: remote_contabo.sh migrate|deploy}"

DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${DB_CONTAINER}:5432/${POSTGRES_DB}}"

docker_login() {
  echo "$CI_REGISTRY_PASSWORD" | docker login "$CI_REGISTRY" -u "$CI_REGISTRY_USER" --password-stdin
}

ensure_network() {
  docker network create "$DOCKER_NETWORK" >/dev/null 2>&1 || true
}

ensure_db() {
  if docker ps --format '{{.Names}}' | grep -qx "$DB_CONTAINER"; then
    return 0
  fi
  docker volume create "$DB_VOLUME" >/dev/null
  docker rm -f "$DB_CONTAINER" >/dev/null 2>&1 || true
  docker run -d --restart unless-stopped \
    --name "$DB_CONTAINER" \
    --network "$DOCKER_NETWORK" \
    -e POSTGRES_USER="$POSTGRES_USER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    -e POSTGRES_DB="$POSTGRES_DB" \
    -v "$DB_VOLUME:/var/lib/postgresql/data" \
    "$POSTGRES_IMAGE"
}

wait_db() {
  for i in $(seq 1 30); do
    if docker exec "$DB_CONTAINER" pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
      echo "Postgres ready"
      return 0
    fi
    sleep 2
  done
  echo "Postgres did not become ready in time" >&2
  exit 1
}

pull_app() {
  docker pull "$TAG_COMMIT"
}

run_migrate() {
  docker run --rm --network "$DOCKER_NETWORK" \
    -e DATABASE_URL="$DATABASE_URL" \
    "$TAG_COMMIT" \
    /app/.venv/bin/alembic upgrade head
}

# same rule the app enforces at startup, checked before migrating and before the old container is removed
check_mail_backend() {
  docker run --rm -e MAIL_BACKEND="${MAIL_BACKEND:-none}" "$TAG_COMMIT" \
    /app/.venv/bin/python -c "from app.mail import mail_backend; mail_backend()"
}

run_api() {
  docker container rm -f "${OLD_API_IMAGE_NAME}-${CI_COMMIT_REF_NAME}" >/dev/null 2>&1 || true
  docker container rm -f "${IMAGE_NAME}-${CI_COMMIT_REF_NAME}" >/dev/null 2>&1 || true
  docker run -d --restart unless-stopped \
    -p "${PORT_EXPOSE}:${PORT}" \
    --name "${IMAGE_NAME}-${CI_COMMIT_REF_NAME}" \
    --network "$DOCKER_NETWORK" \
    -e PORT="$PORT" \
    -e DATABASE_URL="$DATABASE_URL" \
    -e SECRET="$SECRET" \
    -e JWT_SECRET="${JWT_SECRET:-}" \
    -e ADMIN_API_TOKEN="${ADMIN_API_TOKEN:-}" \
    -e RESET_SECRET="${RESET_SECRET:-}" \
    -e VERIFY_SECRET="${VERIFY_SECRET:-}" \
    -e FORWARDED_ALLOW_IPS="${FORWARDED_ALLOW_IPS:-127.0.0.1}" \
    -e MAIL_BACKEND="${MAIL_BACKEND:-none}" \
    -e FRONTEND_URL="${FRONTEND_URL:-https://testforge.pl}" \
    -e REQUIRE_VERIFIED_EMAIL="${REQUIRE_VERIFIED_EMAIL:-0}" \
    "$TAG_COMMIT"
}

case "$cmd" in
  migrate)
    docker_login
    pull_app
    check_mail_backend
    ensure_network
    ensure_db
    wait_db
    run_migrate
    ;;
  deploy)
    docker_login
    pull_app
    ensure_network
    check_mail_backend
    run_api
    ;;
  *)
    echo "unknown command: $cmd" >&2
    exit 1
    ;;
esac
