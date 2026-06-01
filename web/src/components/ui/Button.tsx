import clsx from 'clsx'
import styles from './Button.module.css'
import type { ButtonHTMLAttributes } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Spinner } from './Spinner'

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'ghost' | 'danger'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
  icon?: LucideIcon
  fullWidth?: boolean
}

const ICON_SIZE: Record<NonNullable<Props['size']>, number> = { sm: 14, md: 16, lg: 18 }

export function Button({
  variant = 'primary',
  size = 'md',
  loading,
  icon: Icon,
  fullWidth,
  className,
  children,
  disabled,
  ...rest
}: Props) {
  return (
    <button
      className={clsx(
        styles.btn,
        styles[variant],
        size !== 'md' && styles[size],
        fullWidth && styles.fullWidth,
        className,
      )}
      disabled={disabled || loading}
      {...rest}
    >
      {loading
        ? <Spinner size="sm" />
        : Icon && <Icon size={ICON_SIZE[size ?? 'md']} />}
      {children}
    </button>
  )
}
