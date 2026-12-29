import { CheckCircle2, Circle, CircleDashed, Loader, XCircle } from 'lucide-react'
import type { JobStatus, OutboxStatus, PaymentStatus } from '@/types/domain'
import { cn } from '@/lib/cn'

export type Status = PaymentStatus | JobStatus | OutboxStatus

const STYLES = {
  PENDING: { icon: CircleDashed, className: 'text-warning border-warning/40' },
  PROCESSING: { icon: Loader, className: 'text-accent-text border-accent/50' },
  COMPLETED: { icon: CheckCircle2, className: 'text-success border-success/40' },
  SUCCEEDED: { icon: CheckCircle2, className: 'text-success border-success/40' },
  PUBLISHED: { icon: CheckCircle2, className: 'text-success border-success/40' },
  FAILED: { icon: XCircle, className: 'text-danger border-danger/40' },
} satisfies Record<Status, { icon: typeof Circle; className: string }>

/** Text plus icon, so state never depends on colour alone. */
export function StatusBadge({ status }: { status: Status }) {
  const { icon: Icon, className } = STYLES[status]
  return (
    <span className={cn('inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-xs', className)}>
      <Icon aria-hidden className="size-3" />
      {status}
    </span>
  )
}
