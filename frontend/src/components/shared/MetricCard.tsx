interface Props {
  label: string
  /** null means "not available". Never substitute a placeholder number. */
  value: number | null
  source: string
}

export function MetricCard({ label, value, source }: Props) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-mono text-2xl">
        {value ?? <><span aria-hidden>—</span><span className="sr-only">Not available</span></>}
      </p>
      <p className="mt-1 text-xs text-muted">{source}</p>
    </div>
  )
}
