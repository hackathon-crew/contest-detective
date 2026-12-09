import { useQuery } from '@tanstack/react-query'
import { apiClient } from '@/shared/api'
import type {
  BillingCatalogResponse,
  BillingEntitlementView,
  BillingOrderView,
  BillingSkuView,
  CreateOrderRequest,
  CreateOrderResponse,
} from '@/shared/api/generated/types.gen'

export type {
  BillingCatalogResponse,
  BillingEntitlementView,
  BillingOrderView,
  BillingSkuView,
  CreateOrderRequest,
  CreateOrderResponse,
}

export const billingCatalogKey = ['billing', 'catalog'] as const
export const billingOrdersKey = ['billing', 'orders'] as const
export const billingOrderKey = (outTradeNo: string) => ['billing', 'order', outTradeNo] as const

export function fetchBillingCatalog() {
  return apiClient.request<BillingCatalogResponse>('/billing/catalog')
}

export function fetchBillingOrders(limit = 20) {
  return apiClient.request<BillingOrderView[]>('/billing/orders', {
    query: { limit },
  })
}

export function fetchBillingOrder(outTradeNo: string) {
  return apiClient.request<BillingOrderView>(`/billing/orders/${encodeURIComponent(outTradeNo)}`)
}

export function createBillingOrder(payload: CreateOrderRequest) {
  return apiClient.request<CreateOrderResponse>('/billing/orders', {
    method: 'POST',
    json: payload,
  })
}

export function closeBillingOrder(outTradeNo: string) {
  return apiClient.request<BillingOrderView>(
    `/billing/orders/${encodeURIComponent(outTradeNo)}/close`,
    { method: 'POST' },
  )
}

export function useBillingCatalog(enabled = true) {
  return useQuery({
    queryKey: billingCatalogKey,
    queryFn: fetchBillingCatalog,
    enabled,
    staleTime: 30_000,
  })
}

export function useBillingOrders(enabled = true) {
  return useQuery({
    queryKey: billingOrdersKey,
    queryFn: () => fetchBillingOrders(),
    enabled,
  })
}

export function useBillingOrder(outTradeNo: string | null, enabled = true) {
  return useQuery({
    queryKey: billingOrderKey(outTradeNo ?? ''),
    queryFn: () => fetchBillingOrder(outTradeNo!),
    enabled: enabled && Boolean(outTradeNo),
    refetchInterval: (query) => (query.state.data?.status === 'pending' ? 3000 : false),
  })
}

/** 将支付宝收银台自动提交表单挂载并提交；不执行服务端返回的内联 script。 */
export function submitAlipayCheckout(order: CreateOrderResponse) {
  if (typeof document === 'undefined') return
  const parser = new DOMParser()
  const parsed = parser.parseFromString(order.pay_form_html, 'text/html')
  const parsedForm = parsed.querySelector('form')
  if (parsedForm) {
    const form = document.createElement('form')
    form.method = parsedForm.getAttribute('method') || 'POST'
    form.action = parsedForm.getAttribute('action') || ''
    form.style.display = 'none'
    for (const input of parsedForm.querySelectorAll('input[name]')) {
      const hidden = document.createElement('input')
      hidden.type = 'hidden'
      hidden.name = input.getAttribute('name') || ''
      hidden.value = input.getAttribute('value') || ''
      form.appendChild(hidden)
    }
    document.body.appendChild(form)
    form.submit()
    return
  }
  if (order.pay_url) {
    window.location.assign(order.pay_url)
  }
}
