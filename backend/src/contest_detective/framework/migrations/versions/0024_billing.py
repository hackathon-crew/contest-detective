"""Create billing_orders and billing_entitlements tables for Alipay AI Pay."""

from alembic import op
import sqlalchemy as sa

revision = '0024_billing'
down_revision = '0023_campaign_visits'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'billing_orders',
        sa.Column('out_trade_no', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Uuid(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('channel', sa.String(32), nullable=False),
        sa.Column('sku_code', sa.String(64), nullable=False),
        sa.Column('subject', sa.String(128), nullable=False),
        sa.Column('amount_cents', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(8), nullable=False, server_default='CNY'),
        sa.Column('status', sa.String(32), nullable=False, server_default='pending'),
        sa.Column('alipay_trade_no', sa.String(64), nullable=True),
        sa.Column('prepay_id', sa.String(128), nullable=True),
        sa.Column('fulfilled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_billing_orders_user_id', 'billing_orders', ['user_id'])
    op.create_index('ix_billing_orders_status', 'billing_orders', ['status'])
    op.create_index('ix_billing_orders_alipay_trade_no', 'billing_orders', ['alipay_trade_no'])

    op.create_table(
        'billing_entitlements',
        sa.Column('user_id', sa.Uuid(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('credits_balance', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('pro_unlocked', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table('billing_entitlements')
    op.drop_index('ix_billing_orders_alipay_trade_no', table_name='billing_orders')
    op.drop_index('ix_billing_orders_status', table_name='billing_orders')
    op.drop_index('ix_billing_orders_user_id', table_name='billing_orders')
    op.drop_table('billing_orders')
