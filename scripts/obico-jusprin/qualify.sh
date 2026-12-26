#!/usr/bin/env bash
# Disposable Compose integration check for an isolated Linux CI runner.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export APP_DATA_DIR=$(mktemp -d)
export APP_PASSWORD=$(openssl rand -hex 24)
export ENABLE_UPLOAD_ONLY=false ENABLE_PRINTER_ACTIONS=false
echo 'services: {app_proxy: {image: "busybox:1.37.0"}}' >"$APP_DATA_DIR/proxy.yml"
stack=(docker compose -p "obico-test-$$" -f "$here/../../cartercloud-obico/docker-compose.yml" -f "$APP_DATA_DIR/proxy.yml")
cleanup() {
  if [[ $? != 0 ]]; then "${stack[@]}" logs --tail=80 server slicing flashforge ml_api; fi
  "${stack[@]}" down -v
}
trap cleanup EXIT
"${stack[@]}" up -d --wait --wait-timeout 450 server tasks slicing flashforge
web=("${stack[@]}" exec -T server)
"${web[@]}" sh -ec 'export DJANGO_SECRET_KEY="$(cat /data/.django_secret_key)"; exec python manage.py shell' <"$here/smoke.py"
"${stack[@]}" restart slicing flashforge server
"${stack[@]}" up -d --wait --wait-timeout 240 server slicing flashforge
"${web[@]}" env CHECK_RESTART=1 sh -ec 'export DJANGO_SECRET_KEY="$(cat /data/.django_secret_key)"; exec python manage.py shell' <"$here/smoke.py"
