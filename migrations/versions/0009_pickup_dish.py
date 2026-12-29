"""Add the recognised dish to pickup rows; existing rows stay NULL."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import VARCHAR

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("table_log")}


def upgrade():
    # 0001 creates tables from the current models, so a new database already has both.
    columns = _columns()
    if "dish" not in columns:
        op.add_column("table_log", sa.Column("dish", sa.String(32), nullable=True))
    if "dish_name" not in columns:
        # Chinese names need utf8mb4 even when the table default is something else.
        name = sa.String(64).with_variant(VARCHAR(64, charset="utf8mb4"), "mysql", "mariadb")
        op.add_column("table_log", sa.Column("dish_name", name, nullable=True))


def downgrade():
    columns = _columns()
    for name in ("dish_name", "dish"):
        if name in columns:
            op.drop_column("table_log", name)
