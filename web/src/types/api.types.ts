export interface TrackResponse {
  title: string
  artist: string
  album: string | null
  release_year: number | null
  isrc: string | null
  musicbrainz_id: string | null
}

export interface IdentificationResponse {
  status: 'identified' | 'not_found' | 'error'
  confidence: number | null
  track: TrackResponse | null
  processing_ms: number
  request_id: string
}

export interface HistoryItem {
  id: string
  status: 'identified' | 'not_found' | 'error'
  track: TrackResponse | null
  confidence: number | null
  processing_ms: number
  file_size_bytes: number
  audio_duration_seconds: number | null
  created_at: string
}

export interface HistoryResponse {
  items: HistoryItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy'
  checks: Record<string, boolean>
  version: string
}

export interface StatsResponse {
  total_identifications: number
  identified_today: number
  identified_this_week: number
  success_rate: number
  avg_processing_ms: number
  top_artists: Array<{ artist: string; count: number }>
  top_tracks: Array<{ title: string; artist: string; count: number }>
  daily_volume: Array<{ date: string; count: number; identified: number }>
}
