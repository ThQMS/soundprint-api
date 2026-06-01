import { useEffect } from 'react'
import { Activity, CheckCircle2, Timer, Zap, RotateCcw } from 'lucide-react'
import clsx from 'clsx'
import styles from './StatsPage.module.css'
import { MetricCard } from '../components/stats/MetricCard'
import { VolumeChart } from '../components/stats/VolumeChart'
import { TopArtistsList } from '../components/stats/TopArtistsList'
import { Spinner } from '../components/ui/Spinner'
import { Button } from '../components/ui/Button'
import { useStats } from '../hooks/useStats'
import { formatMs } from '../lib/utils'

export function StatsPage() {
  const { data, isLoading, error, refetch } = useStats()

  useEffect(() => {
    document.title = 'Stats · soundprint'
  }, [])

  if (!data && isLoading) {
    return (
      <div className={styles.loadingPage}>
        <Spinner size="lg" />
      </div>
    )
  }

  if (error && !data) {
    return <p className={styles.errorMsg}>{error}</p>
  }

  if (!data) return null

  const topArtists = data.top_artists.map(a => ({ name: a.artist, count: a.count }))
  const topTracks  = data.top_tracks.map(t => ({ name: t.title, subtext: t.artist, count: t.count }))

  return (
    <div className={styles.page}>
      <div className={styles.pageHeader}>
        <div>
          <h1 className={styles.heading}>Stats</h1>
          <p className={styles.sub}>Summary of all processed identification requests.</p>
        </div>
        <Button variant="ghost" size="sm" onClick={refetch} disabled={isLoading}>
          <RotateCcw size={14} className={clsx(isLoading && styles.spinning)} />
          Refresh
        </Button>
      </div>

      <div className={styles.metricsGrid}>
        <MetricCard
          label="Total"
          value={data.total_identifications.toLocaleString()}
          icon={Activity}
        />
        <MetricCard
          label="Success rate"
          value={`${(data.success_rate * 100).toFixed(1)}%`}
          icon={CheckCircle2}
        />
        <MetricCard
          label="Avg latency"
          value={formatMs(data.avg_processing_ms)}
          subtext="per request"
          icon={Timer}
        />
        <MetricCard
          label="Today"
          value={data.identified_today.toLocaleString()}
          subtext={`${data.identified_this_week.toLocaleString()} this week`}
          icon={Zap}
        />
      </div>

      <VolumeChart
        data={data.daily_volume}
        title="Identification volume — last 14 days"
      />

      <div className={styles.listsGrid}>
        <TopArtistsList title="Top Artists" items={topArtists} />
        <TopArtistsList title="Top Tracks"  items={topTracks}  />
      </div>

      <p className={styles.footer}>Refreshes automatically every 60 seconds</p>
    </div>
  )
}
