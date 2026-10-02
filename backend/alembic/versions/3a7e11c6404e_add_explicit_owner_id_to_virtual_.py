"""add explicit owner_id to virtual_territory

Revision ID: 3a7e11c6404e
Revises: 1e799923987c
Create Date: 2026-10-02 06:36:10.808713

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3a7e11c6404e'
down_revision: Union[str, Sequence[str], None] = '1e799923987c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Add column as nullable=True to avoid breaking existing records
    op.add_column('virtual_territories', sa.Column('owner_id', sa.Integer(), nullable=True))
    
    # 2. Backfill existing records: owner_id = track.user_id
    op.execute(
        """
        UPDATE virtual_territories
        SET owner_id = tracks.user_id
        FROM tracks
        WHERE virtual_territories.track_id = tracks.id
        """
    )
    
    # 3. Now make it nullable=False
    op.alter_column('virtual_territories', 'owner_id', nullable=False)
    
    # 4. Create index and foreign key
    op.create_index(op.f('ix_virtual_territories_owner_id'), 'virtual_territories', ['owner_id'], unique=False)
    op.create_foreign_key('fk_virtual_territories_owner_id_users', 'virtual_territories', 'users', ['owner_id'], ['id'], ondelete='CASCADE')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_virtual_territories_owner_id_users', 'virtual_territories', type_='foreignkey')
    op.drop_index(op.f('ix_virtual_territories_owner_id'), table_name='virtual_territories')
    op.drop_column('virtual_territories', 'owner_id')
