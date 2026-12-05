"""add moderated review photo storage key

Revision ID: a18de27d90d1
Revises: 43c25e39057f
Create Date: 2026-12-05 22:35:00

"""
from alembic import op
import sqlalchemy as sa


revision = "a18de27d90d1"
down_revision = "43c25e39057f"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("review", sa.Column("photo_filename", sa.String(length=80), nullable=True))


def downgrade():
    op.drop_column("review", "photo_filename")
