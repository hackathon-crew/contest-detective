import { lazy, Suspense, type ComponentProps } from 'react'
import type { Octopus as OctopusComponent } from './Octopus'

const LazyOctopusImpl = lazy(() =>
  import('./Octopus').then((module) => ({ default: module.Octopus })),
)

export function LazyOctopus(props: ComponentProps<typeof OctopusComponent>) {
  return (
    <Suspense
      fallback={
        <div
          className={props.className}
          style={{ width: props.size, height: props.size }}
          aria-hidden="true"
        />
      }
    >
      <LazyOctopusImpl {...props} />
    </Suspense>
  )
}
