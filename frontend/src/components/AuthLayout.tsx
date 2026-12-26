import type { ReactNode } from 'react'
import { AuthLogo } from './AuthLogo'
import './auth.css'

type Props = {
  title: string
  description: string
  compact?: boolean
  children: ReactNode
}

/** Khung chung của trang đăng nhập và trang đăng ký. */
export function AuthLayout({
  title,
  description,
  compact = false,
  children,
}: Props) {
  return (
    <main className={compact ? 'bbauth bbauth--compact' : 'bbauth'}>
      <div className="bbauth-bars" aria-hidden="true">
        <span className="bbauth-bar bbauth-bar--outer bbauth-bar--left" />
        <span className="bbauth-bar bbauth-bar--accent bbauth-bar--left" />
        <span className="bbauth-bar bbauth-bar--inner bbauth-bar--left" />
        <span className="bbauth-bar bbauth-bar--inner bbauth-bar--right" />
        <span className="bbauth-bar bbauth-bar--accent bbauth-bar--right" />
        <span className="bbauth-bar bbauth-bar--outer bbauth-bar--right" />
      </div>
      <div className="bbauth-card">
        <AuthLogo />
        <div className="bbauth-heading">
          <h1 className="bbauth-title">{title}</h1>
          <p className="bbauth-description">{description}</p>
        </div>
        {children}
      </div>
    </main>
  )
}
