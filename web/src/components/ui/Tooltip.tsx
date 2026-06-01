import styles from './Tooltip.module.css'
import type { ReactNode } from 'react'

interface Props {
  text: string
  children: ReactNode
}

export function Tooltip({ text, children }: Props) {
  return (
    <span className={styles.wrapper}>
      {children}
      <span className={styles.tip}>{text}</span>
    </span>
  )
}
