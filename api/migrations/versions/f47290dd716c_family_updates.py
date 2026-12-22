"""Support continuation payments, email delivery and model-level usage."""

import sqlalchemy as sa
from alembic import op

revision = "f47290dd716c"
down_revision = "9d203cf81b74"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "enrolments",
        sa.Column(
            "renewal_of", sa.String(36), sa.ForeignKey("enrolments.id"), index=True
        ),
    )
    op.add_column("enrolments", sa.Column("term_start", sa.DateTime(timezone=True)))
    op.add_column("notifications", sa.Column("email_status", sa.String()))
    op.add_column(
        "notifications", sa.Column("retry_at", sa.DateTime(timezone=True), index=True)
    )
    op.add_column(
        "notifications",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("turns", sa.Column("usage", sa.JSON()))
    op.create_table(
        "model_rates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.String(), nullable=False, unique=True),
        sa.Column("prompt", sa.Float(), nullable=False),
        sa.Column("cached", sa.Float(), nullable=False),
        sa.Column("output", sa.Float(), nullable=False),
    )


def downgrade():
    op.drop_table("model_rates")
    op.drop_column("turns", "usage")
    for column in ("attempts", "retry_at", "email_status"):
        op.drop_column("notifications", column)
    op.drop_column("enrolments", "term_start")
    op.drop_column("enrolments", "renewal_of")
