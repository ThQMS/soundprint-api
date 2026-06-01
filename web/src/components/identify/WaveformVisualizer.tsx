import clsx from 'clsx'
import styles from './WaveformVisualizer.module.css'

const SVG_H = 64
const BAR_W = 7
const GAP   = 3
const SVG_W = 80 * (BAR_W + GAP) - GAP  // 797

interface Props {
  data: number[]
  animating: boolean
}

export function WaveformVisualizer({ data, animating }: Props) {
  return (
    <div className={styles.wrapper}>
      <svg
        width="100%"
        height={SVG_H}
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {data.map((v, i) => {
          const h = Math.max(3, v * (SVG_H - 4))
          const x = i * (BAR_W + GAP)
          const y = (SVG_H - h) / 2
          return (
            <rect
              key={i}
              x={x}
              y={y}
              width={BAR_W}
              height={h}
              rx={1.5}
              className={clsx(styles.bar, animating ? styles.animating : styles.idle)}
              style={animating ? { animationDelay: `${i * 30}ms` } : undefined}
            />
          )
        })}
      </svg>
    </div>
  )
}
