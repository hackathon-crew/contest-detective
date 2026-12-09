"""支付宝 OpenAPI RSA2 客户端（基于 cryptography 与 httpx）。

同时覆盖 Vibe Pay 网页收单（alipay.trade.*）与 Machine Pay 按量付费（alipay.aipay.agent.payment.*）。
"""

import base64
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from html import escape
import json
from typing import Any
from urllib.parse import urlencode

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
import httpx

from contest_detective.framework.exceptions import BizException

from .config import BillingSettings

BEIJING_TZ = timezone(timedelta(hours=8))
PRODUCT_CODE_WEB = 'FAST_INSTANT_TRADE_PAY'


def _normalize_pem(raw: str, *, label: str) -> bytes:
    cleaned = raw.strip().replace('\\n', '\n')
    if cleaned.startswith('-----BEGIN '):
        return cleaned.encode('utf-8')
    body = ''.join(cleaned.split())
    lines = [body[i:i + 64] for i in range(0, len(body), 64)]
    return (f'-----BEGIN {label}-----\n' + '\n'.join(lines) + f'\n-----END {label}-----\n').encode('utf-8')


def load_private_key(raw: str) -> rsa.RSAPrivateKey:
    cleaned = raw.strip().replace('\\n', '\n')
    candidates = [cleaned.encode('utf-8')] if cleaned.startswith('-----BEGIN ') else [
        _normalize_pem(cleaned, label='PRIVATE KEY'),
        _normalize_pem(cleaned, label='RSA PRIVATE KEY'),
    ]
    last_error: Exception | None = None
    for pem in candidates:
        try:
            key = serialization.load_pem_private_key(pem, password=None)
            if isinstance(key, rsa.RSAPrivateKey):
                return key
        except (ValueError, TypeError) as exc:
            last_error = exc
    raise BizException('支付宝应用私钥格式无效，请检查 RSA2 私钥配置。', code=500) from last_error


def load_public_key(raw: str) -> rsa.RSAPublicKey:
    cleaned = raw.strip().replace('\\n', '\n')
    candidates = [cleaned.encode('utf-8')] if cleaned.startswith('-----BEGIN ') else [
        _normalize_pem(cleaned, label='PUBLIC KEY'),
        _normalize_pem(cleaned, label='RSA PUBLIC KEY'),
    ]
    last_error: Exception | None = None
    for pem in candidates:
        try:
            key = serialization.load_pem_public_key(pem)
            if isinstance(key, rsa.RSAPublicKey):
                return key
        except (ValueError, TypeError) as exc:
            last_error = exc
    raise BizException('支付宝公钥格式无效，请检查配置。', code=500) from last_error


def build_sign_content(params: Mapping[str, Any], *, exclude_sign_type: bool = False) -> str:
    excluded = {'sign', 'sign_type'} if exclude_sign_type else {'sign'}
    items: list[str] = []
    for key in sorted(params.keys()):
        if key in excluded:
            continue
        value = params[key]
        if value is None or value == '':
            continue
        items.append(f'{key}={value}')
    return '&'.join(items)


