"""seed security roles and permissions

Revision ID: 0002_seed_security
Revises: 0001_security
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_seed_security"
down_revision: Union[str, None] = "0001_security"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO auth_roles (id, name, description) VALUES
          (1, 'viewer', 'Rol viewer'),
          (2, 'operator', 'Rol operator'),
          (3, 'admin', 'Rol admin')
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO auth_permissions (id, name, description) VALUES
          (1, 'read', 'Consultar datos y estado'),
          (2, 'write', 'Crear informes, analizar y operar configuracion no administrativa'),
          (3, 'admin', 'Administrar usuarios, roles y auditoria')
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO auth_role_permissions (role_id, permission_id) VALUES
          (1, 1), (2, 1), (2, 2), (3, 1), (3, 2), (3, 3)
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM auth_role_permissions")
    op.execute("DELETE FROM auth_permissions")
    op.execute("DELETE FROM auth_roles")
