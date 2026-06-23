import { useState, useEffect } from 'react'

const BARS = 80

export function useWebAudio(file: File | null) {
  const [waveform, setWaveform] = useState<number[]>([])
  const [duration, setDuration] = useState(0)

  useEffect(() => {
    if (!file) {
      // Intentional sync reset when the file is cleared; decoded waveform is
      // otherwise produced asynchronously below.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setWaveform([])
      setDuration(0)
      return
    }
    const ctx = new AudioContext()
    file.arrayBuffer()
      .then(buf => ctx.decodeAudioData(buf))
      .then(decoded => {
        const raw = decoded.getChannelData(0)
        const block = Math.floor(raw.length / BARS)
        const points = Array.from({ length: BARS }, (_, i) => {
          const slice = raw.slice(i * block, (i + 1) * block)
          return Math.max(...slice.map(Math.abs))
        })
        const max = Math.max(...points) || 1
        setWaveform(points.map(v => v / max))
        setDuration(decoded.duration)
      })
      .catch(() => { /* silently ignore decode errors */ })
    return () => { ctx.close() }
  }, [file])

  return { waveform, duration }
}
