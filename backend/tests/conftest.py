"""Configuracion de pruebas: sin PostgreSQL ni driver psycopg."""

import os

# ``app.db`` crea el engine al importar; usar SQLite evita requerir psycopg.
# El engine es perezoso: estas pruebas no abren conexiones salvo que usen
# una sesion SQLite propia.
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
