"""Add the operational system log."""
from alembic import op

from hcdmap_backend.models.system_log import SystemLog

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    SystemLog.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_table("system_log")
