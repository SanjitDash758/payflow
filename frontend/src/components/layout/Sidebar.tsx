import { NavLink } from 'react-router'
import { NAV_ITEMS } from '@/lib/navigation'
import { cn } from '@/lib/cn'

export function Sidebar({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main">
      <ul className="space-y-1 p-3">
        {NAV_ITEMS.map(({ path, label, icon: Icon }) => (
          <li key={path}>
            <NavLink
              to={path}
              end={path === '/'}
              onClick={onNavigate}
              title={collapsed ? label : undefined}
              className={({ isActive }) => cn(
                'flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors',
                isActive ? 'bg-elevated text-ink shadow-[inset_2px_0_0_var(--color-accent)]' : 'text-muted hover:bg-elevated hover:text-ink',
                collapsed && 'justify-center',
              )}
            >
              <Icon aria-hidden className="size-4 shrink-0" />
              <span className={collapsed ? 'sr-only' : ''}>{label}</span>
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
