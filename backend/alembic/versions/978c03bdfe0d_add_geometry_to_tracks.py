"""add_geometry_to_tracks

Revision ID: 978c03bdfe0d
Revises: 024f60797655
Create Date: 2026-09-25 04:54:33.406311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import geoalchemy2


# revision identifiers, used by Alembic.
revision: str = '978c03bdfe0d'
down_revision: Union[str, Sequence[str], None] = '024f60797655'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # GeoAlchemy2 automatically creates a GiST spatial index via DDL events
    op.add_column('tracks', sa.Column(
        'geometry',
        geoalchemy2.types.Geometry(
            geometry_type='LINESTRING',
            srid=4326,
            dimension=2,
            from_text='ST_GeomFromEWKT',
            name='geometry',
        ),
        nullable=True,
    ))


def downgrade() -> None:
    """Downgrade schema."""
    # GeoAlchemy2 automatically drops the spatial index when the column is dropped
    op.drop_column('tracks', 'geometry')
