
"""align database constraints with models

Revision ID: cf70a555941c
Revises: 39a6f17c95fd
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "cf70a555941c"
down_revision = "39a6f17c95fd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Align database constraints with SQLAlchemy models."""

    # Replace the approval status constraint to include "executing".
    op.drop_constraint(
        "ck_approval_action_status",
        "approval_actions",
        type_="check",
    )

    op.create_check_constraint(
        "ck_approval_action_status",
        "approval_actions",
        "status IN ('pending', 'approved', 'rejected', "
        "'executing', 'executed', 'expired')",
    )

    # Add missing UserPreference constraints.
    op.create_check_constraint(
        "ck_user_preference_evidence_count",
        "user_preferences",
        "evidence_count >= 1",
    )

    op.create_check_constraint(
        "ck_user_preference_confidence",
        "user_preferences",
        "confidence >= 0 AND confidence <= 1",
    )


def downgrade() -> None:
    """Restore the previous database constraints."""

    op.drop_constraint(
        "ck_user_preference_confidence",
        "user_preferences",
        type_="check",
    )

    op.drop_constraint(
        "ck_user_preference_evidence_count",
        "user_preferences",
        type_="check",
    )

    op.drop_constraint(
        "ck_approval_action_status",
        "approval_actions",
        type_="check",
    )

    op.create_check_constraint(
        "ck_approval_action_status",
        "approval_actions",
        "status IN ('pending', 'approved', 'rejected', "
        "'executed', 'expired')",
    )
