import { useState } from 'react'
import { ExternalLink, Copy, Check } from 'lucide-react'
import styles from './ResultCard.module.css'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { Tooltip } from '../ui/Tooltip'
import { formatMs } from '../../lib/utils'
import type { IdentificationResponse } from '../../types/api.types'

interface Props {
  result: IdentificationResponse
  onReset: () => void
}

export function ResultCard({ result, onReset }: Props) {
  const { track, confidence, processing_ms } = result
  const [imgError, setImgError] = useState(false)
  const [copied, setCopied] = useState(false)

  if (!track) return null

  const coverUrl =
    track.musicbrainz_id && !imgError
      ? `https://coverartarchive.org/release-group/${track.musicbrainz_id}/front-250`
      : null

  const pct = confidence !== null ? Math.round(confidence * 100) : null

  function copyMbid() {
    if (!track!.musicbrainz_id) return
    navigator.clipboard.writeText(track!.musicbrainz_id).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  return (
    <div className={styles.card}>
      {/* cover */}
      <div className={styles.cover}>
        {coverUrl ? (
          <img
            src={coverUrl}
            alt={`Album cover for ${track.title}`}
            className={styles.coverImg}
            onError={() => setImgError(true)}
          />
        ) : (
          <span className={styles.coverFallback} aria-hidden="true">
            {track.artist.charAt(0).toUpperCase()}
          </span>
        )}
      </div>

      {/* info */}
      <div className={styles.info}>
        <div className={styles.topRow}>
          <Badge variant="success">Identified</Badge>
          {pct !== null && (
            <Tooltip text="Confidence score returned by AcoustID">
              <span className={styles.confidence}>{pct}% match</span>
            </Tooltip>
          )}
        </div>

        <div className={styles.title}>{track.title}</div>
        <div className={styles.artist}>{track.artist}</div>

        {(track.album || track.release_year) && (
          <div className={styles.album}>
            {[track.album, track.release_year].filter(Boolean).join(' · ')}
          </div>
        )}

        <hr className={styles.divider} />

        <dl className={styles.grid}>
          {track.isrc && (
            <>
              <dt>ISRC</dt>
              <dd>{track.isrc}</dd>
            </>
          )}
          {track.musicbrainz_id && (
            <>
              <dt>MusicBrainz</dt>
              <dd className={styles.mbRow}>
                <a
                  href={`https://musicbrainz.org/recording/${track.musicbrainz_id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={styles.mbLink}
                >
                  {track.musicbrainz_id.slice(0, 8)}…
                  <ExternalLink size={11} />
                </a>
                <Tooltip text={copied ? 'Copied!' : 'Copy ID'}>
                  <button
                    className={styles.copyBtn}
                    onClick={copyMbid}
                    aria-label="Copy MusicBrainz ID"
                  >
                    {copied ? <Check size={11} /> : <Copy size={11} />}
                  </button>
                </Tooltip>
              </dd>
            </>
          )}
          <dt>Processing</dt>
          <dd>{formatMs(processing_ms)}</dd>
        </dl>

        <Button variant="ghost" size="sm" onClick={onReset}>
          Identify another
        </Button>
      </div>
    </div>
  )
}
