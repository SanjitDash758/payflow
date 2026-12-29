import type { ReactNode } from 'react'
import { AlertTriangle, Inbox, Loader } from 'lucide-react'

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line p-8 text-center">
      <Inbox aria-hidden className="mx-auto size-6 text-muted" />
      <p className="mt-3 font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-prose text-sm text-muted">{children}</div>}
    </div>
  )
}

export function LoadingState({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 p-8 text-sm text-muted">
      <Loader aria-hidden className="size-4 animate-spin" />
      {label}…
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-lg border border-danger/40 p-6 text-center">
      <AlertTriangle aria-hidden className="mx-auto size-6 text-danger" />
      <p className="mt-2 text-sm">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-3 rounded border border-line px-3 py-1.5 text-sm hover:bg-elevated">
          Try again
        </button>
      )}
    </div>
  )
}
