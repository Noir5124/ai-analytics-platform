"""dataset niches

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-20 18:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('datasets', sa.Column('niches', postgresql.ARRAY(sa.String(length=50)), nullable=True))
    op.execute("UPDATE datasets SET niches = ARRAY[niche]")
    op.alter_column('datasets', 'niches', nullable=False)
    op.drop_column('datasets', 'niche')


def downgrade() -> None:
    op.add_column('datasets', sa.Column('niche', sa.String(length=50), nullable=True))
    op.execute("UPDATE datasets SET niche = niches[1]")
    op.alter_column('datasets', 'niche', nullable=False)
    op.drop_column('datasets', 'niches')
