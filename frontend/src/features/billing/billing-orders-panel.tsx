import { useState } from 'react'
import { Link } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import {
  Badge,
  Button,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@huyanxius/ui'
import {
  billingCatalogKey,
  billingOrdersKey,
  closeBillingOrder,
  fetchBillingOrder,
  useBillingCatalog,
  useBillingOrders,
  type BillingOrderView,
} from '@/entities/billing'
import { LazyOctopus as Octopus } from '@/shared/ui/octopus/lazy-octopus'

const STATUS_LABELS: Record<BillingOrderView['status'], string> = {
  pending: '待确认',
  paid: '已支付',
  closed: '已关闭',
  refunded: '已退款',
}

function statusVariant(status: BillingOrderView['status']) {
  if (status === 'paid') return 'default' as const
  if (status === 'refunded') return 'destructive' as const
  return 'secondary' as const
}

function formatDate(iso: string) {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function BillingOrdersPanel() {
  const queryClient = useQueryClient()
  const catalogQuery = useBillingCatalog(true)
  const ordersQuery = useBillingOrders(true)
  const [busyOrder, setBusyOrder] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  async function handleRefreshOrder(outTradeNo: string) {
    setBusyOrder(outTradeNo)
    setNotice(null)
    try {
      const updated = await fetchBillingOrder(outTradeNo)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: billingOrdersKey }),
        queryClient.invalidateQueries({ queryKey: billingCatalogKey }),
      ])
      setNotice(
        updated.status === 'paid'
          ? '已到账，额度已更新。'
          : `当前状态：${STATUS_LABELS[updated.status]}`,
      )
    } catch {
      setNotice('查询失败，请稍后再试。')
    } finally {
      setBusyOrder(null)
    }
  }

  async function handleCloseOrder(outTradeNo: string) {
    setBusyOrder(outTradeNo)
    setNotice(null)
    try {
      await closeBillingOrder(outTradeNo)
      await queryClient.invalidateQueries({ queryKey: billingOrdersKey })
      setNotice('订单已关闭。')
    } catch {
      setNotice('关闭失败，请刷新后重试。')
    } finally {
      setBusyOrder(null)
    }
  }

  const entitlement = catalogQuery.data?.entitlement
  const orders = ordersQuery.data ?? []
  const isPro = Boolean(entitlement?.pro_unlocked)
  const headlineValue = isPro
    ? 'Inkpaw Pro'
    : entitlement?.unlimited_chat
      ? '不限次'
      : `${entitlement?.credits_balance ?? 0} 次`

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-wrap items-center justify-between gap-6 border-b border-rule pb-6">
        <div className="flex items-center gap-4">
          <Octopus
            size={120}
            mood={isPro ? 'happy' : 'idle'}
            shadow={false}
            className="shrink-0 cursor-pointer"
          />
          <div className="flex flex-col gap-1">
            <span className="text-xs text-muted">当前额度</span>
            <span className="text-2xl font-semibold tracking-tight text-ink tabular-nums">
              {headlineValue}
            </span>
          </div>
        </div>
        <Button asChild>
          <Link to="/pricing">购买额度</Link>
        </Button>
      </section>

      <section className="flex flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-ink">订单记录</h2>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => void ordersQuery.refetch()}
            disabled={ordersQuery.isFetching}
          >
            <RefreshCw className="size-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>刷新</span>
          </Button>
        </div>

        {notice && <p className="text-sm text-ink-soft">{notice}</p>}

        {ordersQuery.isPending ? (
          <div className="flex items-center gap-2 py-8 text-sm text-muted">
            <Spinner />
            <span>读取订单中…</span>
          </div>
        ) : orders.length === 0 ? (
          <div className="flex flex-col items-center gap-4 border-t border-rule py-12 text-center">
            <Octopus size={120} mood="idle" shadow={false} className="cursor-pointer" />
            <p className="text-sm text-muted">还没有订单</p>
            <Button variant="outline" size="sm" asChild>
              <Link to="/pricing">选择方案</Link>
            </Button>
          </div>
        ) : (
          <div className="border-t border-rule">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>商品</TableHead>
                  <TableHead>金额</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>时间</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {orders.map((order) => (
                  <TableRow key={order.out_trade_no}>
                    <TableCell>
                      <div className="font-medium text-ink">{order.subject}</div>
                      <div className="font-mono text-xs text-muted">{order.out_trade_no}</div>
                    </TableCell>
                    <TableCell className="tabular-nums">¥{order.amount_yuan}</TableCell>
                    <TableCell>
                      <Badge variant={statusVariant(order.status)}>
                        {STATUS_LABELS[order.status]}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-muted tabular-nums">
                      {formatDate(order.created_at)}
                    </TableCell>
                    <TableCell className="text-right">
                      {order.status === 'pending' ? (
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            disabled={busyOrder === order.out_trade_no}
                            onClick={() => void handleRefreshOrder(order.out_trade_no)}
                          >
                            核验到账
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="xs"
                            disabled={busyOrder === order.out_trade_no}
                            onClick={() => void handleCloseOrder(order.out_trade_no)}
                          >
                            关闭
                          </Button>
                        </div>
                      ) : (
                        <span className="text-xs text-muted">—</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </section>
    </div>
  )
}
