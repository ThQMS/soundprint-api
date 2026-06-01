import { SearchX } from 'lucide-react'
import styles from './NotFoundCard.module.css'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'

interface Props {
  onReset: () => void
}

export function NotFoundCard({ onReset }: Props) {
  return (
    <div className={styles.card}>
      <SearchX size={44} className={styles.icon} />
      <div className={styles.title}>No match found</div>
      <Badge variant="warning">not found</Badge>
      <ul className={styles.tips}>
        <li>Use a clip with clear audio — at least 10 s of music</li>
        <li>Avoid heavy background noise or distortion</li>
        <li>Make sure the file isn't corrupted or silent</li>
        <li>Try a different segment of the track</li>
      </ul>
      <Button variant="ghost" size="sm" onClick={onReset}>
        Try again
      </Button>
    </div>
  )
}
