import { useEffect, useRef, useState } from 'react'
import { login, signup } from '../api/client'

export default function AuthModal({ isOpen, onClose, onSuccess }) {
  const [mode, setMode] = useState('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const firstInputRef = useRef(null)

  useEffect(() => {
    if (!isOpen) return undefined

    setError('')
    const focusTimer = window.setTimeout(() => {
      firstInputRef.current?.focus()
    }, 0)

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose?.()
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => {
      window.clearTimeout(focusTimer)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [isOpen, mode, onClose])

  if (!isOpen) return null

  const switchMode = (nextMode) => {
    setMode(nextMode)
    setError('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setSubmitting(true)

    try {
      const data =
        mode === 'login'
          ? await login({ email: email.trim(), password })
          : await signup({ name: name.trim(), email: email.trim(), password })

      setName('')
      setEmail('')
      setPassword('')
      onSuccess?.(data.user, data.token)
      onClose?.()
    } catch (err) {
      setError(err?.message || 'Authentication failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#030E1C]/55 p-4 backdrop-blur-sm"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose?.()
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-modal-title"
        className="w-full max-w-sm overflow-hidden rounded-[28px] bg-white shadow-[0_24px_60px_rgba(3,14,28,0.28)]"
      >
        {/* Subtle navy header strip inside modal */}
        <div className="stadium-header px-6 pb-5 pt-5 text-white">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-lg font-extrabold italic tracking-tight">
                <span className="text-white">Krik</span>
                <span className="text-[#34D399]">buzz</span>
              </p>
              <h2 id="auth-modal-title" className="mt-1.5 text-xl font-extrabold text-white">
                {mode === 'login' ? 'Welcome back' : 'Join Krikbuzz Live'}
              </h2>
              <p className="mt-0.5 text-xs text-slate-300">
                {mode === 'login'
                  ? 'Sign in to predict overs and chat with fans.'
                  : 'Create a free fan account in seconds.'}
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close authentication modal"
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white transition hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-[#34D399]"
            >
              ✕
            </button>
          </div>
        </div>

        <div className="p-6">
          {/* Pill segmented switcher */}
          <div
            role="tablist"
            aria-label="Authentication mode"
            className="relative grid grid-cols-2 rounded-full bg-[#EDF2F7] p-1.5"
          >
            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-1.5 top-1.5 w-[calc((100%-12px)/2)] rounded-full bg-[#0A5C40] shadow-[0_4px_12px_rgba(10,92,64,0.28)] transition-transform duration-200 ease-out"
              style={{
                left: '6px',
                transform: mode === 'login' ? 'translateX(0%)' : 'translateX(100%)',
              }}
            />
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'login'}
              onClick={() => switchMode('login')}
              className={`relative z-10 rounded-full py-2 text-xs font-bold transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#0A5C40] ${
                mode === 'login' ? 'text-white' : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Login
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'signup'}
              onClick={() => switchMode('signup')}
              className={`relative z-10 rounded-full py-2 text-xs font-bold transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#0A5C40] ${
                mode === 'signup' ? 'text-white' : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Sign Up
            </button>
          </div>

          <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
            {mode === 'signup' && (
              <div>
                <label htmlFor="auth-name" className="mb-1.5 block text-xs font-bold text-[#334155]">
                  Name
                </label>
                <input
                  ref={firstInputRef}
                  id="auth-name"
                  type="text"
                  required
                  autoComplete="name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Virat Fan"
                  className="w-full rounded-2xl border border-slate-200 bg-[#F4F7FA] px-4 py-2.5 text-sm text-[#0F172A] placeholder-[#94A3B8] transition focus:border-[#0A5C40] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="mb-1.5 block text-xs font-bold text-[#334155]">
                Email
              </label>
              <input
                ref={mode === 'login' ? firstInputRef : undefined}
                id="auth-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="fan@example.com"
                className="w-full rounded-2xl border border-slate-200 bg-[#F4F7FA] px-4 py-2.5 text-sm text-[#0F172A] placeholder-[#94A3B8] transition focus:border-[#0A5C40] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="mb-1.5 block text-xs font-bold text-[#334155]">
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={mode === 'signup' ? 6 : 1}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'signup' ? 'At least 6 characters' : 'Your password'}
                className="w-full rounded-2xl border border-slate-200 bg-[#F4F7FA] px-4 py-2.5 text-sm text-[#0F172A] placeholder-[#94A3B8] transition focus:border-[#0A5C40] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-2xl bg-rose-50 px-3.5 py-2.5 text-xs font-semibold text-rose-700 ring-1 ring-rose-200"
              >
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="kb-btn-primary w-full py-3 text-sm shadow-[0_8px_20px_rgba(10,92,64,0.28)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting
                ? mode === 'login'
                  ? 'Signing in...'
                  : 'Creating account...'
                : mode === 'login'
                  ? 'Sign In'
                  : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
