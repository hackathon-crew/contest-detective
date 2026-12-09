"""支付领域服务骨架：定义编排接口契约，具体实现在后续任务中补齐。"""

from collections.abc import Mapping

from sqlalchemy.orm import Session

from contest_detective.system.user.models import User

from .config import BillingSettings
from .models import BillingOrder
from .ports import PaymentGateway
from .schemas import BillingCatalogResponse, BillingEntitlementView, BillingOrderView, CreateOrderResponse


def get_entitlement_view(session: Session, user: User) -> BillingEntitlementView:
    raise NotImplementedError


def consume_chat_access_if_limited(session: Session, user: User, *, is_unlimited: bool) -> bool:
    """在账号受限于提问频率时校验或扣减付费权益，返回是否免限流放行。"""
    raise NotImplementedError


def get_catalog(
    session: Session,
    user: User | None = None,
    *,
    settings: BillingSettings | None = None,
) -> BillingCatalogResponse:
    raise NotImplementedError


def create_web_order(
    session: Session,
    user_id: str,
    sku_code: str,
    *,
    return_path: str = '/payment/return',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> CreateOrderResponse:
    raise NotImplementedError


def fulfill_order(
    session: Session,
    out_trade_no: str,
    *,
    alipay_trade_no: str,
    paid_amount_cents: int,
    settings: BillingSettings | None = None,
) -> BillingOrder:
    raise NotImplementedError


def handle_alipay_notify(
    session: Session,
    form_data: Mapping[str, str],
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> bool:
    raise NotImplementedError


def list_user_orders(session: Session, user_id: str, *, limit: int = 20) -> list[BillingOrderView]:
    raise NotImplementedError


def get_and_sync_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    raise NotImplementedError


def close_user_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    raise NotImplementedError


def refund_user_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    refund_reason: str = '用户申请退款',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    raise NotImplementedError


def create_a402_challenge(
    session: Session,
    *,
    memo: str = '',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> tuple[str, str]:
    raise NotImplementedError


def verify_a402_proof(
    session: Session,
    raw_proof_header: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> tuple[str | None, str]:
    raise NotImplementedError
