import { Link } from 'react-router'
import { EmptyState } from '@/components/shared/States'

export function NotFoundPage() {
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">Page not found</h1>
      <EmptyState title="There is nothing at this address.">
        <Link to="/" className="text-accent-text underline">Go to Overview</Link>
      </EmptyState>
    </>
  )
}
