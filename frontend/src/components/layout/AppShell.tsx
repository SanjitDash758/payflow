import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router'
import { Menu, PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { Sidebar } from './Sidebar'
import { DetailPanel } from '@/components/shared/DetailPanel'
import { DATA_MODE, DATA_MODE_LABEL, DISCLAIMER } from '@/data/environment'
import { NAV_ITEMS } from '@/lib/navigation'
import { cn } from '@/lib/cn'

export function AppShell() {
  const [collapsed, setCollapsed] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    const label = NAV_ITEMS.find((i) => i.path === pathname)?.label ?? 'Not found'
    document.title = `${label} · PayFlow`
    setMenuOpen(false)
  }, [pathname])

  const Toggle = collapsed ? PanelLeftOpen : PanelLeftClose

  return (
    <div className="min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-30 focus:bg-elevated focus:p-3">Skip to content</a>

      <header className="sticky top-0 z-10 flex h-14 items-center gap-3 border-b border-line bg-sidebar px-4">
        <button type="button" className="rounded p-1 md:hidden" aria-label="Open navigation" onClick={() => setMenuOpen(true)}>
          <Menu className="size-5" />
        </button>
        <button type="button" className="hidden rounded p-1 text-muted hover:text-ink md:block" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          <Toggle className="size-5" />
        </button>
        <p className="font-semibold">PayFlow</p>
        <p className="hidden text-sm text-muted lg:block">Payment Processing Automation Engine</p>
        <p className="ml-auto rounded border border-warning/40 px-2 py-0.5 font-mono text-xs text-warning">
          <span className="sr-only">Environment: </span>{DATA_MODE_LABEL[DATA_MODE]}
        </p>
      </header>

      <div className="flex">
        <aside className={cn('sticky top-14 hidden h-[calc(100dvh-3.5rem)] shrink-0 overflow-y-auto border-r border-line bg-sidebar md:block', collapsed ? 'w-16' : 'w-60')}>
          <Sidebar collapsed={collapsed} />
        </aside>
        <div className="min-w-0 flex-1">
          <p className="border-b border-line bg-surface px-4 py-2 text-sm md:px-8">{DISCLAIMER}</p>
          <main id="main" tabIndex={-1} className="mx-auto max-w-6xl p-4 md:p-8">
            <Outlet />
          </main>
        </div>
      </div>

      <DetailPanel open={menuOpen} title="Navigation" onClose={() => setMenuOpen(false)}>
        <Sidebar onNavigate={() => setMenuOpen(false)} />
      </DetailPanel>
    </div>
  )
}
