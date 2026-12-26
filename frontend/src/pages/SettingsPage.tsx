import { PhoneHeader, SymbolIcon } from '../components/PhoneUI'
import { usePhone } from '../components/usePhone'
import { usePhonePreference } from '../components/phonePreferences'
import { initials } from '../features/meetings/model'
import { Topbar } from '../components/Topbar'
import { useMe } from '../features/auth/useMe'
import { AppSection } from '../features/native/AppSection'
import { DeleteAccountSection } from '../features/auth/DeleteAccountSection'
import { accountDeletionAvailable } from '../api/capabilities'

export function SettingsPage() {
  const me = useMe()
  const phone = usePhone()
  const [dark, toggleDark] = usePhonePreference('dark')
  const [alerts, toggleAlerts] = usePhonePreference('alerts')
  const name = me.data?.user.display_name || 'Tài khoản'
  return (
    <>
      {!phone && <Topbar />}
      <main className="settings-page">
        {phone ? (
          <>
            <PhoneHeader title="Tài khoản" />
            <section className="phone-profile">
              <span className="phone-avatar">{initials(name)}</span>
              <h1>{name}</h1>
              <p>{me.data?.user.email}</p>
            </section>
            <h2>Cài đặt</h2>
            <div className="phone-options">
              <button role="switch" aria-checked={dark} onClick={toggleDark}>
                <SymbolIcon name="moon" size={23} />
                Chế độ tối
                <i />
              </button>
              <button
                role="switch"
                aria-checked={alerts}
                aria-description="Hiện số tin chưa đọc trên thanh điều hướng"
                onClick={toggleAlerts}
              >
                <SymbolIcon name="bell" size={23} />
                Thông báo
                <i />
              </button>
              <div>
                <SymbolIcon name="language" size={23} />
                Ngôn ngữ<span>Tiếng Việt</span>
              </div>
            </div>
            <Topbar />
          </>
        ) : (
          <>
            <header className="settings-intro">
              <h1>Cài đặt</h1>
              <p>Quản lý tài khoản và dữ liệu cuộc họp của bạn.</p>
            </header>
            <section
              className="settings-section"
              aria-labelledby="account-profile-heading"
            >
              <h2 id="account-profile-heading">Thông tin tài khoản</h2>
              <dl className="settings-profile">
                <div>
                  <dt>Tên hiển thị</dt>
                  <dd>{me.data?.user.display_name || 'Chưa có tên'}</dd>
                </div>
                <div>
                  <dt>Email</dt>
                  <dd>{me.data?.user.email}</dd>
                </div>
              </dl>
            </section>
          </>
        )}
        <AppSection />
        {me.data && (
          <DeleteAccountSection
            email={me.data.user.email}
            available={accountDeletionAvailable}
          />
        )}
      </main>
    </>
  )
}
