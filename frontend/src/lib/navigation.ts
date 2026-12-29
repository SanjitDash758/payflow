import {
  Activity, ArrowLeftRight, BookOpen, CreditCard, Inbox, LayoutDashboard,
  Network, ShieldCheck, Workflow, type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  path: string
  label: string
  icon: LucideIcon
  purpose: string
  phase: number
}

export const NAV_ITEMS: NavItem[] = [
  { path: '/', label: 'Overview', icon: LayoutDashboard, phase: 4, purpose: 'System summary, core components and reliability mechanisms.' },
  { path: '/payments', label: 'Payments', icon: CreditCard, phase: 5, purpose: 'Payment lifecycle and idempotent intake.' },
  { path: '/transactions', label: 'Transactions', icon: ArrowLeftRight, phase: 5, purpose: 'Individual execution attempts and retry history.' },
  { path: '/jobs', label: 'Job Processing', icon: Workflow, phase: 5, purpose: 'Claiming, leases, fencing tokens and recovery.' },
  { path: '/outbox', label: 'Event Outbox', icon: Inbox, phase: 5, purpose: 'Atomic event recording and at-least-once delivery.' },
  { path: '/consumers', label: 'Consumers', icon: Activity, phase: 6, purpose: 'Event consumption and deduplication.' },
  { path: '/architecture', label: 'Architecture', icon: Network, phase: 4, purpose: 'Components, relationships and transaction boundaries.' },
  { path: '/security', label: 'Security', icon: ShieldCheck, phase: 6, purpose: 'Current controls and the security roadmap.' },
  { path: '/decisions', label: 'Engineering Decisions', icon: BookOpen, phase: 7, purpose: 'Decision records, alternatives and trade-offs.' },
]
