import { Badge } from '../ui/Badge'
import type { BadgeVariant } from '../ui/Badge'

interface Props {
  status: string
}

const LABEL: Record<string, string> = {
  identified: 'Identificado',
  not_found:  'Não encontrado',
  error:      'Erro',
}

function statusToBadge(status: string): BadgeVariant {
  if (status === 'identified') return 'success'
  if (status === 'not_found') return 'warning'
  if (status === 'error') return 'error'
  return 'neutral'
}

export function StatusBadge({ status }: Props) {
  return (
    <Badge variant={statusToBadge(status)}>
      {LABEL[status] ?? status}
    </Badge>
  )
}
