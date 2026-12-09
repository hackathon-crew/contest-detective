import { useEffect, useState } from 'react'
import type { BillingSkuView } from '@/entities/billing'
import { AppearanceControl } from '@/features/appearance'
import { AuthControls } from '@/features/auth'
import { moodForSku, PricingGrid } from '@/features/billing'
import { LazyOctopus as Octopus } from '@/shared/ui/octopus/lazy-octopus'
import { SiteFooter } from '@/shared/ui/site-footer'
import { SiteHeader } from '@/shared/ui/site-header'

export function PricingPage() {
  const [selectedSku, setSelectedSku] = useState<BillingSkuView | null>(null)

  useEffect(() => {
    const previous = document.title
    document.title = '选择方案 · Inkpaw'
    return () => {
      document.title = previous
    }
  }, [])

  return (
    <div className="flex min-h-dvh flex-col bg-page text-ink">
      <SiteHeader actions={<AuthControls />} utilities={<AppearanceControl />} />
      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 pt-10 pb-24 sm:pt-14">
        <header className="flex items-end justify-between gap-6">
          <div className="flex flex-col gap-2">
            <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl text-balance">
              选择方案
            </h1>
            <p className="text-sm text-muted sm:text-base">深度查证按次购买，或一次买断。</p>
          </div>
          <Octopus
            size={120}
            mood={moodForSku(selectedSku)}
            shadow={false}
            className="hidden shrink-0 cursor-pointer sm:grid"
          />
        </header>

        <PricingGrid onSelectSkuChange={setSelectedSku} />
      </main>
      <SiteFooter appearance={<AppearanceControl />} />
    </div>
  )
}
