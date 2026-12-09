"""支付订单与用户权益数据模型。"""

from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from contest_detective.framework.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BillingOrder(Base):
    __tablename__ = 'billing_orders'

    out_trade_no: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    sku_code: Mapped[str] = mapped_column(String(64), nullable=False)
    subject: Mapped[str] = mapped_column(String(128), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default='CNY')
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='pending', index=True)
    alipay_trade_no: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    prepay_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class BillingEntitlement(Base):
    __tablename__ = 'billing_entitlements'

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey('users.id', ondelete='CASCADE'), primary_key=True
    )
    credits_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pro_unlocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
