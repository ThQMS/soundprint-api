import clsx from 'clsx'
import styles from './Badge.module.css'
import type { ReactNode } from 'react'

export type BadgeVariant = 'success' | 'warning' | 'error' | 'neutral' | 'info'

interface Props {
  variant?: BadgeVariant
  children: ReactNode
  className?: string
}

export function Badge({ variant = 'neutral', children, className }: Props) {
  return (
    <span className={clsx(styles.badge, styles[variant], className)}>
      <span className={styles.dot} />
      {children}
    </span>
  )
}
