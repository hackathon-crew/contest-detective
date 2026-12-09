"""支付接口的 Pydantic 契约。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


def cents_to_yuan(amount_cents: int) -> str:
    return f'{amount_cents / 100:.2f}'


class BillingSku(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default='', max_length=240)
    amount_cents: int = Field(ge=1, le=100_000_000)
    credits: int = Field(default=0, ge=0)
    unlocks_pro: bool = False

    @property
    def amount_yuan(self) -> str:
        return cents_to_yuan(self.amount_cents)


class BillingSkuView(BaseModel):
    code: str
    name: str
    description: str
    amount_cents: int
    amount_yuan: str
    credits: int
    unlocks_pro: bool


class BillingEntitlementView(BaseModel):
    credits_balance: int
    pro_unlocked: bool
    unlimited_chat: bool


class BillingCatalogResponse(BaseModel):
    configured: bool
    gateway_mode: Literal['sandbox', 'production']
    a402_price_yuan: str
    skus: list[BillingSkuView]
    entitlement: BillingEntitlementView | None = None


class CreateOrderRequest(BaseModel):
    sku_code: str = Field(min_length=1, max_length=64)
    return_path: str = Field(default='/payment/return', max_length=256)


class CreateOrderResponse(BaseModel):
    out_trade_no: str
    sku_code: str
    subject: str
    amount_cents: int
    amount_yuan: str
    status: Literal['pending', 'paid', 'closed', 'refunded']
    gateway_mode: Literal['sandbox', 'production']
    pay_form_html: str
    pay_url: str


class BillingOrderView(BaseModel):
    out_trade_no: str
    channel: Literal['vibe_webpay', 'machine_a402']
    sku_code: str
    subject: str
    amount_cents: int
    amount_yuan: str
    currency: str
    status: Literal['pending', 'paid', 'closed', 'refunded']
    alipay_trade_no: str | None = None
    fulfilled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OrderRefundRequest(BaseModel):
    refund_reason: str = Field(default='用户申请退款', min_length=1, max_length=128)


class A402VerifyRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    contest_id: str | None = Field(default=None, max_length=128)


class A402ContestMatch(BaseModel):
    id: str
    name: str
    organizer: str | None = None
    deadline: str | None = None
    url: str | None = None


class A402VerifyResponse(BaseModel):
    out_trade_no: str | None = None
    trade_no: str
    question: str
    matched_count: int
    matches: list[A402ContestMatch]
