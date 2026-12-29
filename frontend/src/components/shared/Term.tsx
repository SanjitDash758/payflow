import { useId, useState, type ReactNode } from 'react'

/** Glossary tooltip that works with hover, keyboard focus, tap and Escape. */
export function Term({ children, definition }: { children: ReactNode; definition: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <span className="relative inline-block" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        aria-describedby={id}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen(true)}
        onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
        className="underline decoration-dotted underline-offset-4"
      >
        {children}
      </button>
      <span
        id={id}
        role="tooltip"
        className={`absolute left-0 top-full z-20 w-56 rounded border border-line bg-elevated p-2 text-left text-xs font-normal text-ink ${open ? 'block' : 'hidden'}`}
      >
        {definition}
      </span>
    </span>
  )
}
