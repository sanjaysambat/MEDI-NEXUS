"""Step 7 & 8 Doctors and Hospitals

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-02 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add columns to doctor_profiles
    op.add_column('doctor_profiles', sa.Column('bio', sa.Text(), nullable=True))
    op.add_column('doctor_profiles', sa.Column('consultation_fee', sa.Float(), nullable=True))
    op.add_column('doctor_profiles', sa.Column('consultation_modes', sa.String(length=100), server_default="In-person", nullable=False))
    op.add_column('doctor_profiles', sa.Column('sub_specialty', sa.String(length=100), nullable=True))

    # 2. Add columns to appointments
    # First create ENUM type manually if needed for PostgreSQL, but since we might use SQLite for dev we just use sa.Enum
    op.add_column('appointments', sa.Column('appointment_type', sa.String(length=20), server_default='CONSULTATION', nullable=False))
    op.add_column('appointments', sa.Column('doctor_notes', sa.Text(), nullable=True))
    op.add_column('appointments', sa.Column('patient_notes', sa.Text(), nullable=True))
    # Update appointment_status enum to include CHECKED_IN, IN_PROGRESS if using native enums (we are using native_enum=False in models, so it's a VARCHAR)

    # 3. Add columns to hospital_profiles
    op.add_column('hospital_profiles', sa.Column('description', sa.Text(), nullable=True))
    op.add_column('hospital_profiles', sa.Column('city', sa.String(length=120), nullable=True))
    op.add_column('hospital_profiles', sa.Column('state', sa.String(length=120), nullable=True))
    op.add_column('hospital_profiles', sa.Column('postal_code', sa.String(length=20), nullable=True))
    op.add_column('hospital_profiles', sa.Column('email', sa.String(length=255), nullable=True))
    op.add_column('hospital_profiles', sa.Column('website', sa.String(length=255), nullable=True))
    op.add_column('hospital_profiles', sa.Column('operating_hours', sa.String(length=500), nullable=True))
    op.add_column('hospital_profiles', sa.Column('verification', sa.String(length=20), server_default='PENDING', nullable=False))
    op.add_column('hospital_profiles', sa.Column('facilities_info', sa.Text(), nullable=True))
    op.add_column('hospital_profiles', sa.Column('insurance_partners', sa.Text(), nullable=True))
    op.add_column('hospital_profiles', sa.Column('ambulance_available', sa.Boolean(), server_default='false', nullable=False))

    # 4. Create table doctor_schedules
    op.create_table(
        'doctor_schedules',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('doctor_id', sa.Uuid(), nullable=False),
        sa.Column('day_of_week', sa.Integer(), nullable=False),
        sa.Column('start_time', sa.String(length=16), nullable=False),
        sa.Column('end_time', sa.String(length=16), nullable=False),
        sa.Column('slot_duration', sa.Integer(), nullable=False),
        sa.Column('is_available', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctor_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_doctor_schedules_doctor_id'), 'doctor_schedules', ['doctor_id'], unique=False)
    op.create_index(op.f('ix_doctor_schedules_day_of_week'), 'doctor_schedules', ['day_of_week'], unique=False)

    # 5. Create table doctor_schedule_exceptions
    op.create_table(
        'doctor_schedule_exceptions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('doctor_id', sa.Uuid(), nullable=False),
        sa.Column('exception_date', sa.Date(), nullable=False),
        sa.Column('reason', sa.String(length=255), nullable=False),
        sa.Column('exception_type', sa.String(length=30), nullable=False),
        sa.Column('start_time', sa.String(length=16), nullable=True),
        sa.Column('end_time', sa.String(length=16), nullable=True),
        sa.Column('is_available', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctor_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_doctor_schedule_exceptions_doctor_id'), 'doctor_schedule_exceptions', ['doctor_id'], unique=False)
    op.create_index(op.f('ix_doctor_schedule_exceptions_exception_date'), 'doctor_schedule_exceptions', ['exception_date'], unique=False)

    # 6. Create table hospital_departments
    op.create_table(
        'hospital_departments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('hospital_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('head_doctor_id', sa.Uuid(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['head_doctor_id'], ['doctor_profiles.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['hospital_id'], ['hospital_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_hospital_departments_hospital_id'), 'hospital_departments', ['hospital_id'], unique=False)
    op.create_index(op.f('ix_hospital_departments_name'), 'hospital_departments', ['name'], unique=False)

    # 7. Create table hospital_services
    op.create_table(
        'hospital_services',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('hospital_id', sa.Uuid(), nullable=False),
        sa.Column('service_type', sa.String(length=60), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['hospital_id'], ['hospital_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_hospital_services_hospital_id'), 'hospital_services', ['hospital_id'], unique=False)

    # 8. Create table notifications
    op.create_table(
        'notifications',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('type', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('channel', sa.String(length=30), nullable=False),
        sa.Column('is_read', sa.Boolean(), nullable=False),
        sa.Column('read_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)

    # 9. Create table audit_logs
    op.create_table(
        'audit_logs',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('action', sa.String(length=120), nullable=False),
        sa.Column('entity_type', sa.String(length=120), nullable=False),
        sa.Column('entity_id', sa.String(length=80), nullable=True),
        sa.Column('ip_address', sa.String(length=64), nullable=True),
        sa.Column('user_agent', sa.String(length=255), nullable=True),
        sa.Column('log_metadata', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_entity_type'), 'audit_logs', ['entity_type'], unique=False)
    op.create_index('ix_audit_logs_timestamp', 'audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)


def downgrade() -> None:
    # 1. Drop tables created in 0002 (reverse dependency order)
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("hospital_services")
    op.drop_table("hospital_departments")
    op.drop_table("doctor_schedule_exceptions")
    op.drop_table("doctor_schedules")

    # 2. Drop columns added to hospital_profiles
    with op.batch_alter_table("hospital_profiles") as batch:
        batch.drop_column("ambulance_available")
        batch.drop_column("insurance_partners")
        batch.drop_column("facilities_info")
        batch.drop_column("verification")
        batch.drop_column("operating_hours")
        batch.drop_column("website")
        batch.drop_column("email")
        batch.drop_column("postal_code")
        batch.drop_column("state")
        batch.drop_column("city")
        batch.drop_column("description")

    # 3. Drop columns added to appointments
    with op.batch_alter_table("appointments") as batch:
        batch.drop_column("patient_notes")
        batch.drop_column("doctor_notes")
        batch.drop_column("appointment_type")

    # 4. Drop columns added to doctor_profiles
    with op.batch_alter_table("doctor_profiles") as batch:
        batch.drop_column("sub_specialty")
        batch.drop_column("consultation_modes")
        batch.drop_column("consultation_fee")
        batch.drop_column("bio")
