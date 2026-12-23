import type { ReactNode } from 'react'
import { Brand } from './Brand'

/** Khung chung của trang đăng nhập và trang đăng ký. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="login-page">
      <section className="login-story">
        <Brand />
        <div className="story-copy">
          <h1>
            Từ cuộc họp
            <br />
            đến việc cần làm.
          </h1>
          <p>Nghe lại, chỉnh sửa và lưu những điều quan trọng.</p>
          <div className="story-wave" aria-hidden="true">
            {Array.from({ length: 63 }, (_, i) => (
              <i
                key={i}
                className={i > 22 && i < 33 ? 'heard' : ''}
                style={{
                  height: `${16 + Math.abs(Math.sin(i * 1.71) * Math.cos(i * 0.23)) * 94}px`,
                }}
              />
            ))}
          </div>
        </div>
        <span className="story-caption">
          Vietnamese Meeting Minutes Assistant
        </span>
      </section>
      <section className="login-form-zone">{children}</section>
    </main>
  )
}
