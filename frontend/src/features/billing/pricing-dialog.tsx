import { useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@huyanxius/ui'
import type { BillingSkuView } from '@/entities/billing'
import { LazyOctopus as Octopus } from '@/shared/ui/octopus/lazy-octopus'
import { moodForSku, PricingGrid } from './pricing-grid'

/** 通过 #pricing 打开购买弹窗，保留当前页面位置与状态。 */
export function PricingDialog() {
  const location = useLocation()
  const navigate = useNavigate()
  const open = location.hash === '#pricing'
  const titleRef = useRef<HTMLHeadingElement>(null)
  const [activeSku, setActiveSku] = useState<BillingSkuView | null>(null)

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          void navigate(
            { pathname: location.pathname, search: location.search, hash: '' },
            { replace: true, state: location.state },
          )
        }
      }}
    >
      <DialogContent
        closeLabel="关闭"
        aria-describedby={undefined}
        className="max-h-5/6 w-11/12 max-w-4xl gap-5 overflow-y-auto p-6 sm:p-8"
        onOpenAutoFocus={(event) => {
          event.preventDefault()
          titleRef.current?.focus({ preventScroll: true })
        }}
      >
        <DialogHeader className="flex flex-row items-center justify-between gap-4 pr-8">
          <DialogTitle ref={titleRef} tabIndex={-1} className="text-xl font-semibold outline-none">
            选择方案
          </DialogTitle>
          <Octopus
            size={120}
            mood={moodForSku(activeSku)}
            shadow={false}
            className="hidden shrink-0 cursor-pointer sm:grid"
          />
        </DialogHeader>
        <PricingGrid compact onSelectSkuChange={setActiveSku} />
      </DialogContent>
    </Dialog>
  )
}
