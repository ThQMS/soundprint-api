import { ACCEPTED_EXT, MAX_FILE_SIZE_MB, MAX_FILE_SIZE_BYTES } from './constants'

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatMs(ms: number | null): string {
  if (ms === null) return '—'
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1_000_000) return `${Math.round(bytes / 1000)} KB`
  return `${(bytes / 1_000_000).toFixed(1)} MB`
}

export function relativeTime(iso: string): string {
  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  const diff = (new Date(iso).getTime() - Date.now()) / 1000
  const abs = Math.abs(diff)
  if (abs < 60)      return rtf.format(Math.round(diff), 'second')
  if (abs < 3600)    return rtf.format(Math.round(diff / 60), 'minute')
  if (abs < 86400)   return rtf.format(Math.round(diff / 3600), 'hour')
  if (abs < 2592000) return rtf.format(Math.round(diff / 86400), 'day')
  return rtf.format(Math.round(diff / 2592000), 'month')
}

export function isValidAudioFile(file: File): { valid: boolean; error?: string } {
  const ext = '.' + file.name.split('.').pop()?.toLowerCase()
  if (!ACCEPTED_EXT.split(', ').includes(ext)) {
    return { valid: false, error: `Formato não suportado: ${ext}` }
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return { valid: false, error: `Arquivo muito grande (máx ${MAX_FILE_SIZE_MB} MB)` }
  }
  return { valid: true }
}
