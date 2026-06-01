import { useState, useEffect } from 'react'
import { Outlet } from 'react-router-dom'
import clsx from 'clsx'
import { Header } from './Header'
import styles from './Layout.module.css'
import { api } from '../../lib/api'

type APIStatus = 'healthy' | 'degraded' | 'unhealthy' | null

export function Layout() {
  const [apiStatus, setApiStatus] = useState<APIStatus>(null)
  const [isOnline, setIsOnline] = useState(navigator.onLine)

  useEffect(() => {
    api.health()
      .then((d: any) => setApiStatus(d?.status ?? 'healthy'))
      .catch(() => setApiStatus('unhealthy'))
  }, [])

  useEffect(() => {
    const up   = () => setIsOnline(true)
    const down = () => setIsOnline(false)
    window.addEventListener('online',  up)
    window.addEventListener('offline', down)
    return () => {
      window.removeEventListener('online',  up)
      window.removeEventListener('offline', down)
    }
  }, [])

  const showDegraded = isOnline && apiStatus !== null && apiStatus !== 'healthy'

  return (
    <div className={styles.root}>
      <Header />

      {!isOnline && (
        <div className={clsx(styles.banner, styles.bannerOffline)} role="alert">
          You are offline — some features may be unavailable
        </div>
      )}
      {showDegraded && (
        <div className={clsx(styles.banner, styles.bannerDegraded)} role="status">
          API is currently {apiStatus} — responses may be slower than usual
        </div>
      )}

      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  )
}
