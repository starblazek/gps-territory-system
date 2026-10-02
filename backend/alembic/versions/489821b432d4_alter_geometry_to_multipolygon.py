"""alter_geometry_to_multipolygon

Revision ID: 489821b432d4
Revises: 3a7e11c6404e
Create Date: 2026-10-02 07:10:54.795913

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '489821b432d4'
down_revision: Union[str, Sequence[str], None] = '3a7e11c6404e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "ALTER TABLE virtual_territories "
        "ALTER COLUMN geometry TYPE geometry(MULTIPOLYGON, 4326) "
        "USING ST_Multi(geometry);"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Downgrading from MULTIPOLYGON to POLYGON safely is not possible without data loss
    # if any territory has been split into multiple disconnected polygons.
    raise NotImplementedError("Downgrade from MULTIPOLYGON to POLYGON is not safely possible without data loss.")
