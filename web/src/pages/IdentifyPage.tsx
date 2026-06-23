import { useEffect, useState } from 'react'
import { UploadCloud, Fingerprint, Music2, AlertTriangle } from 'lucide-react'
import styles from './IdentifyPage.module.css'
import { DropZone } from '../components/identify/DropZone'
import { ResultCard } from '../components/identify/ResultCard'
import { NotFoundCard } from '../components/identify/NotFoundCard'
import { Card } from '../components/ui/Card'
import { useIdentify } from '../hooks/useIdentify'

const HOW_IT_WORKS = [
  {
    icon: UploadCloud,
    title: 'Upload',
    body: 'Drop an audio file — MP3, WAV, FLAC, OGG or M4A, up to 25 MB.',
  },
  {
    icon: Fingerprint,
    title: 'Fingerprint',
    body: 'An acoustic fingerprint is generated with Chromaprint / fpcalc.',
  },
  {
    icon: Music2,
    title: 'Match',
    body: 'The fingerprint is looked up in AcoustID and enriched with MusicBrainz metadata.',
  },
]

export function IdentifyPage() {
  const { state, result, error, rateLimitSeconds, identify, reset } = useIdentify()
  const [dropZoneKey, setDropZoneKey] = useState(0)
  const [countdown, setCountdown] = useState(0)

  useEffect(() => {
    document.title = 'Identify · soundprint'
  }, [])

  useEffect(() => {
    // Sync the countdown to the rate-limit value, then tick it down each second.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (rateLimitSeconds <= 0) { setCountdown(0); return }
    setCountdown(rateLimitSeconds)
    const id = setInterval(() => {
      setCountdown(c => {
        if (c <= 1) { clearInterval(id); return 0 }
        return c - 1
      })
    }, 1000)
    return () => clearInterval(id)
  }, [rateLimitSeconds])

  function handleReset() {
    reset()
    setDropZoneKey(k => k + 1)
  }

  const showError = state === 'error' && !rateLimitSeconds

  return (
    <div className={styles.page}>
      <div className={styles.hero}>
        <h1 className={styles.heading}>Music fingerprinting</h1>
        <p className={styles.sub}>
          Identify any song from an audio clip using acoustic fingerprinting.
        </p>
      </div>

      {countdown > 0 && (
        <div className={styles.rateLimit}>
          <AlertTriangle size={16} />
          Rate limited — try again in <strong>{countdown}s</strong>
        </div>
      )}

      <div className={styles.dropWrap}>
        <DropZone
          key={dropZoneKey}
          onFile={identify}
          isUploading={state === 'uploading'}
          error={showError ? (error ?? undefined) : undefined}
        />
      </div>

      {state === 'identified' && result && (
        <ResultCard result={result} onReset={handleReset} />
      )}

      {state === 'not_found' && (
        <NotFoundCard onReset={handleReset} />
      )}

      <section className={styles.howSection}>
        <h2 className={styles.howTitle}>How it works</h2>
        <div className={styles.howGrid}>
          {HOW_IT_WORKS.map(({ icon: Icon, title, body }) => (
            <Card key={title} className={styles.howCard}>
              <Icon size={22} className={styles.howIcon} />
              <div className={styles.howCardTitle}>{title}</div>
              <p className={styles.howCardBody}>{body}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  )
}
