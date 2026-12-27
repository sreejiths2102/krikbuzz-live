function NavIcon({ id, active }) {
  const cls = 'h-5 w-5'

  if (id === 'feed') {
    return active ? (
      <svg viewBox="0 0 24 24" fill="currentColor" className={cls} aria-hidden="true">
        <path d="M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9Zm0 3.5a5.5 5.5 0 0 1 4.9 3 1 1 0 1 1-1.8.9 3.5 3.5 0 0 0-6.2 0 1 1 0 0 1-1.8-.9 5.5 5.5 0 0 1 4.9-3Zm0 4a1.75 1.75 0 1 1-1.75 1.75A1.75 1.75 0 0 1 12 10.5Z" />
      </svg>
    ) : (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className={cls} aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M8.5 14.5c1-2.5 2-4 3.5-4s2.5 1.5 3.5 4" />
        <circle cx="12" cy="12" r="1.5" />
      </svg>
    )
  }

  if (id === 'predict') {
    return active ? (
      <svg viewBox="0 0 24 24" fill="currentColor" className={cls} aria-hidden="true">
        <rect x="4" y="12" width="4" height="8" rx="1.5" />
        <rect x="10" y="5" width="4" height="15" rx="1.5" />
        <rect x="16" y="9" width="4" height="11" rx="1.5" />
      </svg>
    ) : (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className={cls} aria-hidden="true">
        <rect x="4" y="12" width="4" height="8" rx="1.2" />
        <rect x="10" y="5" width="4" height="15" rx="1.2" />
        <rect x="16" y="9" width="4" height="11" rx="1.2" />
      </svg>
    )
  }

  if (id === 'chat') {
    return active ? (
      <svg viewBox="0 0 24 24" fill="currentColor" className={cls} aria-hidden="true">
        <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.2 3.8A1 1 0 0 1 4 19.05V5.5Z" />
      </svg>
    ) : (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className={cls} aria-hidden="true">
        <path d="M20 13.5a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 13.5v-8A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8Z" />
      </svg>
    )
  }

  return active ? (
    <svg viewBox="0 0 24 24" fill="currentColor" className={cls} aria-hidden="true">
      <path d="M12 2.5 14.3 9l6.7 2.2-6.7 2.3L12 20l-2.3-6.5L3 11.2 9.7 9 12 2.5Z" />
      <circle cx="19" cy="5" r="1.5" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" className={cls} aria-hidden="true">
      <path d="M12 3 14.1 9.1 20 11.2l-5.9 2.1L12 19.5l-2.1-6.2L4 11.2l5.9-2.1L12 3Z" />
      <path d="M19 4v3M17.5 5.5h3" />
    </svg>
  )
}

export default function BottomNav({
  tabs,
  activeTab,
  onSelect,
  onKeyDown,
  unreadChat = 0,
}) {
  return (
    <nav
      aria-label="Primary match navigation"
      className="fixed bottom-3 left-1/2 z-30 w-[calc(100%-24px)] max-w-md -translate-x-1/2 lg:hidden"
    >
      <div
        role="tablist"
        aria-label="Match centre sections"
        className="grid grid-cols-4 items-center rounded-[22px] bg-white px-2 py-2 shadow-[0_8px_30px_rgba(15,23,42,0.12)]"
      >
        {tabs.map((tab) => {
          const selected = activeTab === tab.id
          return (
            <button
              key={tab.id}
              id={`mobile-tab-${tab.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`mobile-panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onSelect(tab.id)}
              onKeyDown={(e) => onKeyDown?.(e, tabs, tab.id, onSelect)}
              className={`relative flex flex-col items-center justify-center gap-0.5 rounded-2xl px-1 py-1 text-[11px] font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] ${
                selected ? 'text-[#0A5C40]' : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              <span className="relative">
                <NavIcon id={tab.id} active={selected} />
                {tab.id === 'chat' && unreadChat > 0 && !selected && (
                  <span
                    aria-label={`${unreadChat} unread messages`}
                    className="tabular-score absolute -right-2 -top-1 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[#0A5C40] px-1 text-[9px] font-extrabold text-white"
                  >
                    {unreadChat > 9 ? '9+' : unreadChat}
                  </span>
                )}
              </span>
              <span className={selected ? 'font-bold' : 'font-semibold'}>
                {tab.label}
              </span>
              <span
                aria-hidden="true"
                className={`mt-0.5 h-[3px] w-7 rounded-full transition-opacity duration-200 ${
                  selected ? 'bg-[#0A5C40] opacity-100' : 'opacity-0'
                }`}
              />
            </button>
          )
        })}
      </div>
    </nav>
  )
}
