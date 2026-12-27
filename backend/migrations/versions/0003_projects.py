"""projects, scoping project_id, backfill legacy data and RLS policies

Revision ID: 0003_projects
Revises: 0002_seed_security
Create Date: 2026-12-27
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_projects"
down_revision: Union[str, None] = "0002_seed_security"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY = "legacy-f10"
SCOPED_TABLES = ("f10_assets", "f10_sensors", "f10_readings", "f10_capture", "f10_reports")


def _inspector():
    return sa.inspect(op.get_bind())


def _table_exists(name: str) -> bool:
    return name in set(_inspector().get_table_names())


def _columns(table: str):
    return {col["name"] for col in _inspector().get_columns(table)}


def _pg() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.now(timezone.utc).isoformat()
    existing = set(_inspector().get_table_names())

    # Crear el esquema industrial nuevo si la base es virgen; si existen
    # tablas heredadas se migran a continuacion sin destruir datos.
    required_new = {"f10_assets", "f10_sensors", "f10_readings", "f10_reports"}
    if not required_new <= existing:
        from app.industrial.repository import metadata as f10_metadata
        f10_metadata.create_all(bind)
        existing = set(_inspector().get_table_names())

    if not _table_exists("f10_projects"):
        op.create_table(
            "f10_projects",
            sa.Column("project_id", sa.String(64), primary_key=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("company", sa.String(200), nullable=False, server_default=""),
            sa.Column("plant", sa.String(200), nullable=False, server_default=""),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("environment", sa.String(32), nullable=False, server_default="experimental"),
            sa.Column("owner_user_id", sa.Integer(), nullable=True),
            sa.Column("capture_scope", sa.Text(), nullable=True),
            sa.Column("created_at", sa.String(40), nullable=False),
            sa.Column("updated_at", sa.String(40), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
            sa.CheckConstraint("environment IN ('experimental', 'physical_acquisition')",
                               name="ck_f10_projects_environment"),
        )
        op.create_index("idx_f10_projects_owner", "f10_projects", ["owner_user_id"])
    if not _table_exists("f10_project_members"):
        op.create_table(
            "f10_project_members",
            sa.Column("project_id", sa.String(64), sa.ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True),
            sa.Column("user_id", sa.Integer(), primary_key=True),
            sa.Column("role", sa.String(32), nullable=False, server_default="viewer"),
            sa.Column("created_at", sa.String(40), nullable=False),
            sa.CheckConstraint("role IN ('viewer','operator','admin')", name="ck_f10_project_members_role"),
        )
        op.create_index("idx_f10_project_members_user", "f10_project_members", ["user_id"])
    if not _table_exists("f10_active_projects"):
        op.create_table(
            "f10_active_projects",
            sa.Column("user_id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.String(64), sa.ForeignKey("f10_projects.project_id", ondelete="CASCADE"), nullable=False),
            sa.Column("updated_at", sa.String(40), nullable=False),
        )
    # Completa tablas auxiliares ausentes (p. ej. f10_capture) con el esquema nuevo.
    from app.industrial.repository import metadata as f10_metadata
    f10_metadata.create_all(bind)
    # Fila del proyecto heredado (backfill no destructivo de datos previos).
    op.execute(sa.text(
        "INSERT INTO f10_projects (project_id, name, company, plant, description, "
        "environment, owner_user_id, capture_scope, created_at, updated_at, revision) "
        "VALUES (:pid, :name, '', '', :desc, 'experimental', NULL, NULL, :now, :now, 1) "
        "ON CONFLICT (project_id) DO NOTHING"
    ).bindparams(
        pid=LEGACY,
        name="Proyecto heredado F10",
        desc="Datos y resultados previos a AS-UX-02, preservados sin cambios.",
        now=now,
    ))

    # Migrar tablas industriales heredadas a PK compuesta con project_id.
    constraints_by_table = {
        "f10_assets": [
            ("f10_assets", "f10_assets_pkey", "PRIMARY KEY (project_id, asset_id)"),
        ],
        "f10_sensors": [],
        "f10_readings": [],
        "f10_reports": [],
    }
    legacy_tables = set()
    for table in required_new:
        if "project_id" in _columns(table):
            continue
        legacy_tables.add(table)
        op.execute(sa.text(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS project_id VARCHAR(64)"
        ))
        bind.execute(sa.text(f"UPDATE {table} SET project_id = :pid WHERE project_id IS NULL"), {"pid": LEGACY})
        op.execute(sa.text(
            f"ALTER TABLE {table} ALTER COLUMN project_id SET DEFAULT '{LEGACY}'"
        ))
        op.execute(sa.text(f"ALTER TABLE {table} ALTER COLUMN project_id SET NOT NULL"))

    if _pg():
        def exec_sql(sql: str) -> None:
            op.execute(sa.text(sql))

        # FKs a proyectos y reemplazo de restricciones solo en tablas heredadas.
        if "f10_assets" in legacy_tables:
            exec_sql("ALTER TABLE f10_assets DROP CONSTRAINT IF EXISTS f10_assets_pkey")
            exec_sql("ALTER TABLE f10_assets ADD CONSTRAINT f10_assets_pkey PRIMARY KEY (project_id, asset_id)")
            exec_sql("ALTER TABLE f10_assets DROP CONSTRAINT IF EXISTS f10_assets_project_fk")
            exec_sql("ALTER TABLE f10_assets ADD CONSTRAINT f10_assets_project_fk FOREIGN KEY (project_id) REFERENCES f10_projects(project_id) ON DELETE CASCADE")

        if "f10_sensors" in legacy_tables:
            exec_sql("ALTER TABLE f10_sensors DROP CONSTRAINT IF EXISTS f10_sensors_pkey")
            exec_sql("ALTER TABLE f10_sensors ADD CONSTRAINT f10_sensors_pkey PRIMARY KEY (project_id, sensor_id)")
            exec_sql("ALTER TABLE f10_sensors DROP CONSTRAINT IF EXISTS f10_sensors_project_fk")
            exec_sql("ALTER TABLE f10_sensors ADD CONSTRAINT f10_sensors_project_fk FOREIGN KEY (project_id) REFERENCES f10_projects(project_id) ON DELETE CASCADE")
            exec_sql("ALTER TABLE f10_sensors DROP CONSTRAINT IF EXISTS fk_f10_sensors_asset")
            exec_sql("ALTER TABLE f10_sensors ADD CONSTRAINT fk_f10_sensors_asset FOREIGN KEY (project_id, asset_id) REFERENCES f10_assets(project_id, asset_id) ON DELETE CASCADE")

        if "f10_readings" in legacy_tables:
            exec_sql("ALTER TABLE f10_readings DROP CONSTRAINT IF EXISTS f10_readings_pkey")
            exec_sql("DROP INDEX IF EXISTS idx_f10_readings_time")
            exec_sql("DROP INDEX IF EXISTS idx_f10_readings_asset")
            exec_sql("ALTER TABLE f10_readings ADD CONSTRAINT f10_readings_pkey PRIMARY KEY (project_id, reading_id)")
            exec_sql("ALTER TABLE f10_readings DROP CONSTRAINT IF EXISTS f10_readings_project_fk")
            exec_sql("ALTER TABLE f10_readings ADD CONSTRAINT f10_readings_project_fk FOREIGN KEY (project_id) REFERENCES f10_projects(project_id) ON DELETE CASCADE")
            exec_sql("ALTER TABLE f10_readings DROP CONSTRAINT IF EXISTS fk_f10_readings_asset")
            exec_sql("ALTER TABLE f10_readings ADD CONSTRAINT fk_f10_readings_asset FOREIGN KEY (project_id, asset_id) REFERENCES f10_assets(project_id, asset_id) ON DELETE CASCADE")
            exec_sql("ALTER TABLE f10_readings DROP CONSTRAINT IF EXISTS fk_f10_readings_sensor")
            exec_sql("ALTER TABLE f10_readings ADD CONSTRAINT fk_f10_readings_sensor FOREIGN KEY (project_id, sensor_id) REFERENCES f10_sensors(project_id, sensor_id) ON DELETE CASCADE")
            exec_sql("CREATE INDEX IF NOT EXISTS idx_f10_readings_time ON f10_readings (project_id, recorded_at, asset_id, sensor_id)")
            exec_sql("CREATE INDEX IF NOT EXISTS idx_f10_readings_asset ON f10_readings (project_id, asset_id, sensor_id, recorded_at)")

        if "f10_reports" in legacy_tables:
            exec_sql("ALTER TABLE f10_reports DROP CONSTRAINT IF EXISTS f10_reports_pkey")
            exec_sql("ALTER TABLE f10_reports DROP CONSTRAINT IF EXISTS f10_reports_content_sha256_key")
            exec_sql("ALTER TABLE f10_reports ADD CONSTRAINT f10_reports_pkey PRIMARY KEY (project_id, report_id)")
            exec_sql("ALTER TABLE f10_reports DROP CONSTRAINT IF EXISTS uq_f10_reports_content")
            exec_sql("ALTER TABLE f10_reports ADD CONSTRAINT uq_f10_reports_content UNIQUE (project_id, content_sha256)")
            exec_sql("ALTER TABLE f10_reports DROP CONSTRAINT IF EXISTS f10_reports_project_fk")
            exec_sql("ALTER TABLE f10_reports ADD CONSTRAINT f10_reports_project_fk FOREIGN KEY (project_id) REFERENCES f10_projects(project_id) ON DELETE CASCADE")

        if _table_exists("f10_capture"):
            capture_legacy = "project_id" not in _columns("f10_capture")
            if capture_legacy:
                exec_sql("ALTER TABLE f10_capture ADD COLUMN IF NOT EXISTS project_id VARCHAR(64)")
                exec_sql(f"UPDATE f10_capture SET project_id = '{LEGACY}' WHERE project_id IS NULL")
                exec_sql(f"ALTER TABLE f10_capture ALTER COLUMN project_id SET DEFAULT '{LEGACY}'")
                exec_sql("ALTER TABLE f10_capture ALTER COLUMN project_id SET NOT NULL")
                exec_sql("ALTER TABLE f10_capture DROP CONSTRAINT IF EXISTS f10_capture_pkey")
                exec_sql("DROP INDEX IF EXISTS idx_capture_session")
                exec_sql("ALTER TABLE f10_capture ADD CONSTRAINT f10_capture_pkey PRIMARY KEY (project_id, reading_id)")
                exec_sql("ALTER TABLE f10_capture DROP CONSTRAINT IF EXISTS f10_capture_project_fk")
                exec_sql("ALTER TABLE f10_capture ADD CONSTRAINT f10_capture_project_fk FOREIGN KEY (project_id) REFERENCES f10_projects(project_id) ON DELETE CASCADE")
                exec_sql("ALTER TABLE f10_capture DROP CONSTRAINT IF EXISTS fk_f10_capture_reading")
                exec_sql("CREATE UNIQUE INDEX IF NOT EXISTS idx_capture_session ON f10_capture (project_id, session_key, sequence)")

        # Alcance de captura heredado pasa al proyecto heredado sin borrar la tabla legada.
        if _table_exists("f10_capture_scope"):
            exec_sql(
                "UPDATE f10_projects SET capture_scope = (SELECT config FROM f10_capture_scope WHERE singleton = 1) "
                f"WHERE project_id = '{LEGACY}' AND capture_scope IS NULL AND EXISTS (SELECT 1 FROM f10_capture_scope WHERE singleton = 1)"
            )

        # RLS y funciones de autorizacion. El rol de runtime debe ser distinto del propietario.
        exec_sql("""
            CREATE OR REPLACE FUNCTION f10_current_user_id() RETURNS integer
            LANGUAGE sql STABLE AS $$
              SELECT NULLIF(current_setting('app.user_id', true), '')::integer
            $$;
        """)
        exec_sql("""
            CREATE OR REPLACE FUNCTION f10_project_role(p_project_id text) RETURNS text
            LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
              SELECT role FROM f10_project_members
              WHERE project_id = p_project_id AND user_id = f10_current_user_id()
              LIMIT 1
            $$;
        """)
        for fn_name, body in (
            ("f10_is_member", "SELECT (SELECT f10_project_role(p_project_id) IS NOT NULL)"),
            ("f10_is_project_admin", "SELECT (SELECT f10_project_role(p_project_id) = 'admin')"),
            ("f10_is_project_owner", "SELECT EXISTS (SELECT 1 FROM f10_projects WHERE project_id = p_project_id AND owner_user_id = f10_current_user_id())"),
        ):
            exec_sql(f"""
                CREATE OR REPLACE FUNCTION {fn_name}(p_project_id text) RETURNS boolean
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
                  {body}
                $$;
            """)
        exec_sql("GRANT EXECUTE ON FUNCTION f10_current_user_id() TO PUBLIC")
        for fn_name in ("f10_project_role", "f10_is_member", "f10_is_project_admin", "f10_is_project_owner"):
            exec_sql(f"REVOKE ALL ON FUNCTION {fn_name}(text) FROM PUBLIC")
            exec_sql(f"GRANT EXECUTE ON FUNCTION {fn_name}(text) TO PUBLIC")

        for table in ("f10_assets", "f10_sensors", "f10_readings", "f10_capture", "f10_reports"):
            if not _table_exists(table):
                continue
            exec_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            exec_sql(f"DROP POLICY IF EXISTS {table}_select ON {table}")
            exec_sql(
                f"CREATE POLICY {table}_select ON {table} FOR SELECT USING (f10_is_member(project_id))"
            )
            exec_sql(f"DROP POLICY IF EXISTS {table}_write ON {table}")
            exec_sql(
                f"CREATE POLICY {table}_write ON {table} FOR ALL "
                "USING (f10_project_role(project_id) IN ('operator','admin')) "
                "WITH CHECK (f10_project_role(project_id) IN ('operator','admin'))"
            )

        exec_sql("ALTER TABLE f10_projects ENABLE ROW LEVEL SECURITY")
        for policy in ("f10_projects_select", "f10_projects_insert", "f10_projects_update", "f10_projects_delete"):
            exec_sql(f"DROP POLICY IF EXISTS {policy} ON f10_projects")
        exec_sql(
            "CREATE POLICY f10_projects_select ON f10_projects FOR SELECT "
            "USING (f10_is_member(project_id) OR owner_user_id = f10_current_user_id())"
        )
        exec_sql(
            "CREATE POLICY f10_projects_insert ON f10_projects FOR INSERT "
            "WITH CHECK (owner_user_id = f10_current_user_id())"
        )
        exec_sql(
            "CREATE POLICY f10_projects_update ON f10_projects FOR UPDATE "
            "USING (f10_is_project_admin(project_id) OR owner_user_id = f10_current_user_id()) "
            "WITH CHECK (f10_is_project_admin(project_id) OR owner_user_id = f10_current_user_id())"
        )
        exec_sql(
            "CREATE POLICY f10_projects_delete ON f10_projects FOR DELETE "
            "USING (f10_is_project_admin(project_id) OR owner_user_id = f10_current_user_id())"
        )
        for table in ("f10_project_members", "f10_active_projects"):
            exec_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        exec_sql("DROP POLICY IF EXISTS f10_project_members_select ON f10_project_members")
        exec_sql(
            "CREATE POLICY f10_project_members_select ON f10_project_members FOR SELECT "
            "USING (f10_is_member(project_id) OR f10_is_project_owner(project_id) OR user_id = f10_current_user_id())"
        )
        exec_sql("DROP POLICY IF EXISTS f10_project_members_write ON f10_project_members")
        exec_sql(
            "CREATE POLICY f10_project_members_write ON f10_project_members FOR ALL "
            "USING (f10_is_project_admin(project_id) OR f10_is_project_owner(project_id)) "
            "WITH CHECK (f10_is_project_admin(project_id) OR f10_is_project_owner(project_id))"
        )
        exec_sql("DROP POLICY IF EXISTS f10_active_projects_own ON f10_active_projects")
        exec_sql(
            "CREATE POLICY f10_active_projects_own ON f10_active_projects FOR ALL "
            "USING (user_id = f10_current_user_id()) WITH CHECK (user_id = f10_current_user_id())"
        )


def downgrade() -> None:
    raise RuntimeError(
        "AS-UX-02 no admite downgrade destructivo: los datos de proyectos deben "
        "exportarse a .aus antes de revertir manualmente."
    )
