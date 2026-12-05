"""add editable policy content

Revision ID: f65a91c2b3d4
Revises: a18de27d90d1
Create Date: 2026-12-05 22:50:00

"""
from alembic import op
import sqlalchemy as sa


revision = "f65a91c2b3d4"
down_revision = "a18de27d90d1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "policy_content",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reviewed_by", sa.String(length=120), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_policy_content_published", "policy_content", ["published"], unique=False)


def downgrade():
    op.drop_index("ix_policy_content_published", table_name="policy_content")
    op.drop_table("policy_content")
