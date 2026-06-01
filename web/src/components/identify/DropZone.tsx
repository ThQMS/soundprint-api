import React, { useRef, useState } from 'react'
import { UploadCloud, FileMusic, AlertCircle } from 'lucide-react'
import clsx from 'clsx'
import styles from './DropZone.module.css'
import { WaveformVisualizer } from './WaveformVisualizer'
import { Button } from '../ui/Button'
import { useWebAudio } from '../../hooks/useWebAudio'
import { isValidAudioFile } from '../../lib/utils'
import { ACCEPTED_EXT, MAX_FILE_SIZE_MB } from '../../lib/constants'

interface Props {
  onFile: (file: File) => void
  isUploading: boolean
  error?: string
}

type Status = 'idle' | 'dragging' | 'selected' | 'uploading' | 'error'

function formatSize(bytes: number): string {
  return bytes < 1_000_000
    ? `${Math.round(bytes / 1000)} KB`
    : `${(bytes / 1_000_000).toFixed(1)} MB`
}

export function DropZone({ onFile, isUploading, error }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)

  const { waveform } = useWebAudio(file)

  const status: Status =
    isUploading           ? 'uploading'
    : error && file       ? 'error'
    : localError          ? 'error'
    : file                ? 'selected'
    : dragging            ? 'dragging'
    : 'idle'

  const errorMsg = error ?? localError

  function accept(f: File) {
    const { valid, error: err } = isValidAudioFile(f)
    if (!valid) {
      setLocalError(err ?? 'Arquivo inválido')
      setFile(null)
      return
    }
    setLocalError(null)
    setFile(f)
  }

  function reset() {
    setFile(null)
    setLocalError(null)
    if (inputRef.current) inputRef.current.value = ''
  }

  function onDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files[0]
    if (f) accept(f)
  }

  const interactable = status === 'idle' || status === 'dragging'

  function handleZoneClick() {
    if (interactable) inputRef.current?.click()
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (interactable && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault()
      inputRef.current?.click()
    }
  }

  return (
    <>
      <div
        className={clsx(
          styles.zone,
          status === 'dragging'  && styles.dragging,
          status === 'selected'  && styles.selected,
          status === 'uploading' && styles.uploading,
          status === 'error'     && styles.error,
        )}
        role={interactable ? 'button' : undefined}
        tabIndex={interactable ? 0 : undefined}
        aria-busy={isUploading || undefined}
        onClick={handleZoneClick}
        onKeyDown={handleKeyDown}
        onDragOver={e => { e.preventDefault(); if (!isUploading) setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        {(status === 'idle' || status === 'dragging') && (
          <>
            <UploadCloud
              size={40}
              className={clsx(styles.icon, status === 'dragging' && styles.iconAccent)}
            />
            <span className={styles.label}>
              {status === 'dragging' ? 'Drop to select' : 'Drag & drop or click to select'}
            </span>
            {status === 'idle' && (
              <span className={styles.sub}>{ACCEPTED_EXT} · max {MAX_FILE_SIZE_MB} MB</span>
            )}
          </>
        )}

        {(status === 'selected' || status === 'uploading') && file && (
          <>
            <div className={styles.fileRow}>
              <FileMusic size={18} className={styles.iconAccent} />
              <span className={styles.fileName}>{file.name}</span>
              <span className={styles.fileMeta}>
                {file.name.split('.').pop()?.toUpperCase()} · {formatSize(file.size)}
              </span>
            </div>
            {waveform.length > 0 && (
              <div className={styles.waveWrap}>
                <WaveformVisualizer data={waveform} animating={status === 'uploading'} />
              </div>
            )}
            {status === 'uploading' ? (
              <span className={styles.analyzing}>Analyzing</span>
            ) : (
              <div className={styles.actions} onClick={e => e.stopPropagation()}>
                <Button size="sm" onClick={() => onFile(file)}>Identify</Button>
                <Button size="sm" variant="ghost" onClick={reset}>Clear</Button>
              </div>
            )}
          </>
        )}

        {status === 'error' && (
          <>
            <AlertCircle size={28} className={styles.iconError} />
            <span className={styles.errorMsg} role="alert">{errorMsg}</span>
            <div onClick={e => e.stopPropagation()}>
              <Button size="sm" variant="danger" onClick={reset}>Try again</Button>
            </div>
          </>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        style={{ display: 'none' }}
        accept={ACCEPTED_EXT.replace(/\s/g, '')}
        onChange={e => { const f = e.target.files?.[0]; if (f) accept(f) }}
      />
    </>

)
}
