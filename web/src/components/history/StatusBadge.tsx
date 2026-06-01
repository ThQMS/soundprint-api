import { Badge, statusToBadge } from '../ui/Badge'

interface Props {
  status: string
}

const LABEL: Record<string, string> = {
  identified: 'Identificado',
  not_found:  'Não encontrado',
  error:      'Erro',
}

export function StatusBadge({ status }: Props) {
  return (
    <Badge variant={statusToBadge(status)}>
      {LABEL[status] ?? status}
    </Badge>
  )
}
