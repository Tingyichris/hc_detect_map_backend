"""Add a table registry independent of camera configuration."""
from alembic import op

from hcdmap_backend.models.table_seat import TableSeat

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    TableSeat.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_table("table_seat")
