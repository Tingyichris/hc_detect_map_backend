"""Register every table already used by orders or the active map, so seats are the one source."""
import json

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def used_tables(bind) -> set[tuple[str, str]]:
    used = {
        (store, str(code).strip())
        for store, code in bind.execute(sa.text("SELECT DISTINCT store_id, t_id FROM `order`"))
    }
    for store, doc in bind.execute(sa.text("SELECT store_id, doc FROM maps WHERE active = 1")):
        doc = json.loads(doc) if isinstance(doc, str) else doc or {}
        for camera in doc.get("cameras", []):
            if camera.get("role") == "table" and str(camera.get("table_id") or "").strip():
                used.add((store, str(camera["table_id"]).strip()))
    return {(store, code) for store, code in used if code and len(code) <= 32}


def upgrade():
    bind = op.get_bind()
    existing = set(bind.execute(sa.text("SELECT store_id, code FROM table_seat")))
    for store, code in sorted(used_tables(bind) - existing):
        bind.execute(
            sa.text("INSERT INTO table_seat (store_id, code, name) VALUES (:store, :code, :code)"),
            {"store": store, "code": code},
        )


def downgrade():
    """Seeded seats are ordinary registry rows afterwards; leave them in place."""
