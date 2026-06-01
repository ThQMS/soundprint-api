import styles from './TopArtistsList.module.css'

interface Item {
  name: string
  subtext?: string
  count: number
}

interface Props {
  title: string
  items: Item[]
}

export function TopArtistsList({ title, items }: Props) {
  const max = items[0]?.count ?? 1

  return (
    <div className={styles.wrapper}>
      <div className={styles.title}>{title}</div>
      <ol className={styles.list}>
        {items.map((item, i) => {
          const pct = (item.count / max) * 100
          const opacity = 1 - (i / items.length) * 0.55
          return (
            <li key={item.name + i} className={styles.item}>
              <span className={styles.rank}>{i + 1}</span>
              <div className={styles.info}>
                <div className={styles.nameRow}>
                  <span className={styles.name}>{item.name}</span>
                  <span className={styles.count}>{item.count}</span>
                </div>
                {item.subtext && (
                  <span className={styles.subtext}>{item.subtext}</span>
                )}
                <div className={styles.barTrack}>
                  <div
                    className={styles.bar}
                    style={{ width: `${pct}%`, opacity }}
                  />
                </div>
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
