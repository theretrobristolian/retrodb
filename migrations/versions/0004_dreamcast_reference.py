"""Store Dreamcast Live match independently of RetroAchievements.
Revision ID: 0004
Revises: 0003
"""
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    import sqlalchemy as sa
    op.add_column("library_item", sa.Column("dreamcast_reference", JSONB()))


def downgrade():
    op.drop_column("library_item", "dreamcast_reference")
