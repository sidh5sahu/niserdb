"""normalize_noisetestgipht_casing

Revision ID: b8d7f9e9466f
Revises: b96428c09928
Create Date: 2026-11-17 08:02:40.221611

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b8d7f9e9466f'
down_revision = 'b96428c09928'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE PotatoTable SET workflow_table = 'NoiseTestGiphtTable' WHERE workflow_table = 'NoiseTestGIPHTTable'")


def downgrade():
    op.execute("UPDATE PotatoTable SET workflow_table = 'NoiseTestGIPHTTable' WHERE workflow_table = 'NoiseTestGiphtTable'")

