"""支付宝 AI 付（Vibe Pay 网页收款 + Machine Pay HTTP 402）契约测试。"""

import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import pytest

from contest_detective.bootstrap.api.billing import get_billing_client
from contest_detective.system.billing import service as billing_service
from contest_detective.system.billing.alipay import AlipayClient, build_sign_content, sign_rsa2
from contest_detective.system.billing.config import BillingSettings
from contest_detective.system.billing.models import BillingEntitlement, BillingOrder


def _generate_rsa_pair() -> tuple[rsa.RSAPrivateKey, str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode('ascii')
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode('ascii')
    return private_key, priv_pem, pub_pem


@pytest.fixture
def alipay_fixture():
    app_priv, app_priv_pem, _ = _generate_rsa_pair()
    alipay_priv, _, alipay_pub_pem = _generate_rsa_pair()
    settings = BillingSettings(
        app_id='2026000000000001',
        private_key=app_priv_pem,
        alipay_public_key=alipay_pub_pem,
        gateway_url='https://openapi-sandbox.dl.alipaydev.com/gateway.do',
        public_base_url='https://inkpaw.example.com',
        notify_url='https://inkpaw.example.com/api/billing/alipay/notify',
        a402_service_id='svc_test_001',
        a402_price_cents=10,
    )
    return settings, app_priv, alipay_priv


def _make_stub_client(settings: BillingSettings, handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return AlipayClient(settings, http_client=http_client)


def test_webpay_order_and_idempotent_notify(authenticated_client, session_factory, alipay_fixture, monkeypatch):
    settings, _, alipay_priv = alipay_fixture
    monkeypatch.setattr('contest_detective.system.billing.service.get_billing_settings', lambda: settings)

    client = _make_stub_client(settings, lambda req: httpx.Response(200, json={}))
    authenticated_client.app.dependency_overrides[get_billing_client] = lambda: client
    try:
        catalog = authenticated_client.get('/billing/catalog').json()
        assert catalog['code'] == 200
        assert catalog['data']['configured'] is True
        assert len(catalog['data']['skus']) >= 2

        created = authenticated_client.post('/billing/orders', json={'sku_code': 'credits_pack_s'}).json()
        assert created['code'] == 200
        order_data = created['data']
        out_trade_no = order_data['out_trade_no']
        assert order_data['amount_cents'] == 99
        assert 'alipay.trade.page.pay' in order_data['pay_form_html']
        assert 'FAST_INSTANT_TRADE_PAY' in order_data['pay_form_html']

        # 构造真实 RSA2 签名的支付宝异步通知
        notify_payload = {
            'app_id': settings.app_id,
            'out_trade_no': out_trade_no,
            'trade_no': '2026120922001400000001',
            'trade_status': 'TRADE_SUCCESS',
            'total_amount': '0.99',
            'sign_type': 'RSA2',
        }
        notify_payload['sign'] = sign_rsa2(build_sign_content(notify_payload, exclude_sign_type=True), alipay_priv)

        # 金额被篡改时拒绝发货
        tampered = dict(notify_payload, total_amount='0.01')
        tampered['sign'] = sign_rsa2(build_sign_content(tampered, exclude_sign_type=True), alipay_priv)
        assert authenticated_client.post('/billing/alipay/notify', data=tampered).text == 'failure'

        # 伪造签名时拒绝发货
        forged = dict(notify_payload, sign='invalid-signature')
        assert authenticated_client.post('/billing/alipay/notify', data=forged).text == 'failure'

        # 合法通知连续送达两次，权益必须严格只发放一次（10 次）
        assert authenticated_client.post('/billing/alipay/notify', data=notify_payload).text == 'success'
        assert authenticated_client.post('/billing/alipay/notify', data=notify_payload).text == 'success'

        with session_factory() as session:
            order = session.get(BillingOrder, out_trade_no)
            assert order is not None
            assert order.status == 'paid'
            assert order.alipay_trade_no == '2026120922001400000001'
            assert order.fulfilled_at is not None
            entitlement = session.get(BillingEntitlement, order.user_id)
            assert entitlement is not None
            assert entitlement.credits_balance == 10
    finally:
        authenticated_client.app.dependency_overrides.pop(get_billing_client, None)


def test_active_query_fulfills_pro_and_supports_refund(authenticated_client, session_factory, alipay_fixture, monkeypatch):
    settings, _, _ = alipay_fixture
    monkeypatch.setattr('contest_detective.system.billing.service.get_billing_settings', lambda: settings)

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode('utf-8')
        if 'alipay.trade.query' in body:
            return httpx.Response(
                200,
                json={
                    'alipay_trade_query_response': {
                        'code': '10000',
                        'msg': 'Success',
                        'trade_no': '2026120922001400000002',
                        'trade_status': 'TRADE_SUCCESS',
                        'total_amount': '6.88',
                    }
                },
            )
        if 'alipay.trade.refund' in body:
            return httpx.Response(
                200,
                json={'alipay_trade_refund_response': {'code': '10000', 'msg': 'Success'}},
            )
        return httpx.Response(400, json={})

    client = _make_stub_client(settings, handler)
    authenticated_client.app.dependency_overrides[get_billing_client] = lambda: client
    try:
        created = authenticated_client.post('/billing/orders', json={'sku_code': 'pro_lifetime'}).json()
        out_trade_no = created['data']['out_trade_no']

        synced = authenticated_client.get(f'/billing/orders/{out_trade_no}').json()
        assert synced['code'] == 200
        assert synced['data']['status'] == 'paid'
        assert synced['data']['fulfilled_at'] is not None

        with session_factory() as session:
            order = session.get(BillingOrder, out_trade_no)
            entitlement = session.get(BillingEntitlement, order.user_id)
            assert entitlement is not None
            assert entitlement.pro_unlocked is True

        refunded = authenticated_client.post(
            f'/billing/orders/{out_trade_no}/refund',
            json={'refund_reason': '测试退款'},
        ).json()
        assert refunded['code'] == 200
        assert refunded['data']['status'] == 'refunded'
    finally:
        authenticated_client.app.dependency_overrides.pop(get_billing_client, None)


def test_a402_challenge_and_proof_verification(anonymous_client, alipay_fixture, monkeypatch):
    settings, _, _ = alipay_fixture
    monkeypatch.setattr('contest_detective.system.billing.service.get_billing_settings', lambda: settings)
    issued: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode('utf-8')
        if 'alipay.aipay.agent.payment.precreate' in body:
            return httpx.Response(
                200,
                json={
                    'alipay_aipay_agent_payment_precreate_response': {
                        'code': '10000',
                        'amt_pre_pay_id': 'amtpp_v1_test_001',
                    }
                },
            )
        if 'alipay.aipay.agent.payment.verify' in body:
            valid = 'proof_valid' in body
            return httpx.Response(
                200,
                json={
                    'alipay_aipay_agent_payment_verify_response': {
                        'code': '10000',
                        'active': valid,
                        'out_trade_no': issued.get('out_trade_no', ''),
                        'trade_no': '2026120922001400000099',
                    }
                },
            )
        return httpx.Response(400, json={})

    client = _make_stub_client(settings, handler)
    anonymous_client.app.dependency_overrides[get_billing_client] = lambda: client
    try:
        challenge = anonymous_client.post('/a402/verify-contest', json={'question': '挑战杯'})
        assert challenge.status_code == 402
        assert challenge.headers['amtPaymentLink'] == 'amtpp_v1_test_001'
        issued['out_trade_no'] = challenge.json()['data']['out_trade_no']

        bad_proof = base64.b64encode(
            json.dumps({
                'protocol': {'payment_proof': 'proof_bad', 'trade_no': 't1'},
                'method': {'client_session': 'sess_1'},
            }).encode('utf-8')
        ).decode('ascii')
        rejected = anonymous_client.post(
            '/a402/verify-contest',
            json={'question': '挑战杯'},
            headers={'Payment-Proof': bad_proof},
        )
        assert rejected.status_code == 402

        good_proof = base64.b64encode(
            json.dumps({
                'protocol': {'payment_proof': 'proof_valid', 'trade_no': '2026120922001400000099'},
                'method': {'client_session': 'sess_1'},
            }).encode('utf-8')
        ).decode('ascii')
        allowed = anonymous_client.post(
            '/a402/verify-contest',
            json={'question': '挑战杯'},
            headers={'Payment-Proof': good_proof},
        )
        assert allowed.status_code == 200
        payload = allowed.json()
        assert payload['code'] == 200
        assert payload['data']['trade_no'] == '2026120922001400000099'
    finally:
        anonymous_client.app.dependency_overrides.pop(get_billing_client, None)


def test_raw_base64_keys_and_gbk_gateway_response():
    _, app_priv_pem, _ = _generate_rsa_pair()
    _, _, alipay_pub_pem = _generate_rsa_pair()
    raw_priv = ''.join(line for line in app_priv_pem.splitlines() if not line.startswith('-----'))
    raw_pub = ''.join(line for line in alipay_pub_pem.splitlines() if not line.startswith('-----'))

    settings = BillingSettings(
        app_id='9021000174612900',
        private_key=raw_priv,
        alipay_public_key=raw_pub,
        gateway_url='https://openapi-sandbox.dl.alipaydev.com/gateway.do',
    )

    gbk_body = json.dumps(
        {
            'alipay_trade_query_response': {
                'code': '40004',
                'sub_code': 'ACQ.TRADE_NOT_EXIST',
                'sub_msg': '交易不存在',
            }
        },
        ensure_ascii=False,
    ).encode('gb18030')

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, content=gbk_body, headers={'content-type': 'text/plain;charset=GBK'})

    client = _make_stub_client(settings, handler)
    form_html, pay_url = client.build_page_pay(
        out_trade_no='ipw_raw_key_test',
        total_amount='0.99',
        subject='测试商品',
        return_url='http://127.0.0.1:5173/payment/return',
    )
    assert 'charset=utf-8' in form_html
    assert 'sign=' in pay_url

    result = client.query_trade('ipw_raw_key_test')
    assert result['sub_msg'] == '交易不存在'
    assert any('charset=utf-8' in u for u in seen_urls)


def test_out_trade_no_length_and_a402_credential_override():
    assert len(billing_service._generate_out_trade_no('ipw')) <= 32
    assert len(billing_service._generate_out_trade_no('a402')) <= 32

    base = BillingSettings(
        app_id='2021000000000001',
        private_key='base_priv',
        alipay_public_key='base_pub',
    )
    assert base.for_a402() is base

    split = BillingSettings(
        app_id='2021000000000001',
        private_key='base_priv',
        alipay_public_key='base_pub',
        a402_app_id='2021000000000002',
        a402_alipay_public_key='a402_pub',
    )
    a402_cfg = split.for_a402()
    assert a402_cfg.app_id == '2021000000000002'
    assert a402_cfg.private_key == 'base_priv'
    assert a402_cfg.alipay_public_key == 'a402_pub'

    captured_biz: dict[str, str] = {}

    def _capture_handler(request: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs

        form = parse_qs(request.content.decode('utf-8'))
        captured_biz.update(json.loads(form['biz_content'][0]))
        return httpx.Response(
            200,
            json={
                'alipay_aipay_agent_payment_precreate_response': {
                    'code': '10000',
                    'msg': 'Success',
                    'amt_pre_pay_id': 'amtpp_v1_test',
                }
            },
        )

    _, priv_pem, pub_pem = _generate_rsa_pair()
    client = AlipayClient(
        BillingSettings(app_id='2021000000000001', private_key=priv_pem, alipay_public_key=pub_pem),
        http_client=httpx.Client(transport=httpx.MockTransport(_capture_handler)),
    )
    client.a402_precreate(
        out_trade_no='x' * 40,
        service_id='API_TEST',
        goods_name='名' * 40,
        amount='0.10',
        pay_before='2026-12-09T22:30:00+08:00',
        memo='注' * 40,
    )
    assert len(captured_biz['out_trade_no']) == 32
    assert len(captured_biz['goods_name']) == 32
    assert len(captured_biz['memo']) == 32
    assert captured_biz['pay_before'].endswith('+08:00') and 'T' in captured_biz['pay_before']


def test_a402_match_extracts_from_contest_summary_fields():
    from contest_detective.bootstrap.api.billing import _to_a402_match
    from contest_detective.contest.schemas import ContestSummary, FieldValue, Source

    summary = ContestSummary(
        id='c_001',
        name='Alipay PAYATHON 2026',
        cover_url=None,
        status='ongoing',
        fields={
            'organizer': FieldValue(value='Alipay', level='official'),
            'submission_deadline': FieldValue(
                value='2026-12-09T23:59:59+08:00',
                level='official',
                sources=[
                    Source(
                        url='https://aipay.alipay.com/community/events/payathon-2026',
                        site='aipay.alipay.com',
                        title='PAYATHON 2026',
                        is_official=True,
                        value='2026-12-09T23:59:59+08:00',
                        excerpt='截止时间',
                    )
                ],
            ),
        },
    )
    match = _to_a402_match(summary)
    assert match.id == 'c_001'
    assert match.organizer == 'Alipay'
    assert match.deadline == '2026-12-09T23:59:59+08:00'
    assert match.url == 'https://aipay.alipay.com/community/events/payathon-2026'
