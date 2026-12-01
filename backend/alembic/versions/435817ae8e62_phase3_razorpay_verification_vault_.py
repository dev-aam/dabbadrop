"""phase3 razorpay verification vault digilocker

Revision ID: 435817ae8e62
Revises: a775e9b8d17b
Create Date: 2026-12-01 14:31:41.086053
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '435817ae8e62'
down_revision: Union[str, None] = 'a775e9b8d17b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    kyc_method_enum = sa.Enum('offline_xml', 'digilocker', name='kyc_method_enum')
    donation_status_enum = sa.Enum('created', 'paid', 'failed', name='donation_status_enum')
    kyc_method_enum.create(bind, checkfirst=True)
    donation_status_enum.create(bind, checkfirst=True)

    op.create_table(
        'webhook_events',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('provider', sa.String(length=40), nullable=False),
        sa.Column('event_id', sa.String(length=120), nullable=False),
        sa.Column('event_type', sa.String(length=80), nullable=False),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_webhook_events_event_id'), 'webhook_events', ['event_id'], unique=True)

    op.add_column(
        'kyc_verifications',
        sa.Column('kyc_method', kyc_method_enum, nullable=False, server_default='offline_xml'),
    )
    op.add_column(
        'partner_organizations',
        sa.Column('fssai_verified', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        'partner_organizations',
        sa.Column('gstin_verified', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column('partner_organizations', sa.Column('verification_provider', sa.String(length=40), nullable=True))
    op.add_column('partner_organizations', sa.Column('verified_entity_name', sa.String(length=200), nullable=True))
    op.add_column('partner_organizations', sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('partner_organizations', sa.Column('certificate_object_key', sa.String(length=500), nullable=True))

    with op.batch_alter_table('thali_donations') as batch_op:
        batch_op.add_column(
            sa.Column('status', donation_status_enum, nullable=False, server_default='paid')
        )
        batch_op.add_column(sa.Column('razorpay_order_id', sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column('razorpay_payment_id', sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column('receipt_number', sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.alter_column('upi_ref_id', existing_type=sa.VARCHAR(length=64), nullable=True)
        batch_op.create_index(op.f('ix_thali_donations_status'), ['status'], unique=False)
        batch_op.create_unique_constraint('uq_thali_donations_razorpay_payment_id', ['razorpay_payment_id'])
        batch_op.create_unique_constraint('uq_thali_donations_razorpay_order_id', ['razorpay_order_id'])
        batch_op.create_unique_constraint('uq_thali_donations_receipt_number', ['receipt_number'])


def downgrade() -> None:
    with op.batch_alter_table('thali_donations') as batch_op:
        batch_op.drop_constraint('uq_thali_donations_receipt_number', type_='unique')
        batch_op.drop_constraint('uq_thali_donations_razorpay_order_id', type_='unique')
        batch_op.drop_constraint('uq_thali_donations_razorpay_payment_id', type_='unique')
        batch_op.drop_index(op.f('ix_thali_donations_status'))
        batch_op.alter_column('upi_ref_id', existing_type=sa.VARCHAR(length=64), nullable=False)
        batch_op.drop_column('paid_at')
        batch_op.drop_column('receipt_number')
        batch_op.drop_column('razorpay_payment_id')
        batch_op.drop_column('razorpay_order_id')
        batch_op.drop_column('status')

    op.drop_column('partner_organizations', 'certificate_object_key')
    op.drop_column('partner_organizations', 'verified_at')
    op.drop_column('partner_organizations', 'verified_entity_name')
    op.drop_column('partner_organizations', 'verification_provider')
    op.drop_column('partner_organizations', 'gstin_verified')
    op.drop_column('partner_organizations', 'fssai_verified')
    op.drop_column('kyc_verifications', 'kyc_method')
    op.drop_index(op.f('ix_webhook_events_event_id'), table_name='webhook_events')
    op.drop_table('webhook_events')
