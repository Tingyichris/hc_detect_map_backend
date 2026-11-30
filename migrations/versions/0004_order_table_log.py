"""Rename orders and table logs while retaining existing rows."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

ORDERS = (
    ("table_id", "t_id", sa.String(32), False),
    ("opened_at", "opentime", sa.DateTime(), False),
    ("closed_at", "closetime", sa.DateTime(), True),
)
LOGS = (
    ("table_id", "t_id", sa.String(32), True),
    ("camera_id", "c_id", sa.String(64), False),
    ("session_id", "o_id", sa.Integer(), True),
    ("ts", "eventtime", sa.Float(), False),
)


def rename(source, destination, columns, reverse=False):
    tables = sa.inspect(op.get_bind()).get_table_names()
    if source not in tables:
        if destination not in tables:
            raise RuntimeError(f"Missing both {source} and {destination}")
        return
    if destination in tables:
        raise RuntimeError(f"Both {source} and {destination} exist")
    with op.batch_alter_table(source) as batch:
        for old, new, kind, nullable in columns:
            options = {"existing_type": kind, "existing_nullable": nullable}
            if old == "ts" and not reverse:
                options["type_"] = sa.Double()
            if old == "ts" and reverse:
                options["existing_type"] = sa.Double()
            batch.alter_column(new if reverse else old, new_column_name=old if reverse else new, **options)
    op.rename_table(source, destination)


def upgrade():
    rename("table_sessions", "order", ORDERS)
    rename("pickup_events", "table_log", LOGS)


def downgrade():
    rename("table_log", "pickup_events", LOGS, reverse=True)
    rename("order", "table_sessions", ORDERS, reverse=True)
