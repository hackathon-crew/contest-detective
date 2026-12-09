"""支付网关端口协议：解耦领域编排与具体外部收单实现。"""

from collections.abc import Mapping
from typing import Any, Protocol


class PaymentGateway(Protocol):
    def build_page_pay(
        self,
        *,
        out_trade_no: str,
        total_amount: str,
        subject: str,
        return_url: str | None = None,
        notify_url: str | None = None,
    ) -> tuple[str, str]: ...

    def verify_notify(self, params: Mapping[str, str]) -> bool: ...

    def query_trade(self, out_trade_no: str) -> dict[str, Any]: ...

    def close_trade(self, out_trade_no: str) -> dict[str, Any]: ...

    def refund_trade(
        self,
        *,
        out_trade_no: str,
        refund_amount: str,
        refund_reason: str,
        out_request_no: str,
    ) -> dict[str, Any]: ...

    def query_refund(self, *, out_trade_no: str, out_request_no: str) -> dict[str, Any]: ...

    def a402_precreate(
        self,
        *,
        out_trade_no: str,
        service_id: str,
        goods_name: str,
        amount: str,
        pay_before: str,
        memo: str = '',
    ) -> dict[str, Any]: ...

    def a402_verify(
        self,
        *,
        payment_proof: str,
        trade_no: str,
        client_session: str,
    ) -> dict[str, Any]: ...
