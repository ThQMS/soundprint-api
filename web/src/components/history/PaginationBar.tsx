import styles from './PaginationBar.module.css'
import { Button } from '../ui/Button'
import { ChevronLeft, ChevronRight } from 'lucide-react'

interface Props {
  page: number
  total: number
  pageSize: number
  onPage: (p: number) => void
}

export function PaginationBar({ page, total, pageSize, onPage }: Props) {
  if (!total) return null
  const totalPages = Math.ceil(total / pageSize)
  const from = (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, total)

  return (
    <div className={styles.bar}>
      <span className={styles.info}>
        Showing {from}–{to} of {total}
      </span>
      <span className={styles.pages}>Page {page} of {totalPages}</span>
      <div className={styles.controls}>
        <Button
          variant="ghost"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
          aria-label="Previous page"
        >
          <ChevronLeft size={14} />
          Prev
        </Button>
        <Button
          variant="ghost"
          size="sm"
          disabled={page >= totalPages}
          onClick={() => onPage(page + 1)}
          aria-label="Next page"
        >
          Next
          <ChevronRight size={14} />
        </Button>
      </div>
    </div>
  )
}
