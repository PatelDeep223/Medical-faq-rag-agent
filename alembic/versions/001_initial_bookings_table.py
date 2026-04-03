"""Initial bookings table

Revision ID: 001
Revises:
Create Date: 2026-04-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bookings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("calendly_event_uri", sa.String(500), unique=True, nullable=True),
        sa.Column("calendly_invitee_uri", sa.String(500), nullable=True),
        sa.Column("event_type_uuid", sa.String(100), nullable=False),
        sa.Column("scheduling_url", sa.Text, nullable=False),
        sa.Column("appointment_type", sa.String(100), nullable=False),
        sa.Column("date", sa.String(10), nullable=False),
        sa.Column("start_time", sa.String(10), nullable=False),
        sa.Column("end_time", sa.String(10), nullable=True),
        sa.Column("duration_minutes", sa.Integer, nullable=False),
        sa.Column("patient_name", sa.String(200), nullable=False),
        sa.Column("patient_email", sa.String(200), nullable=False),
        sa.Column("patient_phone", sa.String(50), nullable=True),
        sa.Column("reason", sa.Text, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("confirmation_code", sa.String(20), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text, nullable=True),
        sa.Column("canceler_type", sa.String(50), nullable=True),
        sa.Column("extra_data", sa.Text, nullable=True),
    )

    # Indexes
    op.create_index("ix_bookings_id", "bookings", ["id"])
    op.create_index("ix_bookings_calendly_event_uri", "bookings", ["calendly_event_uri"])
    op.create_index("ix_bookings_calendly_invitee_uri", "bookings", ["calendly_invitee_uri"])
    op.create_index("ix_bookings_patient_email", "bookings", ["patient_email"])
    op.create_index("ix_bookings_status", "bookings", ["status"])
    op.create_index("ix_bookings_confirmation_code", "bookings", ["confirmation_code"])
    op.create_index("idx_booking_email_status", "bookings", ["patient_email", "status"])
    op.create_index("idx_booking_date_status", "bookings", ["date", "status"])
    op.create_index("idx_booking_created", "bookings", ["created_at"])


def downgrade() -> None:
    op.drop_table("bookings")
