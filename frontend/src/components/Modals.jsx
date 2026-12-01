import { useEffect, useRef, useState } from 'react'
import { api, getStoredToken } from '../api/client'
import SampleFoodSvg from './SampleFoodSvg'

export function PingModal({ ngo, currentUser, onClose, onUnreadRefresh, showToast }) {
  const [thread, setThread] = useState(null)
  const [messages, setMessages] = useState([])
  const [wsStatus, setWsStatus] = useState('connecting')
  const [draft, setDraft] = useState('')
  const wsRef = useRef(null)
  const listEndRef = useRef(null)

  useEffect(() => {
    if (!ngo) {
      setThread(null)
      setMessages([])
      return
    }

    let cancelled = false
    let ws = null

    async function initChat() {
      setWsStatus('connecting')
      try {
        const createdThread = await api.createChatThread(ngo.id)
        if (cancelled) return
        setThread(createdThread)
        const history = await api.getChatMessages(createdThread.id)
        if (cancelled) return
        setMessages(history)
        onUnreadRefresh?.()

        const token = getStoredToken()
        if (!token) {
          setWsStatus('offline')
          return
        }
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const wsUrl = `${proto}//${window.location.host}/ws/chat/${createdThread.id}?token=${encodeURIComponent(token)}`
        ws = new WebSocket(wsUrl)
        wsRef.current = ws
        ws.onopen = () => {
          if (!cancelled) setWsStatus('live')
        }
        ws.onmessage = (evt) => {
          try {
            const incoming = JSON.parse(evt.data)
            setMessages((prev) =>
              prev.some((m) => m.id === incoming.id) ? prev : [...prev, incoming]
            )
          } catch {
            // ignore non-JSON frames
          }
        }
        ws.onclose = () => {
          if (!cancelled) setWsStatus('offline')
        }
        ws.onerror = () => {
          if (!cancelled) setWsStatus('offline')
        }
      } catch (err) {
        if (!cancelled) {
          setWsStatus('offline')
          showToast?.(err.message, 'sindoor')
        }
      }
    }

    initChat()

    return () => {
      cancelled = true
      if (ws) ws.close()
      wsRef.current = null
    }
  }, [ngo?.id])

  useEffect(() => {
    listEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  if (!ngo) return null

  async function sendMessage(text) {
    const clean = text.trim()
    if (!clean) return
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ body: clean }))
      setDraft('')
      return
    }
    if (thread) {
      try {
        const res = await fetch(`/api/chat/threads/${thread.id}/messages`, {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${getStoredToken() || ''}`,
          },
          body: JSON.stringify({ body: clean }),
        })
        if (res.ok) {
          const msg = await res.json()
          setMessages((prev) => (prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]))
          setDraft('')
        }
      } catch (err) {
        showToast?.(err.message, 'sindoor')
      }
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/50 p-4">
      <div className="w-full max-w-md bg-[#FAF8F5] rounded-2xl border-[1.5px] border-[#1A1D1A]/20 overflow-hidden flex flex-col">
        <div className="px-5 py-4 bg-[#1A1D1A] text-[#FAF8F5] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="font-display font-bold text-base">{ngo.name}</div>
            <span
              className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase ${
                wsStatus === 'live'
                  ? 'bg-[#1F6E43] text-white'
                  : 'bg-white/15 text-[#FAF8F5]/80'
              }`}
            >
              {wsStatus}
            </span>
          </div>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-white/15 text-xs font-semibold"
          >
            Close
          </button>
        </div>
        <div className="p-4 space-y-2.5 bg-[#F2EDE4] min-h-[200px] max-h-72 overflow-y-auto">
          {messages.map((m) => {
            const isMine = currentUser && m.sender_id === currentUser.id
            return isMine ? (
              <div key={m.id} className="flex justify-end">
                <div className="p-2.5 rounded-xl bg-[#1A1D1A] text-white text-xs max-w-[82%]">
                  {m.body}
                </div>
              </div>
            ) : (
              <div key={m.id} className="p-3 rounded-xl bg-white text-xs max-w-[85%]">
                <div className="text-[10px] font-bold text-[#1F6E43] mb-0.5">{m.sender_name}</div>
                <div>{m.body}</div>
              </div>
            )
          })}
          <div ref={listEndRef} />
        </div>
        <div className="p-3 bg-white border-t border-[#1A1D1A]/10 space-y-2">
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => sendMessage('I have 20 veg meals ready for pickup')}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white font-medium"
            >
              I have 20 veg meals ready
            </button>
            <button
              type="button"
              onClick={() => sendMessage('Can a volunteer pick up in 25 mins?')}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white font-medium"
            >
              Pickup in 25 mins?
            </button>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              sendMessage(draft)
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Write a live message..."
              className="flex-1 px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
            />
            <button
              type="submit"
              className="px-3.5 py-2 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
            >
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}

export function LightboxModal({ listing, onClose }) {
  if (!listing) return null
  const hasRealUpload = listing.photo_url && listing.photo_url.startsWith('/uploads/')
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/70 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#1A1D1A]/12 flex items-center justify-between">
          <span className="font-display font-bold text-base">
            {listing.food_name} ({listing.servings} servings)
          </span>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-[#F2EDE4] text-xs font-semibold"
          >
            Close
          </button>
        </div>
        <div className="w-full h-52 bg-[#F2EDE4]">
          {hasRealUpload ? (
            <img
              src={listing.photo_url}
              alt={listing.food_name}
              className="w-full h-full object-cover"
            />
          ) : (
            <SampleFoodSvg label={listing.food_name} />
          )}
        </div>
        <div className="p-4 text-xs font-semibold text-[#1F6E43]">✓ {listing.exif_summary}</div>
      </div>
    </div>
  )
}

export function RateModal({ listing, onClose, onSubmit }) {
  const [stars, setStars] = useState(5)
  const [comment, setComment] = useState('')
  if (!listing) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/55 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 overflow-hidden">
        <div className="px-5 py-4 border-b border-[#1A1D1A]/12 flex items-center justify-between">
          <h3 className="font-display font-bold text-lg">Rate this donor</h3>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-[#F2EDE4] text-xs font-semibold"
          >
            Close
          </button>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            onSubmit(listing, stars, comment.trim() || 'Clean, timely handover.')
          }}
          className="p-5 space-y-4"
        >
          <div className="flex items-center justify-between text-sm">
            <span>Overall food hygiene &amp; punctuality</span>
            <div className="flex gap-1">
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setStars(n)}
                  className={`text-xl ${n <= stars ? 'text-[#E59A1A]' : 'text-[#1A1D1A]/20'}`}
                >
                  ★
                </button>
              ))}
            </div>
          </div>
          <textarea
            rows={2}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Share handover feedback..."
            className="w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
          />
          <button
            type="submit"
            className="w-full py-3 rounded-xl bg-[#1F6E43] text-white text-sm font-semibold"
          >
            Submit NGO rating
          </button>
        </form>
      </div>
    </div>
  )
}

export function ReportModal({ listing, onClose, onSubmit }) {
  const [reason, setReason] = useState('Fake / prank listing')
  const [description, setDescription] = useState('')
  if (!listing) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/55 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border-[1.5px] border-[#C84B31]/40 overflow-hidden">
        <div className="px-5 py-4 bg-[#C84B31]/10 border-b border-[#C84B31]/20 flex items-center justify-between">
          <h3 className="font-display font-bold text-lg text-[#C84B31]">Report malicious user</h3>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-white text-xs font-semibold"
          >
            Close
          </button>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            onSubmit(listing, reason, description.trim())
          }}
          className="p-5 space-y-4"
        >
          <div className="text-xs text-[#5C615C]">
            Reporting: <strong className="text-[#1A1D1A]">{listing.donor_name}</strong> ({listing.batch_code})
          </div>
          <select
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full px-3 py-2.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-sm"
          >
            <option value="Fake / prank listing">Fake / prank listing</option>
            <option value="Spoiled or unsafe food">Spoiled or unsafe food</option>
            <option value="Wrong quantity / no-show">Wrong quantity / no-show</option>
          </select>
          <textarea
            rows={2}
            required
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe what happened..."
            className="w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
          />
          <button
            type="submit"
            className="w-full py-3 rounded-xl bg-[#C84B31] text-white text-sm font-semibold"
          >
            Submit safety report
          </button>
        </form>
      </div>
    </div>
  )
}

export function UpiModal({ isOpen, onClose, onConfirm }) {
  if (!isOpen) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/55 p-4">
      <div className="w-full max-w-sm bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 p-6 text-center space-y-4">
        <h3 className="font-display font-bold text-xl">Scan UPI QR</h3>
        <div className="mx-auto w-36 h-36 p-3 rounded-xl bg-[#F2EDE4] border border-[#1A1D1A]/15 flex items-center justify-center">
          <svg viewBox="0 0 64 64" className="w-full h-full">
            <rect x="4" y="4" width="18" height="18" fill="none" stroke="#1A1D1A" strokeWidth="4" />
            <rect x="10" y="10" width="6" height="6" fill="#1A1D1A" />
            <rect x="42" y="4" width="18" height="18" fill="none" stroke="#1A1D1A" strokeWidth="4" />
            <rect x="48" y="10" width="6" height="6" fill="#1A1D1A" />
            <rect x="4" y="42" width="18" height="18" fill="none" stroke="#1A1D1A" strokeWidth="4" />
            <rect x="10" y="48" width="6" height="6" fill="#1A1D1A" />
            <rect x="28" y="28" width="10" height="10" fill="#1F6E43" />
            <rect x="44" y="44" width="14" height="14" fill="#E59A1A" />
          </svg>
        </div>
        <div className="flex gap-2">
          <button
            onClick={onClose}
            className="flex-1 py-2.5 rounded-xl bg-[#F2EDE4] text-xs font-semibold"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="flex-1 py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
          >
            Confirm payment
          </button>
        </div>
      </div>
    </div>
  )
}

export function RoleModal({
  isOpen,
  currentUser,
  onClose,
  onSwitchRole,
  onEmailLogin,
  onAuthSuccess,
  showToast,
}) {
  const [mode, setMode] = useState('roles') // 'roles' | 'signin' | 'signup' | 'forgot'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [city, setCity] = useState('dehradun')
  const [otpStep, setOtpStep] = useState(false)
  const [otpCode, setOtpCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [devOtpHint, setDevOtpHint] = useState('')
  const [dpdpConsent, setDpdpConsent] = useState(true)

  if (!isOpen) return null
  const roles = [
    { role: 'donor', title: 'Donor (Aarav Rawat)', desc: 'Post surplus drops & complete offline e-KYC.' },
    { role: 'ngo', title: 'Verified NGO Coordinator', desc: 'Claim live batches, rate donors & report abuse.' },
    { role: 'admin', title: 'Safety Admin', desc: 'Approve partners, issue strikes & view audit logs.' },
  ]

  async function handleSignupStep1(e) {
    e.preventDefault()
    try {
      await api.register({ email: email.trim(), password, full_name: fullName.trim(), city })
      const otpRes = await api.requestOtp('register', email.trim())
      setDevOtpHint(otpRes.dev_otp ? `Dev OTP: ${otpRes.dev_otp}` : '')
      setOtpStep(true)
      showToast('Account created! Enter the 6-digit OTP to verify.', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleVerifySignupOtp(e) {
    e.preventDefault()
    try {
      const auth = await api.verifyOtp(email.trim(), otpCode.trim())
      setOtpStep(false)
      setOtpCode('')
      setDevOtpHint('')
      onAuthSuccess(auth)
      if (dpdpConsent) {
        api.grantConsent('account_profile').catch(() => {})
      }
      showToast('Account verified & signed in!', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleForgotStep1(e) {
    e.preventDefault()
    try {
      const otpRes = await api.requestOtp('reset_password', email.trim())
      setDevOtpHint(otpRes.dev_otp ? `Dev OTP: ${otpRes.dev_otp}` : '')
      setOtpStep(true)
      showToast('6-digit reset OTP sent.', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleResetSubmit(e) {
    e.preventDefault()
    try {
      const res = await api.resetPassword(email.trim(), otpCode.trim(), newPassword)
      setOtpStep(false)
      setOtpCode('')
      setNewPassword('')
      setDevOtpHint('')
      setMode('signin')
      showToast(res.message, 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/55 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-display font-bold text-xl">Account &amp; RBAC session</h3>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-[#F2EDE4] text-xs font-semibold"
          >
            Close
          </button>
        </div>

        <div className="grid grid-cols-4 gap-1 bg-[#F2EDE4] p-1 rounded-xl text-[11px] font-semibold">
          {[
            ['roles', 'Dev Roles'],
            ['signin', 'Sign In'],
            ['signup', 'Sign Up'],
            ['forgot', 'Reset'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setMode(key)
                setOtpStep(false)
                setDevOtpHint('')
              }}
              className={`py-1.5 rounded-lg transition-colors ${
                mode === key ? 'bg-[#1A1D1A] text-white' : 'text-[#5C615C]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {mode === 'roles' && (
          <div className="space-y-2">
            {roles.map((r) => (
              <button
                key={r.role}
                onClick={() => onSwitchRole(r.role)}
                className={`w-full text-left p-3 rounded-xl border-[1.5px] transition-colors ${
                  currentUser?.role === r.role
                    ? 'border-[#1F6E43] bg-[#1F6E43]/10'
                    : 'border-[#1A1D1A]/15 bg-[#FAF8F5] hover:border-[#1A1D1A]'
                }`}
              >
                <div className="text-sm font-bold text-[#1A1D1A]">{r.title}</div>
                <div className="text-xs text-[#5C615C] mt-0.5">{r.desc}</div>
              </button>
            ))}
          </div>
        )}

        {mode === 'signin' && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              onEmailLogin(email.trim(), password)
            }}
            className="space-y-3"
          >
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email address"
              className="w-full px-3 py-2.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
            />
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password"
              className="w-full px-3 py-2.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold"
            >
              Sign in with credentials
            </button>
          </form>
        )}

        {mode === 'signup' &&
          (!otpStep ? (
            <form onSubmit={handleSignupStep1} className="space-y-2.5">
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Full name"
                className="w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
              />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email address"
                className="w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password (6+ chars)"
                  className="px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
                />
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
                >
                  <option value="dehradun">Dehradun</option>
                  <option value="chandigarh">Chandigarh</option>
                  <option value="bangalore">Bangalore</option>
                </select>
              </div>
              <label className="flex items-start gap-2 p-2.5 rounded-xl bg-[#F2EDE4]/80 text-[11px] text-[#1A1D1A] cursor-pointer">
                <input
                  type="checkbox"
                  required
                  checked={dpdpConsent}
                  onChange={(e) => setDpdpConsent(e.target.checked)}
                  className="accent-[#1F6E43] mt-0.5"
                />
                <span>
                  <strong>DPDP Consent Notice (Rule 3):</strong> I consent to DabbaDrop processing my name, email, and city for account authentication, pickup coordination, and 3-strike safety.
                </span>
              </label>
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
              >
                Create account &amp; send 6-digit OTP
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifySignupOtp} className="space-y-3">
              {devOtpHint && (
                <div className="px-3 py-2 rounded-lg bg-[#E59A1A]/20 text-xs font-bold text-[#1A1D1A]">
                  {devOtpHint}
                </div>
              )}
              <input
                type="text"
                maxLength={6}
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="Enter 6-digit OTP"
                className="tabular w-full px-3 py-2.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-sm text-center font-bold tracking-widest"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
              >
                Verify OTP &amp; Sign In
              </button>
            </form>
          ))}

        {mode === 'forgot' &&
          (!otpStep ? (
            <form onSubmit={handleForgotStep1} className="space-y-3">
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Registered email or phone"
                className="w-full px-3 py-2.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold"
              >
                Send 6-digit reset OTP
              </button>
            </form>
          ) : (
            <form onSubmit={handleResetSubmit} className="space-y-2.5">
              {devOtpHint && (
                <div className="px-3 py-2 rounded-lg bg-[#E59A1A]/20 text-xs font-bold text-[#1A1D1A]">
                  {devOtpHint}
                </div>
              )}
              <input
                type="text"
                maxLength={6}
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="6-digit OTP"
                className="tabular w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs text-center font-bold"
              />
              <input
                type="password"
                minLength={6}
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password"
                className="w-full px-3 py-2 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/15 text-xs"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
              >
                Reset password
              </button>
            </form>
          ))}
      </div>
    </div>
  )
}
