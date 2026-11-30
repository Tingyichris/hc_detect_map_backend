"""Create the independent user account table."""
from alembic import op

from hcdmap_backend.models.user import User

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    User.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_table("user")
