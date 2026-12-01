"""Maps keep one record each: drop superseded versions, keep one tombstone per deleted map."""
import json

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, store_id, version, active, doc FROM maps")).all()
    keep: dict[tuple[str, str], tuple] = {}
    for row in sorted(rows, key=lambda item: item.version, reverse=True):
        doc = json.loads(row.doc) if isinstance(row.doc, str) else row.doc or {}
        key = (row.store_id, doc.get("map_id") or "legacy")
        current = keep.get(key)
        # Same choice as current_records(): the active row, else the newest live row, else
        # the newest tombstone.
        rank = (row.active, not doc.get("_deleted"))
        if current is None or rank > current[1]:
            keep[key] = (row.id, rank)
    kept = {row_id for row_id, _ in keep.values()}
    for row in rows:
        if row.id not in kept:
            bind.execute(sa.text("DELETE FROM maps WHERE id = :id"), {"id": row.id})


def downgrade():
    pass  # deleted versions are not recoverable; restore from a database backup instead
