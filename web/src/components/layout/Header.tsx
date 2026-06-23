import { NavLink } from 'react-router-dom'
import { Music2, GitBranch } from 'lucide-react'
import styles from './Header.module.css'
import { Badge } from '../ui/Badge'
import { APP_NAME, APP_VERSION, GITHUB_URL } from '../../lib/constants'

export function Header() {
  function navClass({ isActive }: { isActive: boolean }) {
    return isActive ? `${styles.navLink} ${styles.active}` : styles.navLink
  }

  return (
    <header className={styles.header}>
      <NavLink to="/" className={styles.logo}>
        <Music2 size={20} color="var(--accent)" />
        {APP_NAME}
      </NavLink>

      <nav className={styles.nav}>
        <NavLink to="/"        end className={navClass}>Identify</NavLink>
        <NavLink to="/history"     className={navClass}>History</NavLink>
        <NavLink to="/stats"       className={navClass}>Stats</NavLink>
      </nav>

      <div className={styles.right}>
        <Badge variant="neutral">{APP_VERSION}</Badge>
        <a
          href={GITHUB_URL}
          target="_blank"
          rel="noopener noreferrer"
          className={styles.github}
          aria-label="GitHub"
        >
          <GitBranch size={18} />
        </a>
      </div>
    </header>
  )
}
