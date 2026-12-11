"""Retire previously issued activation codes before enabling temporary passwords."""

from alembic import op

revision = "f486a160a608"
down_revision = "d9b7b3251e82"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE users SET setup_expires_at = NULL WHERE setup_required")


def downgrade():
    # Temporary passwords must never become valid legacy activation codes.
    op.execute("UPDATE users SET setup_expires_at = NULL WHERE setup_required")
