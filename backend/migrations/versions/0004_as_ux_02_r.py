"""AS-UX-02-R: alineacion de permisos RLS, recuperacion auditada del proyecto heredado

Revision ID: 0004_as_ux_02_r
Revises: 0003_projects
Create Date: 2026-12-27
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_as_ux_02_r"
down_revision: Union[str, None] = "0003_projects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    def sql(statement: str) -> None:
        op.execute(sa.text(statement))

    # Proyecto heredado con alcance de captura pertenece al entorno fisico.
    sql(
        "UPDATE f10_projects SET environment = 'physical_acquisition' "
        "WHERE project_id = 'legacy-f10' AND capture_scope IS NOT NULL "
        "AND environment = 'experimental'"
    )

    # Alta inicial del administrador del proyecto sin depender de owner_user_id.
    sql("""
        CREATE OR REPLACE FUNCTION f10_register_project_owner(
            p_project_id text, p_user_id integer
        ) RETURNS boolean
        LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM f10_projects
            WHERE project_id = p_project_id AND owner_user_id = p_user_id
          ) THEN
            RETURN false;
          END IF;
          INSERT INTO f10_project_members(project_id, user_id, role, created_at)
          VALUES (
            p_project_id, p_user_id, 'admin',
            to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"')
          )
          ON CONFLICT (project_id, user_id) DO NOTHING;
          RETURN true;
        END;
        $$;
    """)

    # Asignacion explicita y restringida al proyecto heredado; no concede acceso general.
    sql("""
        CREATE OR REPLACE FUNCTION f10_assign_legacy_project(
            p_project_id text, p_user_id integer, p_role text
        ) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        BEGIN
          IF p_project_id <> 'legacy-f10' THEN
            RETURN false;
          END IF;
          IF p_role NOT IN ('viewer', 'operator', 'admin') THEN
            RAISE EXCEPTION 'rol de proyecto invalido';
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM f10_projects WHERE project_id = p_project_id
          ) THEN
            RETURN false;
          END IF;
          INSERT INTO f10_project_members(project_id, user_id, role, created_at)
          VALUES (
            p_project_id, p_user_id, p_role,
            to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"')
          )
          ON CONFLICT (project_id, user_id) DO UPDATE SET role = EXCLUDED.role;
          RETURN true;
        END;
        $$;
    """)
    sql("GRANT EXECUTE ON FUNCTION f10_register_project_owner(text, integer) TO PUBLIC")
    sql("GRANT EXECUTE ON FUNCTION f10_assign_legacy_project(text, integer, text) TO PUBLIC")

    # Alinear proyectos: lectura solo a miembros; edicion operador/admin; borrado admin.
    for policy in ("f10_projects_select", "f10_projects_insert", "f10_projects_update", "f10_projects_delete"):
        sql(f"DROP POLICY IF EXISTS {policy} ON f10_projects")
    sql(
        "CREATE POLICY f10_projects_select ON f10_projects FOR SELECT "
        "USING (f10_is_member(project_id))"
    )
    sql(
        "CREATE POLICY f10_projects_insert ON f10_projects FOR INSERT "
        "WITH CHECK (owner_user_id = f10_current_user_id())"
    )
    sql(
        "CREATE POLICY f10_projects_update ON f10_projects FOR UPDATE "
        "USING (f10_project_role(project_id) IN ('operator','admin')) "
        "WITH CHECK (f10_project_role(project_id) IN ('operator','admin'))"
    )
    sql(
        "CREATE POLICY f10_projects_delete ON f10_projects FOR DELETE "
        "USING (f10_is_project_admin(project_id))"
    )

    # Miembros: visibles para miembros; gestion solo administrador del proyecto.
    sql("DROP POLICY IF EXISTS f10_project_members_select ON f10_project_members")
    sql("DROP POLICY IF EXISTS f10_project_members_write ON f10_project_members")
    sql(
        "CREATE POLICY f10_project_members_select ON f10_project_members FOR SELECT "
        "USING (f10_is_member(project_id))"
    )
    sql(
        "CREATE POLICY f10_project_members_write ON f10_project_members FOR ALL "
        "USING (f10_is_project_admin(project_id)) "
        "WITH CHECK (f10_is_project_admin(project_id))"
    )

    # Proyecto activo: propio miembro o administrador del proyecto (revocacion).
    sql("DROP POLICY IF EXISTS f10_active_projects_own ON f10_active_projects")
    sql(
        "CREATE POLICY f10_active_projects_own ON f10_active_projects FOR ALL "
        "USING ("
        "(user_id = f10_current_user_id() AND f10_is_member(project_id)) "
        "OR f10_is_project_admin(project_id)) "
        "WITH CHECK ("
        "(user_id = f10_current_user_id() AND f10_is_member(project_id)) "
        "OR f10_is_project_admin(project_id))"
    )


def downgrade() -> None:
    raise RuntimeError(
        "AS-UX-02-R no admite downgrade destructivo; exporte los proyectos a .aus."
    )
