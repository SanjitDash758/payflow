import type { ReactNode } from 'react'

export interface Column<T> {
  header: string
  cell: (row: T) => ReactNode
  mono?: boolean
}

interface Props<T> {
  caption: string
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string
  /** When set, the first column becomes a keyboard-reachable button. */
  onSelect?: (row: T) => void
  empty?: ReactNode
}

export function DataTable<T>({ caption, columns, rows, rowKey, onSelect, empty }: Props<T>) {
  if (rows.length === 0) return <>{empty}</>
  return (
    <div role="region" aria-label={caption} tabIndex={0} className="overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-elevated text-muted">
          <tr>{columns.map((c) => <th key={c.header} scope="col" className="whitespace-nowrap px-4 py-2 font-medium">{c.header}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} className="border-t border-line">
              {columns.map((c, i) => (
                <td key={c.header} className={`whitespace-nowrap px-4 py-2 ${c.mono ? 'font-mono text-xs' : ''}`}>
                  {i === 0 && onSelect ? (
                    <button type="button" onClick={() => onSelect(row)} className="text-accent-text underline underline-offset-4">
                      {c.cell(row)}
                    </button>
                  ) : c.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
