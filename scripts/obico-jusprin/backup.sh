#!/usr/bin/env bash
# Run on the Umbrel host with the application stopped.
set -euo pipefail
umask 077
data=$(realpath -e "${1:?Pass the stopped app data directory}")
dest=$(realpath -e "${2:?Pass an existing separate backup directory}")
case "$dest/" in
  "$data/"*) echo "Use a destination outside the data directory" >&2; exit 1 ;;
esac
test -f "$data/db.sqlite3" && test -s "$data/.django_secret_key" || { echo "Missing database or signing key" >&2; exit 1; }
running=$(docker ps --format '{{.Names}}')
if grep -Eq 'cartercloud[-_]obico' <<<"$running"; then
  echo "Stop Obico before making an offline backup" >&2
  exit 1
fi
out=$(mktemp -d "$dest/obico-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
tar -C "$data" --exclude=./ad5x/agent.sock -czf "$out/data.tar.gz" .
cd "$out"
sha256sum data.tar.gz > SHA256SUMS
sha256sum --check SHA256SUMS
mkdir verify
tar -xzf data.tar.gz -C verify
cmp "$data/.django_secret_key" verify/.django_secret_key
python3 - <<'PY'
import sqlite3
with sqlite3.connect("file:verify/db.sqlite3?mode=ro", uri=True) as db:
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise SystemExit("Backup database failed integrity check")
    db.execute("SELECT count(*) FROM django_migrations")
PY
# Remove only the temporary extraction verified above.
python3 -c "import shutil; shutil.rmtree('verify')"
echo "Verified backup in $out"
