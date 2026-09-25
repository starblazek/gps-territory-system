"""create_virtual_territories

Revision ID: a8eebf0e4813
Revises: 978c03bdfe0d
Create Date: 2026-09-25 05:21:11.499290

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import geoalchemy2


# revision identifiers, used by Alembic.
revision: str = 'a8eebf0e4813'
down_revision: Union[str, Sequence[str], None] = '978c03bdfe0d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('virtual_territories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('track_id', sa.Integer(), nullable=False),
    sa.Column('area_m2', sa.Float(), nullable=False),
    sa.Column('geometry', geoalchemy2.types.Geometry(geometry_type='POLYGON', srid=4326, dimension=2, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['track_id'], ['tracks.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    # GeoAlchemy2 creates the geometry index automatically
    op.create_index(op.f('ix_virtual_territories_id'), 'virtual_territories', ['id'], unique=False)
    op.create_index(op.f('ix_virtual_territories_track_id'), 'virtual_territories', ['track_id'], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_virtual_territories_track_id'), table_name='virtual_territories')
    op.drop_index(op.f('ix_virtual_territories_id'), table_name='virtual_territories')
    # GeoAlchemy2 drops the geometry index automatically
    op.drop_table('virtual_territories')
