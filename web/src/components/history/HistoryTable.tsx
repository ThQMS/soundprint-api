import styles from './HistoryTable.module.css'
import { StatusBadge } from './StatusBadge'
import { Tooltip } from '../ui/Tooltip'
import { formatDuration, formatFileSize, relativeTime } from '../../lib/utils'
import type { HistoryItem } from '../../types/api.types'

interface Props {
  items: HistoryItem[]
  isLoading: boolean
}

const SKELETONS = 5

function ConfBar({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const color = value > 0.8
    ? 'var(--success)'
    : value >= 0.5
    ? 'var(--warning)'
    : 'var(--error)'
  return (
    <div className={styles.confWrap}>
      <div className={styles.confTrack}>
        <div className={styles.confBar} style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className={styles.confPct}>{pct}%</span>
    </div>
  )
}

export function HistoryTable({ items, isLoading }: Props) {
  return (
    <div className={styles.wrapper}>
      <table className={styles.table} aria-busy={isLoading}>
        <caption className={styles.srOnly}>Identification history</caption>
        <thead>
          <tr>
            <th scope="col">Status</th>
            <th scope="col">Track</th>
            <th scope="col">Confidence</th>
            <th scope="col">Duration</th>
            <th scope="col">Size</th>
            <th scope="col">Time</th>
          </tr>
        </thead>
        <tbody>
          {isLoading ? (
            Array.from({ length: SKELETONS }, (_, i) => (
              <tr key={i} className={styles.skeletonRow}>
                <td><div className={styles.skeleton} style={{ width: 72 }} /></td>
                <td>
                  <div className={styles.skeleton} style={{ width: 140, marginBottom: 4 }} />
                  <div className={styles.skeleton} style={{ width: 90 }} />
                </td>
                <td><div className={styles.skeleton} style={{ width: 80 }} /></td>
                <td><div className={styles.skeleton} style={{ width: 44 }} /></td>
                <td><div className={styles.skeleton} style={{ width: 52 }} /></td>
                <td><div className={styles.skeleton} style={{ width: 96 }} /></td>
              </tr>
            ))
          ) : !items.length ? (
            <tr>
              <td colSpan={6} className={styles.empty}>No identifications yet</td>
            </tr>
          ) : (
            items.map(item => (
              <tr key={item.id} className={styles.row}>
                <td><StatusBadge status={item.status} /></td>
                <td>
                  {item.track ? (
                    <>
                      <div className={styles.trackName}>{item.track.title}</div>
                      <div className={styles.artist}>{item.track.artist}</div>
                    </>
                  ) : (
                    <span className={styles.noMatch}>No match</span>
                  )}
                </td>
                <td>
                  {item.confidence !== null
                    ? <Tooltip text="Confidence score returned by AcoustID"><ConfBar value={item.confidence} /></Tooltip>
                    : <span className={styles.muted}>—</span>}
                </td>
                <td className={styles.mono}>{formatDuration(item.audio_duration_seconds)}</td>
                <td className={styles.mono}>{formatFileSize(item.file_size_bytes)}</td>
                <td className={styles.muted}>{relativeTime(item.created_at)}</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
