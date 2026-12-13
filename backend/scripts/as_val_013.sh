#!/bin/bash
# Ejecutar desde backend. Solo recursos temporales creados por este proceso.
set -euo pipefail
umask 077
: "${BROWSER_BIN:?Definir ejecutable Chromium}"
export PATH="$PWD/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD"
export NEXT_TELEMETRY_DISABLED=1 PYTHON_DOTENV_DISABLED=1
export WORK="$(mktemp -d /tmp/as013.XXXXXXXX)"
export PGHOST="$WORK" PGUSER=val PGDATABASE=postgres
export AUDIOSENSE_AUTH_DISABLED=0 AUDIOSENSE_TLS_ENABLED=0
export AUDIOSENSE_BOOTSTRAP_ADMIN_USERNAME=val
export AUDIOSENSE_BOOTSTRAP_ADMIN_PASSWORD="$(python -c 'import secrets;print(secrets.token_hex(20))')"
export AUDIOSENSE_CAPTURE_SCOPE='{"company":"C1","provenance":"synthetic","devices":{"D1":"M1","D2":"M2"}}'
cleanup(){
  if [[ -n "${api:-}" ]]; then kill "$api" 2>/dev/null || true; fi
  if [[ -n "${web:-}" ]]; then kill "$web" 2>/dev/null || true; fi
  if [[ -n "${api:-}" ]]; then wait "$api" 2>/dev/null || true; fi
  if [[ -n "${web:-}" ]]; then wait "$web" 2>/dev/null || true; fi
  if [[ -f "$WORK/db/postmaster.pid" ]]; then
    pg_ctl -D "$WORK/db" -m fast -w stop >/dev/null 2>&1 || return
  fi
  python -c 'import os,shutil;shutil.rmtree(os.environ["WORK"])'
}
trap cleanup EXIT
initdb -D "$WORK/db" -U val -A trust --encoding=UTF8 --locale=C > /dev/null
pg_ctl -D "$WORK/db" -o "-k $WORK -h ''" -l "$WORK/pg.log" -w start >/dev/null
for db in plant second field; do createdb "$db"; done
export DATABASE_URL="postgresql+psycopg://val@/plant?host=$WORK" AUDIOSENSE_F10_DB="postgresql+psycopg://val@/plant?host=$WORK"
read -r apiport webport < <(python -c 'import socket; a,b=socket.socket(),socket.socket();a.bind(("localhost",0));b.bind(("localhost",0));print(a.getsockname()[1],b.getsockname()[1])')
export NEXT_PUBLIC_API_URL="http://localhost:$apiport" AUDIOSENSE_CORS_ORIGINS="http://localhost:$webport"
python -m uvicorn app.main:app --host 127.0.0.1 --port "$apiport" --no-access-log >"$WORK/api.log" 2>&1 &
api=$!
# Aislar la compilación de Next y no cargar secretos de otros despliegues.
mkdir "$WORK/web"
cp -R ../frontend/{app,package.json,tsconfig.json,next-env.d.ts,next.config.js,postcss.config.js,tailwind.config.js} "$WORK/web/"
ln -s "$PWD/../frontend/node_modules" "$WORK/web/node_modules"
(cd "$WORK/web"; exec node node_modules/next/dist/bin/next dev -H 127.0.0.1 -p "$webport") >"$WORK/web.log" 2>&1 &
web=$!
python -u scripts/as_val_013.py
