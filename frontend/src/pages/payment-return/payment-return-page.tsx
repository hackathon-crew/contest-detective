import { useEffect } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Badge, Button, Spinner } from '@huyanxius/ui'
import { billingCatalogKey, billingOrdersKey, useBillingOrder } from '@/entities/billing'
import { useCurrentUser } from '@/entities/user'
import { AppearanceControl } from '@/features/appearance'
import { AuthControls } from '@/features/auth'
import stampSticker from '@/shared/assets/stickers/stamp.png'
import { LazyOctopus as Octopus } from '@/shared/ui/octopus/lazy-octopus'
import { SiteFooter } from '@/shared/ui/site-footer'
import { SiteHeader } from '@/shared/ui/site-header'

export function PaymentReturnPage() {
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const queryClient = useQueryClient()
  const { data: user, isPending: userPending } = useCurrentUser()
  const outTradeNo = searchParams.get('out_trade_no')?.trim() || null

  const orderQuery = useBillingOrder(outTradeNo, Boolean(user && outTradeNo))
  const order = orderQuery.data

  useEffect(() => {
    const previous = document.title
    document.title = '订单核验 · Inkpaw'
    return () => {
      document.title = previous
    }
  }, [])

  useEffect(() => {
    if (order?.status === 'paid') {
      void queryClient.invalidateQueries({ queryKey: billingCatalogKey })
      void queryClient.invalidateQueries({ queryKey: billingOrdersKey })
    }
  }, [order?.status, queryClient])

  const loginTarget = `/login?next=${encodeURIComponent(location.pathname + location.search)}`

  return (
    <div className="flex min-h-dvh flex-col bg-page text-ink">
      <SiteHeader actions={<AuthControls />} utilities={<AppearanceControl />} />
      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center px-6 py-14 pb-24">
        <section className="rounded-(--radius-card) border border-rule bg-surface p-8">
          {!outTradeNo ? (
            <div className="flex flex-col items-start gap-6">
              <Octopus size={120} mood="read" shadow={false} className="cursor-pointer" />
              <div className="flex flex-col gap-1.5">
                <h1 className="text-2xl font-semibold tracking-tight text-ink">没有待核验订单</h1>
                <p className="text-sm text-muted">如需确认付款记录，请前往账单查看。</p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link to="/account/billing">查看账单</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/pricing">选择方案</Link>
                </Button>
              </div>
            </div>
          ) : userPending ? (
            <div className="flex items-center gap-3 py-8 text-sm text-muted">
              <Spinner />
              <span>确认登录中…</span>
            </div>
          ) : !user ? (
            <div className="flex flex-col items-start gap-6">
              <Octopus size={120} mood="think" shadow={false} className="cursor-pointer" />
              <div className="flex flex-col gap-1.5">
                <h1 className="text-2xl font-semibold tracking-tight text-ink">请先登录</h1>
                <p className="font-mono text-xs text-muted">{outTradeNo}</p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link to={loginTarget}>登录后核验</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/pricing">返回方案</Link>
                </Button>
              </div>
            </div>
          ) : orderQuery.isPending ? (
            <div className="flex flex-col items-start gap-6">
              <Octopus size={120} mood="search" shadow={false} className="cursor-pointer" />
              <div className="flex items-center gap-2 text-sm text-muted">
                <Spinner />
                <span>核验订单中…</span>
              </div>
            </div>
          ) : orderQuery.error || !order ? (
            <div className="flex flex-col items-start gap-6">
              <Octopus size={120} mood="think" shadow={false} className="cursor-pointer" />
              <div className="flex flex-col gap-1.5">
                <h1 className="text-2xl font-semibold tracking-tight text-ink">未找到该订单</h1>
                <p className="font-mono text-xs text-muted">{outTradeNo}</p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Button type="button" onClick={() => void orderQuery.refetch()}>
                  重新查询
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/account/billing">查看账单</Link>
                </Button>
              </div>
            </div>
          ) : order.status === 'paid' ? (
            <div className="flex flex-col gap-6">
              <div className="flex items-center justify-between gap-4">
                <div className="flex items-center gap-4">
                  <Octopus
                    size={120}
                    mood="happy"
                    shadow={false}
                    className="shrink-0 cursor-pointer"
                  />
                  <div className="flex flex-col gap-1.5">
                    <Badge variant="default">已到账</Badge>
                    <h1 className="text-2xl font-semibold tracking-tight text-ink">权益已生效</h1>
                  </div>
                </div>
                <img
                  src={stampSticker}
                  width={56}
                  height={56}
                  alt=""
                  aria-hidden="true"
                  className="pixel-art shrink-0 rotate-6"
                />
              </div>

              <dl className="divide-y divide-rule border-y border-rule text-sm">
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-muted">方案</dt>
                  <dd className="font-medium text-ink">{order.subject}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-muted">金额</dt>
                  <dd className="font-semibold text-ink tabular-nums">¥{order.amount_yuan}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-muted">订单号</dt>
                  <dd className="font-mono text-xs text-ink-soft">{order.out_trade_no}</dd>
                </div>
                {order.alipay_trade_no && (
                  <div className="flex items-center justify-between gap-4 py-3">
                    <dt className="text-muted">交易号</dt>
                    <dd className="font-mono text-xs text-ink-soft">{order.alipay_trade_no}</dd>
                  </div>
                )}
              </dl>

              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link to="/detective">去问侦探</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/account/billing">查看账单</Link>
                </Button>
              </div>
            </div>
          ) : order.status === 'pending' ? (
            <div className="flex flex-col items-start gap-6">
              <div className="flex items-center gap-4">
                <Octopus
                  size={120}
                  mood="search"
                  shadow={false}
                  className="shrink-0 cursor-pointer"
                />
                <div className="flex flex-col gap-1.5">
                  <Badge variant="secondary">待确认</Badge>
                  <h1 className="text-2xl font-semibold tracking-tight text-ink">正在核验付款</h1>
                </div>
              </div>

              <dl className="w-full divide-y divide-rule border-y border-rule text-sm">
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-muted">金额</dt>
                  <dd className="font-semibold text-ink tabular-nums">¥{order.amount_yuan}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-3">
                  <dt className="text-muted">订单号</dt>
                  <dd className="font-mono text-xs text-ink-soft">{order.out_trade_no}</dd>
                </div>
              </dl>

              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  disabled={orderQuery.isFetching}
                  onClick={() => void orderQuery.refetch()}
                >
                  {orderQuery.isFetching ? (
                    <>
                      <Spinner />
                      <span>查询中…</span>
                    </>
                  ) : (
                    <span>刷新状态</span>
                  )}
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/account/billing">查看账单</Link>
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-start gap-6">
              <div className="flex items-center gap-4">
                <Octopus
                  size={120}
                  mood="idle"
                  shadow={false}
                  className="shrink-0 cursor-pointer"
                />
                <div className="flex flex-col gap-1.5">
                  <Badge variant={order.status === 'refunded' ? 'destructive' : 'secondary'}>
                    {order.status === 'refunded' ? '已退款' : '已关闭'}
                  </Badge>
                  <h1 className="text-2xl font-semibold tracking-tight text-ink">
                    {order.status === 'refunded' ? '订单已退款' : '订单已关闭'}
                  </h1>
                </div>
              </div>
              <p className="font-mono text-xs text-muted">{order.out_trade_no}</p>
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link to="/pricing">重新选择</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link to="/account/billing">查看账单</Link>
                </Button>
              </div>
            </div>
          )}
        </section>
      </main>
      <SiteFooter appearance={<AppearanceControl />} />
    </div>
  )
}
