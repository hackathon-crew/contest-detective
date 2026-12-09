"""支付业务编排：下单、幂等发货、主动查单、异步通知、退款关单及 HTTP 402 按量计费。"""

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from contest_detective.framework.db import lock_for_write
from contest_detective.framework.exceptions import BizException
from contest_detective.system.user.models import User

from .alipay import AlipayClient, BEIJING_TZ, decode_payment_proof
from .config import BillingSettings, get_billing_settings
from .models import BillingEntitlement, BillingOrder
from .ports import PaymentGateway
from .schemas import (
    BillingCatalogResponse,
    BillingEntitlementView,
    BillingOrderView,
    BillingSku,
    BillingSkuView,
    CreateOrderResponse,
    cents_to_yuan,
)

PAID_TRADE_STATUSES = frozenset({'TRADE_SUCCESS', 'TRADE_FINISHED'})
A402_CHALLENGE_TTL_MINUTES = 15


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _generate_out_trade_no(prefix: str = 'ipw') -> str:
    # 支付宝 A402 预下单要求 out_trade_no 长度 <= 32 字符。
    stamp = _utcnow().strftime('%y%m%d%H%M%S')
    return f'{prefix}_{stamp}_{secrets.token_hex(6)}'


def _yuan_to_cents(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    cents = dec * 100
    if cents != int(cents) or cents < 0:
        return None
    return int(cents)


def _sku_map(settings: BillingSettings) -> dict[str, BillingSku]:
    return {sku.code: sku for sku in settings.resolve_catalog()}


def _gateway(settings: BillingSettings, client: PaymentGateway | None) -> PaymentGateway:
    return client if client is not None else AlipayClient(settings)


def _to_order_view(order: BillingOrder) -> BillingOrderView:
    return BillingOrderView(
        out_trade_no=order.out_trade_no,
        channel=order.channel,  # type: ignore[arg-type]
        sku_code=order.sku_code,
        subject=order.subject,
        amount_cents=order.amount_cents,
        amount_yuan=cents_to_yuan(order.amount_cents),
        currency=order.currency,
        status=order.status,  # type: ignore[arg-type]
        alipay_trade_no=order.alipay_trade_no,
        fulfilled_at=order.fulfilled_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def get_entitlement_view(session: Session, user: User) -> BillingEntitlementView:
    row = session.get(BillingEntitlement, user.id)
    credits = row.credits_balance if row is not None else 0
    pro = bool(row.pro_unlocked) if row is not None else False
    return BillingEntitlementView(
        credits_balance=credits,
        pro_unlocked=pro,
        unlimited_chat=bool(user.unlimited_chat or pro),
    )


def consume_chat_access_if_limited(session: Session, user: User, *, is_unlimited: bool) -> bool:
    """在账号受限于提问频率时校验或扣减付费权益，返回是否免限流放行。"""
    if is_unlimited:
        return True
    row = session.get(BillingEntitlement, user.id)
    if row is None:
        return False
    if row.pro_unlocked:
        return True
    if row.credits_balance <= 0:
        return False
    row.credits_balance -= 1
    row.updated_at = _utcnow()
    session.commit()
    return True


def get_catalog(
    session: Session,
    user: User | None = None,
    *,
    settings: BillingSettings | None = None,
) -> BillingCatalogResponse:
    cfg = settings or get_billing_settings()
    skus = [
        BillingSkuView(
            code=sku.code,
            name=sku.name,
            description=sku.description,
            amount_cents=sku.amount_cents,
            amount_yuan=sku.amount_yuan,
            credits=sku.credits,
            unlocks_pro=sku.unlocks_pro,
        )
        for sku in cfg.resolve_catalog()
    ]
    return BillingCatalogResponse(
        configured=cfg.is_configured,
        gateway_mode=cfg.gateway_mode,  # type: ignore[arg-type]
        a402_price_yuan=cents_to_yuan(cfg.a402_price_cents),
        skus=skus,
        entitlement=get_entitlement_view(session, user) if user is not None else None,
    )


def _resolve_return_url(settings: BillingSettings, return_path: str, out_trade_no: str) -> str:
    clean_path = return_path.strip() if return_path.strip().startswith('/') else '/payment/return'
    base = settings.public_base_url.rstrip('/')
    sep = '&' if '?' in clean_path else '?'
    return f'{base}{clean_path}{sep}out_trade_no={out_trade_no}'


def create_web_order(
    session: Session,
    user_id: str,
    sku_code: str,
    *,
    return_path: str = '/payment/return',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> CreateOrderResponse:
    cfg = settings or get_billing_settings()
    sku = _sku_map(cfg).get(sku_code)
    if sku is None:
        raise BizException('所选商品不存在，请重新选择档位。', code=404)

    gateway = _gateway(cfg, client)
    out_trade_no = _generate_out_trade_no('ipw')
    return_url = _resolve_return_url(cfg, return_path, out_trade_no)
    pay_form_html, pay_url = gateway.build_page_pay(
        out_trade_no=out_trade_no,
        total_amount=sku.amount_yuan,
        subject=f'Inkpaw · {sku.name}',
        return_url=return_url,
    )

    now = _utcnow()
    order = BillingOrder(
        out_trade_no=out_trade_no,
        user_id=uuid.UUID(user_id),
        channel='vibe_webpay',
        sku_code=sku.code,
        subject=f'Inkpaw · {sku.name}',
        amount_cents=sku.amount_cents,
        currency='CNY',
        status='pending',
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    session.commit()

    return CreateOrderResponse(
        out_trade_no=order.out_trade_no,
        sku_code=order.sku_code,
        subject=order.subject,
        amount_cents=order.amount_cents,
        amount_yuan=cents_to_yuan(order.amount_cents),
        status='pending',
        gateway_mode=cfg.gateway_mode,  # type: ignore[arg-type]
        pay_form_html=pay_form_html,
        pay_url=pay_url,
    )


def fulfill_order(
    session: Session,
    out_trade_no: str,
    *,
    alipay_trade_no: str,
    paid_amount_cents: int,
    settings: BillingSettings | None = None,
) -> BillingOrder:
    """幂等发货：核对金额、串行化加锁、只发放一次权益。"""
    cfg = settings or get_billing_settings()
    if session.in_transaction():
        session.commit()
    lock_for_write(session, BillingOrder)
    order = session.get(BillingOrder, out_trade_no)
    if order is None:
        session.rollback()
        raise BizException('订单不存在。', code=404)
    if order.amount_cents != paid_amount_cents:
        session.rollback()
        raise BizException('实付金额与订单金额不一致，拒绝发货。', code=400)
    if order.fulfilled_at is not None:
        session.commit()
        return order

    now = _utcnow()
    order.status = 'paid'
    order.alipay_trade_no = alipay_trade_no or order.alipay_trade_no
    order.fulfilled_at = now
    order.updated_at = now

    if order.user_id is not None and order.channel == 'vibe_webpay':
        sku = _sku_map(cfg).get(order.sku_code)
        entitlement = session.get(BillingEntitlement, order.user_id)
        if entitlement is None:
            entitlement = BillingEntitlement(
                user_id=order.user_id,
                credits_balance=0,
                pro_unlocked=False,
                updated_at=now,
            )
            session.add(entitlement)
        if sku is not None:
            if sku.credits > 0:
                entitlement.credits_balance += sku.credits
            if sku.unlocks_pro:
                entitlement.pro_unlocked = True
                user = session.get(User, order.user_id)
                if user is not None:
                    user.unlimited_chat = True
        entitlement.updated_at = now

    session.commit()
    return order


def handle_alipay_notify(
    session: Session,
    form_data: Mapping[str, str],
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> bool:
    """验签并处理支付宝异步通知；仅全部校验通过时返回 True（路由回复 'success'）。"""
    cfg = settings or get_billing_settings()
    gateway = _gateway(cfg, client)
    if not gateway.verify_notify(form_data):
        return False

    if cfg.app_id.strip() and form_data.get('app_id', '').strip() != cfg.app_id.strip():
        return False

    out_trade_no = form_data.get('out_trade_no', '').strip()
    trade_no = form_data.get('trade_no', '').strip()
    trade_status = form_data.get('trade_status', '').strip()
    paid_cents = _yuan_to_cents(form_data.get('total_amount'))
    if not out_trade_no or paid_cents is None:
        return False

    order = session.get(BillingOrder, out_trade_no)
    if order is None or order.amount_cents != paid_cents:
        return False

    if trade_status in PAID_TRADE_STATUSES:
        fulfill_order(
            session,
            out_trade_no,
            alipay_trade_no=trade_no,
            paid_amount_cents=paid_cents,
            settings=cfg,
        )
        return True

    if trade_status == 'TRADE_CLOSED' and order.status == 'pending':
        order.status = 'closed'
        order.updated_at = _utcnow()
        session.commit()
        return True

    return True


def list_user_orders(session: Session, user_id: str, *, limit: int = 20) -> list[BillingOrderView]:
    uid = uuid.UUID(user_id)
    stmt = (
        select(BillingOrder)
        .where(BillingOrder.user_id == uid)
        .order_by(BillingOrder.created_at.desc())
        .limit(limit)
    )
    rows = session.scalars(stmt).all()
    return [_to_order_view(row) for row in rows]


def get_and_sync_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    cfg = settings or get_billing_settings()
    uid = uuid.UUID(user_id)
    order = session.get(BillingOrder, out_trade_no)
    if order is None or order.user_id != uid:
        raise BizException('订单不存在或无权查看。', code=404)

    if order.status == 'pending' and (client is not None or cfg.is_configured):
        gateway = _gateway(cfg, client)
        result = gateway.query_trade(out_trade_no)
        if result.get('code') == '10000':
            trade_status = str(result.get('trade_status') or '')
            paid_cents = _yuan_to_cents(result.get('total_amount'))
            trade_no = str(result.get('trade_no') or '')
            if trade_status in PAID_TRADE_STATUSES and paid_cents == order.amount_cents:
                order = fulfill_order(
                    session,
                    out_trade_no,
                    alipay_trade_no=trade_no,
                    paid_amount_cents=paid_cents,
                    settings=cfg,
                )
            elif trade_status == 'TRADE_CLOSED':
                order.status = 'closed'
                order.updated_at = _utcnow()
                session.commit()

    return _to_order_view(order)


def close_user_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    cfg = settings or get_billing_settings()
    uid = uuid.UUID(user_id)
    order = session.get(BillingOrder, out_trade_no)
    if order is None or order.user_id != uid:
        raise BizException('订单不存在或无权操作。', code=404)
    if order.status != 'pending':
        raise BizException('仅待支付订单可以关闭。', code=409)

    if client is not None or cfg.is_configured:
        gateway = _gateway(cfg, client)
        result = gateway.close_trade(out_trade_no)
        sub_code = str(result.get('sub_code') or '')
        if result.get('code') != '10000' and sub_code != 'ACQ.TRADE_NOT_EXIST':
            raise BizException(str(result.get('sub_msg') or '支付宝关单失败。'), code=502)

    order.status = 'closed'
    order.updated_at = _utcnow()
    session.commit()
    return _to_order_view(order)


def refund_user_order(
    session: Session,
    user_id: str,
    out_trade_no: str,
    *,
    refund_reason: str = '用户申请退款',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> BillingOrderView:
    cfg = settings or get_billing_settings()
    uid = uuid.UUID(user_id)
    order = session.get(BillingOrder, out_trade_no)
    if order is None or order.user_id != uid:
        raise BizException('订单不存在或无权操作。', code=404)
    if order.status != 'paid':
        raise BizException('仅已支付订单支持退款。', code=409)

    gateway = _gateway(cfg, client)
    result = gateway.refund_trade(
        out_trade_no=order.out_trade_no,
        refund_amount=cents_to_yuan(order.amount_cents),
        refund_reason=refund_reason,
        out_request_no=f'rf_{order.out_trade_no}',
    )
    if result.get('code') != '10000':
        raise BizException(str(result.get('sub_msg') or '支付宝退款失败。'), code=502)

    order.status = 'refunded'
    order.updated_at = _utcnow()
    session.commit()
    return _to_order_view(order)


def create_a402_challenge(
    session: Session,
    *,
    memo: str = '',
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> tuple[str, str]:
    """为 Machine Pay HTTP 402 请求生成预下单号 amt_pre_pay_id。"""
    cfg = settings or get_billing_settings()
    gateway = _gateway(cfg.for_a402(), client)
    out_trade_no = _generate_out_trade_no('a402')
    # 支付宝 A402 预下单要求 pay_before 为 ISO 8601 格式（带时区偏移）。
    pay_before = (datetime.now(BEIJING_TZ) + timedelta(minutes=A402_CHALLENGE_TTL_MINUTES)).strftime(
        '%Y-%m-%dT%H:%M:%S+08:00'
    )
    result = gateway.a402_precreate(
        out_trade_no=out_trade_no,
        service_id=cfg.a402_service_id,
        goods_name=cfg.a402_goods_name,
        amount=cents_to_yuan(cfg.a402_price_cents),
        pay_before=pay_before,
        memo=memo,
    )
    prepay_id = str(result.get('amt_pre_pay_id') or '').strip()
    if result.get('code') != '10000' or not prepay_id:
        raise BizException(str(result.get('sub_msg') or '支付宝按量付费预下单失败。'), code=502)

    now = _utcnow()
    order = BillingOrder(
        out_trade_no=out_trade_no,
        user_id=None,
        channel='machine_a402',
        sku_code='a402_verify_contest',
        subject=cfg.a402_goods_name,
        amount_cents=cfg.a402_price_cents,
        currency='CNY',
        status='pending',
        prepay_id=prepay_id,
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    session.commit()
    return out_trade_no, prepay_id


def verify_a402_proof(
    session: Session,
    raw_proof_header: str,
    *,
    settings: BillingSettings | None = None,
    client: PaymentGateway | None = None,
) -> tuple[str | None, str]:
    """校验 HTTP 402 请求携带的 Payment-Proof，返回 (out_trade_no, trade_no)。"""
    cfg = settings or get_billing_settings()
    parsed = decode_payment_proof(raw_proof_header)
    gateway = _gateway(cfg.for_a402(), client)
    result = gateway.a402_verify(
        payment_proof=parsed['payment_proof'],
        trade_no=parsed['trade_no'],
        client_session=parsed['client_session'],
    )
    active = result.get('active')
    is_valid = result.get('code') == '10000' and (active is True or str(active).lower() == 'true')
    if not is_valid:
        raise BizException('支付凭证无效或已过期，请重新支付。', code=402)

    out_trade_no = str(result.get('out_trade_no') or '').strip() or None
    trade_no = str(result.get('trade_no') or parsed['trade_no']).strip()
    if out_trade_no:
        order = session.get(BillingOrder, out_trade_no)
        if order is not None and order.fulfilled_at is None:
            fulfill_order(
                session,
                out_trade_no,
                alipay_trade_no=trade_no,
                paid_amount_cents=order.amount_cents,
                settings=cfg,
            )
    return out_trade_no, trade_no
