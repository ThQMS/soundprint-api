import styles from './HistoryFilters.module.css'
import { Button } from '../ui/Button'
import type { HistoryFilters } from '../../hooks/useHistory'

interface Props {
  filters: HistoryFilters
  onChange: (f: Partial<HistoryFilters>) => void
}

export function HistoryFilters({ filters, onChange }: Props) {
  const hasFilters = !!(filters.status || filters.dateFrom || filters.dateTo)

  return (
    <div className={styles.row}>
      <select
        className={styles.select}
        value={filters.status}
        onChange={e => onChange({ status: e.target.value })}
      >
        <option value="">All statuses</option>
        <option value="identified">Identified</option>
        <option value="not_found">Not Found</option>
        <option value="error">Error</option>
      </select>

      <div className={styles.dateGroup}>
        <label className={styles.label}>From</label>
        <input
          type="datetime-local"
          className={styles.input}
          value={filters.dateFrom}
          onChange={e => onChange({ dateFrom: e.target.value })}
        />
      </div>

      <div className={styles.dateGroup}>
        <label className={styles.label}>To</label>
        <input
          type="datetime-local"
          className={styles.input}
          value={filters.dateTo}
          onChange={e => onChange({ dateTo: e.target.value })}
        />
      </div>

      {hasFilters && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onChange({ status: '', dateFrom: '', dateTo: '' })}
        >
          Clear
        </Button>
      )}
    </div>
  )
}
