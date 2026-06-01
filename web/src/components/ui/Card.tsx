import clsx from 'clsx'
import styles from './Card.module.css'
import type { ReactNode } from 'react'

interface Props {
  children: ReactNode
  className?: string
  header?: ReactNode
  title?: ReactNode
  hoverable?: boolean
}

export function Card({ children, className, header, title, hoverable }: Props) {
  return (
    <div className={clsx(styles.card, hoverable && styles.hoverable, className)}>
      {header && <div className={styles.header}>{header}</div>}
      {title && <div className={styles.title}>{title}</div>}
      {children}
    </div>
  )
}
