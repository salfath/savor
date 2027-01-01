import type { ReactNode } from 'react'

interface GuestBrandHeaderProps {
  title: string
  kicker?: string
  action?: ReactNode
  className?: string
}

export default function GuestBrandHeader({
  title,
  kicker = 'Pesan dari meja',
  action,
  className = '',
}: GuestBrandHeaderProps) {
  return (
    <header className={`sticky top-0 z-10 flex items-center justify-between border-b border-border bg-card/95 px-4 py-3 backdrop-blur ${className}`}>
      <div className="flex min-w-0 items-center gap-3">
        <img src="/assets/ury/savor/logo.svg" alt="Savor" className="h-8 w-auto shrink-0" />
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-primary">{kicker}</p>
          <h1 className="truncate text-lg font-semibold leading-tight">{title}</h1>
        </div>
      </div>
      {action}
    </header>
  )
}
