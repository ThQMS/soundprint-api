import { useEffect } from 'react'
import styles from './HistoryPage.module.css'
import { HistoryTable } from '../components/history/HistoryTable'
import { HistoryFilters } from '../components/history/HistoryFilters'
import { PaginationBar } from '../components/history/PaginationBar'
import { useHistory } from '../hooks/useHistory'
import { DEFAULT_PAGE_SIZE } from '../lib/constants'

export function HistoryPage() {
  const { data, isLoading, error, page, filters, setPage, setFilters } = useHistory()

  useEffect(() => {
    document.title = 'History · soundprint'
  }, [])

  return (
    <div className={styles.page}>
      <div className={styles.pageHeader}>
        <h1 className={styles.heading}>History</h1>
        <p className={styles.sub}>All identification requests.</p>
      </div>

      <HistoryFilters filters={filters} onChange={setFilters} />

      <div className={styles.tableCard}>
        <HistoryTable items={data?.items ?? []} isLoading={isLoading} />
        {!isLoading && !!data?.total && (
          <PaginationBar
            page={page}
            total={data.total}
            pageSize={DEFAULT_PAGE_SIZE}
            onPage={setPage}
          />
        )}
      </div>

      {error && <p className={styles.error} role="alert">{error}</p>}
    </div>
  )
}
