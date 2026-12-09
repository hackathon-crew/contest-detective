"""支付宝 AI 付 HTTP 路由（Vibe Pay 网页收款 + Machine Pay HTTP 402 按量付费）。"""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from contest_detective.contest import service as contests
from contest_detective.contest.schemas import ContestQuery, ContestSummary
from contest_detective.framework.db import get_session
from contest_detective.framework.exceptions import BizException
from contest_detective.framework.result import Response
from contest_detective.system.auth.service import current as current_user_id, require_user
from contest_detective.system.billing import service as billing
from contest_detective.system.billing.ports import PaymentGateway
from contest_detective.system.billing.schemas import (
    A402ContestMatch,
    A402VerifyRequest,
    A402VerifyResponse,
    BillingCatalogResponse,
    BillingOrderView,
    CreateOrderRequest,
    CreateOrderResponse,
    OrderRefundRequest,
)
from contest_detective.system.user.models import User

router = APIRouter()


def get_billing_client() -> PaymentGateway | None:
    """依赖注入入口；测试可 override 为桩客户端。"""
    return None


@router.get('/billing/catalog', response_model=Response[BillingCatalogResponse])
async def billing_catalog(
    user_id: str | None = Depends(current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, uuid.UUID(user_id)) if user_id else None
    return Response.success(billing.get_catalog(session, user))


@router.post('/billing/orders', response_model=Response[CreateOrderResponse])
def create_billing_order(
    body: CreateOrderRequest,
    user_id: str = Depends(require_user),
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    order = billing.create_web_order(
        session,
        user_id,
        body.sku_code,
        return_path=body.return_path,
        client=client,
    )
    return Response.success(order)


@router.get('/billing/orders', response_model=Response[list[BillingOrderView]])
def list_billing_orders(
    limit: int = Query(default=20, ge=1, le=50),
    user_id: str = Depends(require_user),
    session: Session = Depends(get_session),
):
    return Response.success(billing.list_user_orders(session, user_id, limit=limit))


@router.get('/billing/orders/{out_trade_no}', response_model=Response[BillingOrderView])
def get_billing_order(
    out_trade_no: str,
    user_id: str = Depends(require_user),
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    order = billing.get_and_sync_order(session, user_id, out_trade_no, client=client)
    return Response.success(order)


@router.post('/billing/orders/{out_trade_no}/close', response_model=Response[BillingOrderView])
def close_billing_order(
    out_trade_no: str,
    user_id: str = Depends(require_user),
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    order = billing.close_user_order(session, user_id, out_trade_no, client=client)
    return Response.success(order)


@router.post('/billing/orders/{out_trade_no}/refund', response_model=Response[BillingOrderView])
def refund_billing_order(
    out_trade_no: str,
    body: OrderRefundRequest,
    user_id: str = Depends(require_user),
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    order = billing.refund_user_order(
        session,
        user_id,
        out_trade_no,
        refund_reason=body.refund_reason,
        client=client,
    )
    return Response.success(order)


@router.post('/billing/alipay/notify', response_class=PlainTextResponse, include_in_schema=False)
async def alipay_notify(
    request: Request,
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    form = await request.form()
    payload = {str(key): str(value) for key, value in form.multi_items()}
    ok = billing.handle_alipay_notify(session, payload, client=client)
    return PlainTextResponse('success' if ok else 'failure', status_code=200)


def _to_a402_match(item: ContestSummary) -> A402ContestMatch:
    def _field_val(key: str) -> str | None:
        fv = item.fields.get(key)  # type: ignore[arg-type]
        return fv.value if fv and fv.value else None

    organizer = _field_val('organizer')
    deadline = (
        _field_val('submission_deadline')
        or _field_val('registration_deadline')
        or _field_val('deadline_unspecified')
        or _field_val('end_at')
    )
    url = _field_val('registration_url')
    if not url:
        for fv in item.fields.values():
            if fv.sources:
                url = fv.sources[0].url
                break
    return A402ContestMatch(
        id=item.id,
        name=item.name,
        organizer=organizer,
        deadline=deadline,
        url=url,
    )


@router.post(
    '/a402/verify-contest',
    response_model=Response[A402VerifyResponse],
    responses={402: {'description': 'Payment Required; amtPaymentLink header carries amt_pre_pay_id'}},
)
def a402_verify_contest(
    body: A402VerifyRequest,
    payment_proof: str | None = Header(default=None, alias='Payment-Proof'),
    session: Session = Depends(get_session),
    client=Depends(get_billing_client),
):
    if not payment_proof:
        out_trade_no, prepay_id = billing.create_a402_challenge(
            session,
            memo=f'Inkpaw A402: {body.question[:80]}',
            client=client,
        )
        return JSONResponse(
            status_code=402,
            headers={'amtPaymentLink': prepay_id},
            content=Response.fail(
                '需要通过支付宝 AI 按量付费完成结算后再获取赛事核实结果。',
                code=402,
                data={'out_trade_no': out_trade_no, 'amtPaymentLink': prepay_id},
            ).model_dump(mode='json'),
        )

    try:
        out_trade_no, trade_no = billing.verify_a402_proof(session, payment_proof, client=client)
    except BizException as exc:
        if exc.code == 402:
            return JSONResponse(
                status_code=402,
                content=Response.fail(exc.message, code=402).model_dump(mode='json'),
            )
        raise

    matches: list[A402ContestMatch] = []
    if body.contest_id:
        detail = contests.get(session, body.contest_id)
        if detail is not None:
            matches.append(_to_a402_match(detail))
    else:
        items, _ = contests.query(session, ContestQuery(keyword=body.question[:64], page=1, page_size=5))
        matches = [_to_a402_match(item) for item in items]

    return Response.success(
        A402VerifyResponse(
            out_trade_no=out_trade_no,
            trade_no=trade_no,
            question=body.question,
            matched_count=len(matches),
            matches=matches,
        )
    )
