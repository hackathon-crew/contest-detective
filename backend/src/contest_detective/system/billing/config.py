"""支付与商业化配置。

所有支付宝密钥仅从环境变量读取，不进入代码仓库；同时兼容仓库 ``DETECTIVE_ALIPAY_*``
前缀以及支付宝 AI 付控制台默认导出的 ``AIPAY_*`` 变量名。
"""

from functools import lru_cache
import json

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .schemas import BillingSku

SANDBOX_GATEWAY_URL = 'https://openapi-sandbox.dl.alipaydev.com/gateway.do'
PROD_GATEWAY_URL = 'https://openapi.alipay.com/gateway.do'

DEFAULT_CATALOG: tuple[BillingSku, ...] = (
    BillingSku(
        code='credits_pack_s',
        name='轻量次包',
        description='10 次深度查证，用完即止',
        amount_cents=99,
        credits=10,
        unlocks_pro=False,
    ),
    BillingSku(
        code='credits_pack_m',
        name='进阶次包',
        description='50 次深度查证，适合多场连筛',
        amount_cents=299,
        credits=50,
        unlocks_pro=False,
    ),
    BillingSku(
        code='pro_lifetime',
        name='Inkpaw Pro',
        description='一次买断，不限次深度查证',
        amount_cents=688,
        credits=0,
        unlocks_pro=True,
    ),
)


class BillingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=('../.env', '.env'),
        env_file_encoding='utf-8',
        extra='ignore',
        populate_by_name=True,
    )

    app_id: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_APP_ID', 'AIPAY_APP_ID', 'ALIPAY_APP_ID'),
    )
    private_key: str = Field(
        default='',
        validation_alias=AliasChoices(
            'DETECTIVE_ALIPAY_PRIVATE_KEY',
            'AIPAY_PRIVATE_PKCS_KEY',
            'AIPAY_PRIVATE_KEY',
            'ALIPAY_PRIVATE_KEY',
        ),
    )
    alipay_public_key: str = Field(
        default='',
        validation_alias=AliasChoices(
            'DETECTIVE_ALIPAY_PUBLIC_KEY',
            'AIPAY_ALIPAY_PUBLIC_KEY',
            'ALIPAY_PUBLIC_KEY',
        ),
    )
    gateway_url: str = Field(
        default=SANDBOX_GATEWAY_URL,
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_GATEWAY_URL', 'ALIPAY_GATEWAY_URL'),
    )
    public_base_url: str = Field(
        default='http://localhost:5173',
        validation_alias=AliasChoices('DETECTIVE_PUBLIC_BASE_URL', 'ALIPAY_PUBLIC_BASE_URL'),
    )
    notify_url: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_NOTIFY_URL', 'ALIPAY_NOTIFY_URL'),
    )
    a402_service_id: str = Field(
        default='api_mock_service_id',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_SERVICE_ID', 'AIPAY_SERVICE_ID', 'ALIPAY_SERVICE_ID'),
    )
    a402_app_id: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_APP_ID', 'AIPAY_A402_APP_ID'),
    )
    a402_private_key: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_PRIVATE_KEY', 'AIPAY_A402_PRIVATE_KEY'),
    )
    a402_alipay_public_key: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_PUBLIC_KEY', 'AIPAY_A402_ALIPAY_PUBLIC_KEY'),
    )
    a402_price_cents: int = Field(
        default=10,
        ge=1,
        le=5000,
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_PRICE_CENTS', 'ALIPAY_A402_PRICE_CENTS'),
    )
    a402_goods_name: str = Field(
        default='Inkpaw 赛事核查 API 单次调用',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_A402_GOODS_NAME', 'ALIPAY_A402_GOODS_NAME'),
    )
    catalog_json: str = Field(
        default='',
        validation_alias=AliasChoices('DETECTIVE_ALIPAY_CATALOG_JSON', 'ALIPAY_CATALOG_JSON'),
    )
    request_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)

    @property
    def is_configured(self) -> bool:
        return bool(self.app_id.strip() and self.private_key.strip() and self.alipay_public_key.strip())

    @property
    def gateway_mode(self) -> str:
        return 'sandbox' if 'alipaydev.com' in self.gateway_url else 'production'

    def for_a402(self) -> 'BillingSettings':
        if not (self.a402_app_id.strip() or self.a402_private_key.strip() or self.a402_alipay_public_key.strip()):
            return self
        return self.model_copy(
            update={
                'app_id': self.a402_app_id.strip() or self.app_id,
                'private_key': self.a402_private_key.strip() or self.private_key,
                'alipay_public_key': self.a402_alipay_public_key.strip() or self.alipay_public_key,
            }
        )

    def resolve_catalog(self) -> list[BillingSku]:
        if not self.catalog_json.strip():
            return list(DEFAULT_CATALOG)
        raw = json.loads(self.catalog_json)
        return [BillingSku.model_validate(item) for item in raw]


@lru_cache
def get_billing_settings() -> BillingSettings:
    return BillingSettings()
