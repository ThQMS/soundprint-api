import { ArrowUp, ArrowDown } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import styles from './MetricCard.module.css'

interface Props {
  label: string
  value: ReactNode
  subtext?: string
  icon: LucideIcon
  trend?: number
}

export function MetricCard({ label, value, subtext, icon: Icon, trend }: Props) {
  return (
    <div className={styles.card}>
      <div className={styles.header}>
        <span className={styles.label}>{label}</span>
        <Icon size={18} className={styles.icon} />
      </div>
      <div className={styles.value}>{value}</div>
      <div className={styles.footer}>
        {trend !== undefined && trend !== 0 && (
          <span className={trend > 0 ? styles.up : styles.down}>
            {trend > 0
              ? <ArrowUp size={12} />
              : <ArrowDown size={12} />}
            {Math.abs(trend)}%
          </span>
        )}
        {subtext && <span className={styles.subtext}>{subtext}</span>}
      </div>
    </div>
  )
}
