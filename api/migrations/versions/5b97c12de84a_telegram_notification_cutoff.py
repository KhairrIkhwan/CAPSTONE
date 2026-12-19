"""Track the start of each Telegram connection.

Revision ID: 5b97c12de84a
Revises: d8929bf6e4c2
"""

from alembic import op
import sqlalchemy as sa

revision = "5b97c12de84a"
down_revision = "d8929bf6e4c2"
branch_labels = None
depends_on = None


def upgrade():
    """Add a connection timestamp and set a cutoff for pre-existing Telegram links."""
    op.add_column(
        "users",
        sa.Column("telegram_linked_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Existing links have no known connection time. Use the upgrade as a safe
    # cutoff so old queued notifications cannot be sent after the rollout.
    op.execute(
        "UPDATE users SET telegram_linked_at = CURRENT_TIMESTAMP "
        "WHERE telegram_id IS NOT NULL"
    )


def downgrade():
    """Remove the Telegram connection timestamp added by this revision."""
    op.drop_column("users", "telegram_linked_at")
