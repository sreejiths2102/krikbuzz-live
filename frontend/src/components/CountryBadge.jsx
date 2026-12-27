export function CountryFlag({ code, className = 'h-4 w-6' }) {
  const key = (code || '').toUpperCase()

  if (key === 'IND') {
    return (
      <svg viewBox="0 0 24 16" className={`shrink-0 rounded-[4px] shadow-xs ring-1 ring-black/10 ${className}`} aria-hidden="true">
        <rect width="24" height="5.33" fill="#FF9933" />
        <rect y="5.33" width="24" height="5.34" fill="#FFFFFF" />
        <rect y="10.67" width="24" height="5.33" fill="#138808" />
        <circle cx="12" cy="8" r="1.8" fill="none" stroke="#000080" strokeWidth="0.8" />
        <circle cx="12" cy="8" r="0.45" fill="#000080" />
      </svg>
    )
  }

  if (key === 'AUS') {
    return (
      <svg viewBox="0 0 24 16" className={`shrink-0 rounded-[4px] shadow-xs ring-1 ring-black/10 ${className}`} aria-hidden="true">
        <rect width="24" height="16" fill="#012169" />
        <path d="M0 0h11v8H0z" fill="#012169" />
        <path d="M0 0l11 8M11 0L0 8" stroke="#FFFFFF" strokeWidth="1.5" />
        <path d="M0 0l11 8M11 0L0 8" stroke="#C8102E" strokeWidth="0.7" />
        <path d="M5.5 0v8M0 4h11" stroke="#FFFFFF" strokeWidth="2.4" />
        <path d="M5.5 0v8M0 4h11" stroke="#C8102E" strokeWidth="1.2" />
        <circle cx="5.5" cy="12" r="1.2" fill="#FFFFFF" />
        <circle cx="17.5" cy="4" r="0.8" fill="#FFFFFF" />
        <circle cx="20.5" cy="7.2" r="0.8" fill="#FFFFFF" />
        <circle cx="15.2" cy="7.8" r="0.8" fill="#FFFFFF" />
        <circle cx="17.8" cy="12" r="0.9" fill="#FFFFFF" />
      </svg>
    )
  }

  if (key === 'ENG') {
    return (
      <svg viewBox="0 0 24 16" className={`shrink-0 rounded-[4px] shadow-xs ring-1 ring-black/10 ${className}`} aria-hidden="true">
        <rect width="24" height="16" fill="#FFFFFF" />
        <rect x="10.2" width="3.6" height="16" fill="#CE1124" />
        <rect y="6.2" width="24" height="3.6" fill="#CE1124" />
      </svg>
    )
  }

  if (key === 'SL') {
    return (
      <svg viewBox="0 0 24 16" className={`shrink-0 rounded-[4px] shadow-xs ring-1 ring-black/10 ${className}`} aria-hidden="true">
        <rect width="24" height="16" fill="#FFBE29" />
        <rect x="1.5" y="1.5" width="3.5" height="13" fill="#00534E" />
        <rect x="5" y="1.5" width="3.5" height="13" fill="#EB7400" />
        <rect x="9.5" y="1.5" width="13" height="13" fill="#8D153A" />
        <circle cx="16" cy="8" r="2.6" fill="#FFBE29" />
      </svg>
    )
  }

  if (key === 'SA') {
    return (
      <svg viewBox="0 0 24 16" className={`shrink-0 rounded-[4px] shadow-xs ring-1 ring-black/10 ${className}`} aria-hidden="true">
        <rect width="24" height="8" fill="#DE3831" />
        <rect y="8" width="24" height="8" fill="#002395" />
        <path d="M0 0h4l7 5.5H24v5H11L4 16H0z" fill="#FFFFFF" />
        <path d="M0 0h2.5L10.5 6H24v4H10.5L2.5 16H0z" fill="#007A4D" />
        <path d="M0 2.5L7.2 8 0 13.5z" fill="#FFB612" />
        <path d="M0 4.2L5 8l-5 3.8z" fill="#000000" />
      </svg>
    )
  }

  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-[4px] bg-[#0A5C40] px-1 text-[9px] font-extrabold text-white ${className}`}
      aria-hidden="true"
    >
      {(code || 'INT').slice(0, 3).toUpperCase()}
    </span>
  )
}

const COUNTRY_BADGE_STYLES = {
  IND: 'bg-[#EFF6FF] text-[#1D4ED8] ring-1 ring-blue-200/80',
  AUS: 'bg-[#FEF9C3] text-[#854D0E] ring-1 ring-amber-200/80',
  ENG: 'bg-[#FFF1F2] text-[#BE123C] ring-1 ring-rose-200/80',
  SL: 'bg-[#F0F9FF] text-[#0369A1] ring-1 ring-sky-200/80',
  SA: 'bg-[#DFF6EC] text-[#065F46] ring-1 ring-emerald-200/80',
}

export default function CountryBadge({ code, size = 'md' }) {
  const key = (code || '').toUpperCase()
  const style = COUNTRY_BADGE_STYLES[key] || 'bg-slate-100 text-slate-700 ring-1 ring-slate-200'
  const dims = size === 'sm' ? 'h-8 w-8' : 'h-10 w-10'

  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-full ${dims} ${style}`}
    >
      <CountryFlag code={key} className={size === 'sm' ? 'h-3.5 w-5' : 'h-4 w-6'} />
    </span>
  )
}
