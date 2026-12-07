#!/bin/sh
set -eu
if [ "${AUDIOSENSE_REQUIRE_TLS:-0}" = "1" ]; then
  if [ -z "${AUDIOSENSE_TLS_CERTFILE:-}" ] || [ -z "${AUDIOSENSE_TLS_KEYFILE:-}" ]; then
    echo "TLS requerido: defina AUDIOSENSE_TLS_CERTFILE y AUDIOSENSE_TLS_KEYFILE" >&2
    exit 1
  fi
fi
set -- uvicorn app.main:app --host 0.0.0.0 --port "${AUDIOSENSE_PORT:-8000}"
if [ -n "${AUDIOSENSE_TLS_CERTFILE:-}" ] && [ -n "${AUDIOSENSE_TLS_KEYFILE:-}" ]; then
  set -- "$@" --ssl-certfile "$AUDIOSENSE_TLS_CERTFILE" --ssl-keyfile "$AUDIOSENSE_TLS_KEYFILE"
fi
exec "$@"
