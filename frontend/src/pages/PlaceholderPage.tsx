import { EmptyState } from '@/components/shared/States'
import type { NavItem } from '@/lib/navigation'

export function PlaceholderPage({ item }: { item: NavItem }) {
  return (
    <>
      <h1 className="text-2xl font-semibold">{item.label}</h1>
      <p className="mb-6 mt-1 text-muted">{item.purpose}</p>
      <EmptyState title="Not built yet">Planned for phase {item.phase}.</EmptyState>
    </>
  )
}
