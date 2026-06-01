import clsx from 'clsx'
import styles from './Spinner.module.css'

const SIZE = { sm: 16, md: 24, lg: 40 } as const

interface Props {
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

export function Spinner({ size = 'md', className }: Props) {
  const px = SIZE[size]
  const stroke = size === 'lg' ? 3 : 2
  const r = (px - stroke * 2) / 2
  const circ = 2 * Math.PI * r

  return (
    <svg
      width={px}
      height={px}
      viewBox={`0 0 ${px} ${px}`}
      className={clsx(styles.spinner, className)}
      aria-hidden="true"
    >
      <circle
        cx={px / 2}
        cy={px / 2}
        r={r}
        fill="none"
        stroke="currentColor"
        strokeWidth={stroke}
        strokeOpacity="0.15"
      />
      <circle
        cx={px / 2}
        cy={px / 2}
        r={r}
        fill="none"
        stroke="currentColor"
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeDasharray={`${circ * 0.25} ${circ * 0.75}`}
        className={styles.arc}
      />
    </svg>
  )
}
