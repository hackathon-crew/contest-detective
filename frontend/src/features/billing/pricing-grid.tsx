import { useState } from 'react'
import { Link, useLocation } from 'react-router'
import { Check, Copy } from 'lucide-react'
import {
  Alert,
  AlertDescription,
  Badge,
  Button,
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  Spinner,
} from '@huyanxius/ui'
import {
  createBillingOrder,
  submitAlipayCheckout,
  useBillingCatalog,
  type BillingSkuView,
} from '@/entities/billing'
import { useCurrentUser } from '@/entities/user'
import { ApiError } from '@/shared/api'
import plugSticker from '@/shared/assets/stickers/plug.png'
import type { Mood } from '@/shared/ui/octopus/inkpaw-octopus'

function entitlementText(unlimited: boolean, proUnlocked: boolean, credits: number): string {
  if (proUnlocked) return '已解锁 Inkpaw Pro'
  if (unlimited) return '当前不限次'
  if (credits > 0) return `剩余 ${credits} 次`
  return '免费额度'
}

export function moodForSku(sku: BillingSkuView | null): Mood {
  if (!sku) return 'idle'
  if (sku.unlocks_pro) return 'happy'
  if (sku.credits >= 30) return 'search'
  return 'idle'
}

export function PricingGrid({
  compact = false,
  onSelectSkuChange,
}: {
  compact?: boolean
  onSelectSkuChange?: (sku: BillingSkuView | null) => void
}) {
  const location = useLocation()
  const { data: user } = useCurrentUser()
  const catalogQuery = useBillingCatalog(true)
  const [submittingCode, setSubmittingCode] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [copiedA402, setCopiedA402] = useState(false)

  const catalog = catalogQuery.data
  const skus = catalog?.skus ?? []
  const a402Endpoint =
    typeof window !== 'undefined'
      ? `${window.location.origin}/api/a402/verify-contest`
      : '/api/a402/verify-contest'
  const a402Prompt = `请先执行 npx -y @alipay/agent-payment@latest install 安装支付宝 AI 付能力，再调用 ${a402Endpoint} 发起赛事核查请求。`

  async function handleCopyA402() {
    try {
      await navigator.clipboard.writeText(a402Prompt)
      setCopiedA402(true)
      window.setTimeout(() => setCopiedA402(false), 2000)
    } catch {
      setCopiedA402(false)
    }
  }

  async function handleCheckout(sku: BillingSkuView) {
    if (submittingCode) return
    onSelectSkuChange?.(sku)
    setErrorMessage(null)
    setSubmittingCode(sku.code)
    try {
      const order = await createBillingOrder({
        sku_code: sku.code,
        return_path: '/payment/return',
      })
      submitAlipayCheckout(order)
    } catch (error) {
      if (error instanceof ApiError) {
        setErrorMessage(error.message)
      } else {
        setErrorMessage('下单失败，请稍后重试。')
      }
      setSubmittingCode(null)
    }
  }

  if (catalogQuery.isPending) {
    return (
      <div className="flex items-center gap-2 py-12 text-sm text-muted">
        <Spinner />
        <span>读取方案中…</span>
      </div>
    )
  }

  if (catalogQuery.error || !catalog) {
    return (
      <Alert variant="destructive">
        <AlertDescription>方案列表读取失败，请刷新页面。</AlertDescription>
      </Alert>
    )
  }

  const loginTarget = `/login?next=${encodeURIComponent(location.pathname + location.search)}`

  return (
    <div className="flex flex-col gap-6">
      {catalog.entitlement && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <div className="flex items-center gap-2.5">
            <span className="text-muted">当前状态</span>
            <span className="font-medium text-ink tabular-nums">
              {entitlementText(
                catalog.entitlement.unlimited_chat,
                catalog.entitlement.pro_unlocked,
                catalog.entitlement.credits_balance,
              )}
            </span>
          </div>
          <Link
            to="/account/billing"
            className="text-sm text-muted transition-colors duration-(--motion-fast) hover:text-ink"
          >
            查看账单
          </Link>
        </div>
      )}

      {errorMessage && (
        <Alert variant="destructive">
          <AlertDescription>{errorMessage}</AlertDescription>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
        {skus.map((sku) => {
          const isFeatured = sku.unlocks_pro
          const isBusy = submittingCode === sku.code
          return (
            <Card
              key={sku.code}
              onMouseEnter={() => onSelectSkuChange?.(sku)}
              onFocus={() => onSelectSkuChange?.(sku)}
              className={
                isFeatured
                  ? 'flex h-full flex-col justify-between border-accent-line bg-surface transition-colors duration-(--motion-fast) hover:border-accent'
                  : 'flex h-full flex-col justify-between border-rule bg-surface transition-colors duration-(--motion-fast) hover:border-rule-strong'
              }
            >
              <CardHeader className="gap-3 pb-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-base font-semibold text-ink">{sku.name}</span>
                  <Badge variant={isFeatured ? 'default' : 'secondary'}>
                    {isFeatured ? '永久' : `${sku.credits} 次`}
                  </Badge>
                </div>

                <div className="flex items-baseline gap-1 pt-1">
                  <span className="text-sm text-muted">¥</span>
                  <span className="text-4xl font-semibold tracking-tight text-ink tabular-nums">
                    {sku.amount_yuan}
                  </span>
                </div>

                <p className="text-sm text-muted">{sku.description}</p>
              </CardHeader>

              <CardContent className="flex-1 pt-0">
                <ul className="flex flex-col gap-2.5 border-t border-rule pt-4 text-sm text-ink-soft">
                  <li className="flex items-center gap-2">
                    <Check
                      className={
                        isFeatured ? 'size-4 shrink-0 text-accent' : 'size-4 shrink-0 text-muted'
                      }
                      strokeWidth={1.75}
                    />
                    <span>{sku.unlocks_pro ? '不限次深度查证' : `${sku.credits} 次深度查证`}</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <Check
                      className={
                        isFeatured ? 'size-4 shrink-0 text-accent' : 'size-4 shrink-0 text-muted'
                      }
                      strokeWidth={1.75}
                    />
                    <span>每条结论附官方来源</span>
                  </li>
                </ul>
              </CardContent>

              <CardFooter className="pt-2">
                {user ? (
                  <Button
                    type="button"
                    variant={isFeatured ? 'default' : 'outline'}
                    className="w-full"
                    disabled={submittingCode !== null}
                    onClick={() => void handleCheckout(sku)}
                  >
                    {isBusy ? (
                      <>
                        <Spinner />
                        <span>跳转支付宝…</span>
                      </>
                    ) : (
                      <span>支付宝付款</span>
                    )}
                  </Button>
                ) : (
                  <Button variant={isFeatured ? 'default' : 'outline'} className="w-full" asChild>
                    <Link to={loginTarget}>登录后付款</Link>
                  </Button>
                )}
              </CardFooter>
            </Card>
          )
        })}
      </div>

      {!compact && (
        <Card className="border-rule bg-surface">
          <CardHeader className="gap-4 pb-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3.5">
                <img
                  src={plugSticker}
                  width={44}
                  height={44}
                  alt=""
                  aria-hidden="true"
                  className="pixel-art shrink-0"
                />
                <div className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-base font-semibold text-ink">
                      给你的 Agent 接上 Inkpaw
                    </span>
                    <Badge variant="secondary">HTTP 402</Badge>
                  </div>
                  <span className="text-sm text-muted">按次调用赛事核查接口，免注册、用完即付</span>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="text-lg font-semibold text-ink tabular-nums">
                  ¥{catalog.a402_price_yuan}
                  <span className="text-xs font-normal text-muted"> / 次</span>
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void handleCopyA402()}
                >
                  {copiedA402 ? (
                    <>
                      <Check className="size-3.5 text-accent" strokeWidth={1.75} />
                      <span>已复制</span>
                    </>
                  ) : (
                    <>
                      <Copy className="size-3.5" strokeWidth={1.75} />
                      <span>复制给 Agent</span>
                    </>
                  )}
                </Button>
              </div>
            </div>
          </CardHeader>

          <CardContent className="grid grid-cols-1 gap-6 border-t border-rule pt-5 md:grid-cols-5">
            <div className="flex flex-col gap-3 md:col-span-3">
              <span className="text-xs font-medium text-muted">发送给你的 Agent</span>
              <div className="rounded-(--radius-control) border border-rule bg-surface-muted px-4 py-3 font-mono text-xs leading-relaxed text-ink-soft break-all">
                {a402Prompt}
              </div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs text-muted">
                <span>POST /api/a402/verify-contest</span>
                <span>Header: Payment-Proof</span>
              </div>
            </div>

            <ol className="flex flex-col justify-center gap-3 border-t border-rule pt-4 text-sm md:col-span-2 md:border-t-0 md:border-l md:pt-0 md:pl-6">
              <li className="flex items-baseline gap-3">
                <span className="font-mono text-xs text-muted tabular-nums">1</span>
                <span className="text-ink-soft">
                  请求接口，返回 <code className="font-mono text-xs text-ink">402</code> 与账单
                </span>
              </li>
              <li className="flex items-baseline gap-3">
                <span className="font-mono text-xs text-muted tabular-nums">2</span>
                <span className="text-ink-soft">Agent 经支付宝 AI 付完成确认</span>
              </li>
              <li className="flex items-baseline gap-3">
                <span className="font-mono text-xs text-muted tabular-nums">3</span>
                <span className="text-ink-soft">附带凭证重试，立即返回核查结果</span>
              </li>
            </ol>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
