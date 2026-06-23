import {
  AreaChart, Area, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid,
} from 'recharts'
import styles from './VolumeChart.module.css'

interface DayPoint {
  date: string
  count: number
  identified: number
}

interface Props {
  data: DayPoint[]
  title?: string
}

function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

interface TooltipEntry {
  dataKey?: string | number
  value?: number
}

interface CustomTooltipProps {
  active?: boolean
  payload?: TooltipEntry[]
  label?: string | number
}

function CustomTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload?.length) return null
  const total      = payload.find(p => p.dataKey === 'count')?.value      ?? 0
  const identified = payload.find(p => p.dataKey === 'identified')?.value ?? 0
  const pct = total > 0 ? Math.round((identified / total) * 100) : 0
  return (
    <div className={styles.tooltip}>
      <div className={styles.ttDate}>{label}</div>
      <div className={styles.ttRow}><span>Total</span><strong>{total}</strong></div>
      <div className={styles.ttRow}><span>Identified</span><strong>{identified}</strong></div>
      <div className={styles.ttRow}><span>Success</span><strong>{pct}%</strong></div>
    </div>
  )
}

export function VolumeChart({ data, title }: Props) {
  const last14 = data.slice(-14)
  const chartData = last14.map(d => ({
    ...d,
    date: d.date.slice(5),
  }))

  const accent     = cssVar('--accent')
  const textMuted  = cssVar('--text-muted')
  const borderColor = cssVar('--border')

  return (
    <div className={styles.wrapper}>
      {title && <div className={styles.title}>{title}</div>}
      <ResponsiveContainer width="100%" height={220}>
        <AreaChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
          <defs>
            <linearGradient id="gradTotal" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%"   stopColor={textMuted} stopOpacity={0.15} />
              <stop offset="100%" stopColor={textMuted} stopOpacity={0}    />
            </linearGradient>
            <linearGradient id="gradIdent" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%"   stopColor={accent} stopOpacity={0.35} />
              <stop offset="100%" stopColor={accent} stopOpacity={0.04} />
            </linearGradient>
          </defs>

          <CartesianGrid stroke={borderColor} strokeOpacity={0.6} vertical={false} />

          <XAxis
            dataKey="date"
            tick={{ fill: textMuted, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: textMuted, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            allowDecimals={false}
          />

          <Tooltip
            content={<CustomTooltip />}
            cursor={{ stroke: borderColor, strokeWidth: 1 }}
          />

          <Area
            type="monotone"
            dataKey="count"
            name="Total"
            stroke={textMuted}
            strokeWidth={1}
            fill="url(#gradTotal)"
            dot={false}
            activeDot={{ r: 3, fill: textMuted }}
          />
          <Area
            type="monotone"
            dataKey="identified"
            name="Identified"
            stroke={accent}
            strokeWidth={2}
            fill="url(#gradIdent)"
            dot={false}
            activeDot={{ r: 4, fill: accent }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
