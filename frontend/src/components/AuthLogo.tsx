export function AuthLogo() {
  return (
    <div className="bbauth-logo">
      <svg
        width="46"
        height="46"
        viewBox="0 0 46 46"
        aria-hidden="true"
        focusable="false"
      >
        <rect width="46" height="46" rx="12" fill="#202226" />
        <path
          d="M13 20v6M18 12v22M23 16v14M28 19v8M33 16v14"
          stroke="#FFFFFF"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
      <span className="bbauth-logo__name">Biên bản</span>
    </div>
  )
}
