"""Store scheduled renewal reminders, delivery status and parent decisions."""

from alembic import op
import sqlalchemy as sa

revision = "9d203cf81b74"
down_revision = "5b97c12de84a"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "renewal_reminders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "enrolment",
            sa.String(36),
            sa.ForeignKey("enrolments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("test", sa.Boolean(), nullable=False),
        sa.Column("due", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("notified", sa.DateTime(timezone=True)),
        sa.Column("email_status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
        sa.Column("decision", sa.String()),
        sa.UniqueConstraint("enrolment", "test"),
    )


def downgrade():
    op.drop_table("renewal_reminders")