def sign_rsa2(content: str, private_key: rsa.RSAPrivateKey) -> str:
    signature = private_key.sign(
        content.encode('utf-8'),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode('ascii')


def verify_rsa2(content: str, signature_b64: str, public_key: rsa.RSAPublicKey) -> bool:
    if not signature_b64:
        return False
    try:
        signature = base64.b64decode(signature_b64, validate=True)
    except ValueError:
        return False
    try:
        public_key.verify(
            signature,
            content.encode('utf-8'),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except InvalidSignature:
        return False


def decode_payment_proof(raw_header: str) -> dict[str, str]:
    token = raw_header.strip()
    if not token:
        raise BizException('缺少 Payment-Proof 支付凭证。', code=402)
    padded = token + '=' * (-len(token) % 4)
    try:
        decoded = base64.b64decode(padded).decode('utf-8')
        payload = json.loads(decoded)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BizException('Payment-Proof 格式无效，无法解析支付凭证。', code=402) from exc
    if not isinstance(payload, dict):
        raise BizException('Payment-Proof 结构无效。', code=402)
    protocol = payload.get('protocol') if isinstance(payload.get('protocol'), dict) else payload
    method = payload.get('method') if isinstance(payload.get('method'), dict) else payload
    payment_proof = str(protocol.get('payment_proof') or '').strip()
    trade_no = str(protocol.get('trade_no') or '').strip()
    client_session = str(method.get('client_session') or '').strip()
    if not (payment_proof and trade_no and client_session):
        raise BizException('Payment-Proof 缺少 payment_proof、trade_no 或 client_session。', code=402)
    return {
        'payment_proof': payment_proof,
        'trade_no': trade_no,
        'client_session': client_session,
    }


class AlipayClient:
    """标准支付宝 OpenAPI 客户端，可传入自定义 httpx.Client 便于单测。"""

    def __init__(self, settings: BillingSettings, *, http_client: httpx.Client | None = None):
        self.settings = settings
        self._http = http_client

    def _require_configured(self) -> tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
        if not self.settings.is_configured:
            raise BizException('支付宝收款凭证尚未配置，请先在环境变量填入 APP_ID 与密钥。', code=503)
        return load_private_key(self.settings.private_key), load_public_key(self.settings.alipay_public_key)

    def _signed_params(
        self,
        method: str,
        biz_content: dict[str, Any],
        *,
        return_url: str | None = None,
        notify_url: str | None = None,
    ) -> dict[str, str]:
        private_key, _ = self._require_configured()
        params: dict[str, str] = {
            'app_id': self.settings.app_id.strip(),
            'method': method,
            'format': 'JSON',
            'charset': 'utf-8',
            'sign_type': 'RSA2',
            'timestamp': datetime.now(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S'),
            'version': '1.0',
            'biz_content': json.dumps(biz_content, ensure_ascii=False, separators=(',', ':')),
        }
        if return_url:
            params['return_url'] = return_url
        if notify_url:
            params['notify_url'] = notify_url
        params['sign'] = sign_rsa2(build_sign_content(params), private_key)
        return params

    def build_page_pay(
        self,
        *,
        out_trade_no: str,
        total_amount: str,
        subject: str,
        return_url: str | None = None,
        notify_url: str | None = None,
    ) -> tuple[str, str]:
        params = self._signed_params(
            'alipay.trade.page.pay',
            {
                'out_trade_no': out_trade_no,
                'total_amount': total_amount,
                'subject': subject,
                'product_code': PRODUCT_CODE_WEB,
            },
            return_url=return_url,
            notify_url=notify_url or (self.settings.notify_url.strip() or None),
        )
        gateway = self.settings.gateway_url.strip()
        sep = '&' if '?' in gateway else '?'
        form_action = f'{gateway}{sep}charset=utf-8'
        inputs = '\n'.join(
            f'<input type="hidden" name="{escape(k, quote=True)}" value="{escape(v, quote=True)}" />'
            for k, v in params.items()
        )
        form_html = (
            f'<form id="alipay_submit" name="alipay_submit" action="{escape(form_action, quote=True)}" method="POST">\n'
            f'{inputs}\n'
            '<input type="submit" value="前往支付宝付款" style="display:none;" />\n'
            '</form>\n'
            '<script>document.forms["alipay_submit"].submit();</script>'
        )
        pay_url = f'{gateway}{sep}{urlencode(params)}'
        return form_html, pay_url

    def verify_notify(self, params: Mapping[str, str]) -> bool:
        if not self.settings.alipay_public_key.strip():
            return False
        signature = params.get('sign', '')
        sign_type = params.get('sign_type', 'RSA2')
        if sign_type and sign_type.upper() != 'RSA2':
            return False
        public_key = load_public_key(self.settings.alipay_public_key)
        content = build_sign_content(params, exclude_sign_type=True)
        return verify_rsa2(content, signature, public_key)

    def _call_gateway(self, method: str, biz_content: dict[str, Any]) -> dict[str, Any]:
        params = self._signed_params(method, biz_content)
        gateway = self.settings.gateway_url.strip()
        sep = '&' if '?' in gateway else '?'
        url = f'{gateway}{sep}charset=utf-8'
        try:
            if self._http is not None:
                response = self._http.post(url, data=params, timeout=self.settings.request_timeout_seconds)
            else:
                response = httpx.post(url, data=params, timeout=self.settings.request_timeout_seconds)
            response.raise_for_status()
            raw = response.content
            try:
                text = raw.decode('utf-8')
            except UnicodeDecodeError:
                text = raw.decode('gb18030')
            payload = json.loads(text)
        except (httpx.HTTPError, ValueError) as exc:
            raise BizException('请求支付宝网关失败，请稍后重新查询订单状态。', code=502) from exc

        node_key = method.replace('.', '_') + '_response'
        node = payload.get(node_key)
        if not isinstance(node, dict):
            raise BizException('支付宝返回结构异常，缺少响应节点。', code=502)
        return node

    def query_trade(self, out_trade_no: str) -> dict[str, Any]:
        return self._call_gateway('alipay.trade.query', {'out_trade_no': out_trade_no})

    def close_trade(self, out_trade_no: str) -> dict[str, Any]:
        return self._call_gateway('alipay.trade.close', {'out_trade_no': out_trade_no})

    def refund_trade(
        self,
        *,
        out_trade_no: str,
        refund_amount: str,
        refund_reason: str,
        out_request_no: str,
    ) -> dict[str, Any]:
        return self._call_gateway(
            'alipay.trade.refund',
            {
                'out_trade_no': out_trade_no,
                'refund_amount': refund_amount,
                'refund_reason': refund_reason,
                'out_request_no': out_request_no,
            },
        )

    def query_refund(self, *, out_trade_no: str, out_request_no: str) -> dict[str, Any]:
        return self._call_gateway(
            'alipay.trade.fastpay.refund.query',
            {
                'out_trade_no': out_trade_no,
                'out_request_no': out_request_no,
            },
        )

    def a402_precreate(
        self,
        *,
        out_trade_no: str,
        service_id: str,
        goods_name: str,
        amount: str,
        pay_before: str,
        memo: str = '',
    ) -> dict[str, Any]:
        biz: dict[str, Any] = {
            'out_trade_no': out_trade_no[:32],
            'service_id': service_id,
            'goods_name': goods_name[:32],
            'amount': amount,
            'pay_before': pay_before,
            'currency': 'CNY',
        }
        if memo:
            biz['memo'] = memo[:32]
        return self._call_gateway('alipay.aipay.agent.payment.precreate', biz)

    def a402_verify(self, *, payment_proof: str, trade_no: str, client_session: str) -> dict[str, Any]:
        return self._call_gateway(
            'alipay.aipay.agent.payment.verify',
            {
                'payment_proof': payment_proof,
                'trade_no': trade_no,
                'client_session': client_session,
            },
        )
