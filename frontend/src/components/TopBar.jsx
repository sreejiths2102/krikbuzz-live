function UserIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      className={className}
      aria-hidden="true"
    >
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20a8 8 0 0 1 16 0" />
    </svg>
  )
}

function LogoutIcon({ className = 'h-3.5 w-3.5' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <polyline points="16 17 21 12 16 7" />
      <line x1="21" y1="12" x2="9" y2="12" />
    </svg>
  )
}

export default function TopBar({
  user = null,
  onLogoClick,
  onOpenAuth,
  onLogout,
  onSimulate,
  simulating = false,
  showBowl = false,
}) {
  const isAdmin = user?.role === 'admin'

  return (
    <div className="flex items-center justify-between gap-3">
      {/* Italic bold Krikbuzz wordmark */}
      <button
        type="button"
        onClick={onLogoClick}
        aria-label="Krikbuzz Live home"
        className="rounded-xl px-1 py-0.5 text-left transition hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#34D399]"
      >
        <span className="text-2xl font-extrabold italic tracking-tight sm:text-[26px]">
          <span className="text-white">Krik</span>
          <span className="text-[#34D399]">buzz</span>
        </span>
      </button>

      {/* Right actions: optional admin Bowl + Login/User pill */}
      <div className="flex shrink-0 items-center gap-2">
        {isAdmin && showBowl && (
          <button
            type="button"
            onClick={onSimulate}
            disabled={simulating}
            className="inline-flex items-center gap-1 rounded-full bg-[#34D399] px-3.5 py-1.5 text-xs font-extrabold text-[#030E1C] shadow-sm transition hover:bg-[#6EE7B7] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#34D399] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {simulating ? '...' : 'Bowl'}
          </button>
        )}

        {user ? (
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#34D399]/60 bg-[#0B1E33]/85 py-1 pl-2.5 pr-1 backdrop-blur-md">
            <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#34D399]/15 text-[#34D399]">
              <UserIcon className="h-3.5 w-3.5" />
            </span>
            <span className="max-w-[82px] truncate text-xs font-semibold text-white sm:max-w-[120px]">
              {user.name}
            </span>
            {isAdmin && (
              <span className="rounded-full bg-[#FACC15] px-1.5 py-0.5 text-[9px] font-extrabold text-[#0F172A] uppercase">
                Admin
              </span>
            )}
            <button
              type="button"
              onClick={onLogout}
              aria-label="Log out"
              title="Log out"
              className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-white/10 text-white transition hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-[#34D399]"
            >
              <LogoutIcon />
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={onOpenAuth}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#34D399]/60 bg-[#0B1E33]/85 px-4 py-1.5 text-xs font-semibold text-white backdrop-blur-md transition hover:border-[#34D399] hover:bg-[#102945] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#34D399]"
          >
            <UserIcon className="h-3.5 w-3.5 text-white" />
            <span>Login</span>
          </button>
        )}
      </div>
    </div>
  )
}
