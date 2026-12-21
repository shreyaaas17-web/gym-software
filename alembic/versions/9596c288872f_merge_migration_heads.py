# alembic/script.py.mako
"""merge migration heads

Revision ID: 9596c288872f
Revises: a6b27f4c9d10, b7d3e5a1c9f2
Create Date: 2026-12-21 09:46:39.416391

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9596c288872f'
down_revision = ('a6b27f4c9d10', 'b7d3e5a1c9f2')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass