import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

const CONSENT_PURPOSES = [
  ['account_profile', 'Account Profile & Safety'],
  ['kyc_verification', 'Privacy-First e-KYC'],
  ['location_matching', '3-City Geo-Fence Matching'],
  ['proximity_alerts', '5 km Proximity Alerts'],
]

export default function ProfileKycTab({ currentUser, reviews, onKycSuccess, onAccountErased, showToast }) {
  const [selfieOk, setSelfieOk] = useState(false)
  const [docOk, setDocOk] = useState(false)
  const [selfieFile, setSelfieFile] = useState(null)
  const [xmlFile, setXmlFile] = useState(null)
  const [sharePhrase, setSharePhrase] = useState('1234')
  const [bannerMsg, setBannerMsg] = useState('')
  const [activeConsents, setActiveConsents] = useState({})
  const selfieRef = useRef(null)
  const xmlRef = useRef(null)

  useEffect(() => {
    if (!currentUser) return
    api
      .getConsents()
      .then((rows) => {
        const map = {}
        for (const r of rows) {
          if (!(r.purpose in map)) {
            map[r.purpose] = !r.withdrawn_at
          }
        }
        setActiveConsents(map)
      })
      .catch(() => {})
  }, [currentUser?.id])

  const initials = (currentUser?.full_name || 'AR')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  const isVerified = currentUser?.kyc_status === 'verified'
  const score = Number(currentUser?.trust_rating || 4.8).toFixed(1)
  const strikes = currentUser?.strike_count || 0

  async function handleSubmit(e) {
    e.preventDefault()
    if (!selfieOk || !docOk) {
      showToast('Capture a sample selfie and attach masked doc first.', 'sindoor')
      return
    }
    try {
      const fd = new FormData()
      fd.append('share_phrase', sharePhrase || '1234')
      if (selfieFile && xmlFile) {
        fd.append('selfie', selfieFile)
        fd.append('offline_xml', xmlFile)
        fd.append('demo_mode', 'false')
      } else {
        if (selfieFile) fd.append('selfie', selfieFile)
        if (xmlFile) fd.append('offline_xml', xmlFile)
        fd.append('demo_mode', 'true')
      }
      const res = await api.submitKyc(fd)
      setBannerMsg(`✓ ${res.message}`)
      showToast('Profile KYC verified!', 'coriander')
      onKycSuccess()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleDigiLocker() {
    try {
      const start = await api.startDigiLockerKyc()
      if (start.mode === 'live') {
        window.location.href = start.authorization_url
        return
      }
      const res = await api.completeDigiLockerCallback(start.authorization_url)
      setBannerMsg(`✓ ${res.message}`)
      showToast('DigiLocker KYC verified!', 'coriander')
      onKycSuccess()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleToggleConsent(purpose) {
    const currentlyGranted = Boolean(activeConsents[purpose])
    try {
      if (currentlyGranted) {
        await api.withdrawConsent(purpose)
        setActiveConsents((prev) => ({ ...prev, [purpose]: false }))
        showToast(`Withdrew DPDP consent for ${purpose.replace('_', ' ')}.`, 'ink')
      } else {
        await api.grantConsent(purpose)
        setActiveConsents((prev) => ({ ...prev, [purpose]: true }))
        showToast(`Granted DPDP consent for ${purpose.replace('_', ' ')}.`, 'coriander')
      }
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleDownloadMyData() {
    try {
      const payload = await api.exportMyData()
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `dabbadrop-data-export-${currentUser?.id || 'user'}.json`
      a.click()
      URL.revokeObjectURL(url)
      showToast('Personal data exported (JSON).', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleEraseAccount() {
    if (
      !window.confirm(
        'Anonymize and erase your personal data? This revokes all sessions immediately while retaining statutory audit logs.'
      )
    ) {
      return
    }
    try {
      const res = await api.eraseMyAccount()
      showToast(res.message, 'sindoor')
      onAccountErased?.()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  return (
    <section className="space-y-7">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5 card-surface p-6 space-y-5">
          <div className="flex items-start gap-4">
            <div className="w-16 h-16 rounded-2xl bg-[#F2EDE4] border-[1.5px] border-[#1A1D1A]/15 flex items-center justify-center overflow-hidden shrink-0">
              <span className="font-display font-bold text-xl">{initials}</span>
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="font-display font-bold text-xl text-[#1A1D1A]">
                  {currentUser?.full_name || 'Aarav Rawat'}
                </h2>
                <span
                  className={`text-xs font-semibold px-2.5 py-0.5 rounded-full capitalize ${
                    isVerified
                      ? 'bg-[#1F6E43]/15 text-[#1F6E43]'
                      : 'bg-[#F2EDE4] text-[#5C615C]'
                  }`}
                >
                  {isVerified ? 'Verified' : currentUser?.kyc_status || 'Unverified'}
                </span>
              </div>
              <p className="text-xs text-[#5C615C] mt-0.5">
                Active across Dehradun, Chandigarh &amp; Bangalore
              </p>
              <div className="flex items-center gap-2 mt-2">
                <span className="tabular font-display font-bold text-sm">{score} ★</span>
                <span className="text-xs text-[#5C615C]">from {reviews.length} NGOs</span>
              </div>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/12 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold">3-Strike safety meter</span>
              <span className="tabular font-bold">{strikes} / 3 strikes</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {[1, 2, 3].map((i) => (
                <div
                  key={i}
                  className={`h-2 rounded-full ${
                    i <= strikes ? 'bg-[#C84B31]' : 'bg-[#1A1D1A]/10'
                  }`}
                />
              ))}
            </div>
          </div>
        </div>

        <div className="lg:col-span-7 card-surface p-6 space-y-5">
          <div>
            <h3 className="font-display font-bold text-2xl text-[#1A1D1A]">
              Privacy-first offline e-KYC
            </h3>
            <p className="text-sm text-[#5C615C] mt-1">
              Verified donors unlock unlimited serving drops and a public Verified Shield.
            </p>
          </div>

          {(bannerMsg || isVerified) && (
            <div className="p-3.5 rounded-xl border border-[#1F6E43]/30 bg-[#1F6E43]/10 text-[#1F6E43] text-xs font-semibold">
              {bannerMsg || '✓ Identity Verified ([Aadhaar Redacted]). Unlimited serving drops unlocked.'}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 flex items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-[#1A1D1A]">Live selfie capture</div>
                <div className="text-xs text-[#5C615C]">
                  {selfieOk ? (
                    <span className="font-semibold text-[#1F6E43]">
                      ✓ {selfieFile ? selfieFile.name : 'Live selfie captured'}
                    </span>
                  ) : (
                    'No selfie captured yet'
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <input
                  ref={selfieRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) {
                      setSelfieFile(f)
                      setSelfieOk(true)
                    }
                  }}
                />
                <button
                  type="button"
                  onClick={() => {
                    setSelfieFile(null)
                    setSelfieOk(true)
                  }}
                  className="px-3.5 py-2 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold"
                >
                  Capture sample selfie
                </button>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 space-y-2.5">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div>
                  <div className="text-xs font-bold text-[#1A1D1A]">
                    Masked Aadhaar / UIDAI Offline XML
                  </div>
                  <div className="text-xs text-[#5C615C]">
                    {docOk ? (
                      <span className="font-semibold text-[#1F6E43]">
                        ✓ {xmlFile ? xmlFile.name : '[Aadhaar Redacted] — Offline Token Ready'}
                      </span>
                    ) : (
                      'No document attached'
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    ref={xmlRef}
                    type="file"
                    accept=".xml,.zip"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) {
                        setXmlFile(f)
                        setDocOk(true)
                      }
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => xmlRef.current?.click()}
                    className="px-3 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 text-xs font-semibold"
                  >
                    Upload XML/ZIP
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setXmlFile(null)
                      setDocOk(true)
                    }}
                    className="px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 text-xs font-semibold"
                  >
                    Attach masked doc
                  </button>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <label className="text-[11px] font-semibold text-[#5C615C]">Share phrase:</label>
                <input
                  type="password"
                  maxLength={8}
                  value={sharePhrase}
                  onChange={(e) => setSharePhrase(e.target.value)}
                  className="w-24 px-2.5 py-1 rounded-lg bg-white border border-[#1A1D1A]/15 text-xs tabular"
                />
              </div>
              <div className="p-2.5 rounded-lg bg-[#1F6E43]/10 text-[11px] text-[#1A1D1A]">
                <strong>Privacy guarantee:</strong> DabbaDrop never stores raw Aadhaar numbers. Only{' '}
                <strong>[Aadhaar Redacted]</strong> verification status is stored.
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <button
                type="submit"
                className="flex-1 py-3 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold"
              >
                Submit KYC for verification
              </button>
              <button
                type="button"
                onClick={handleDigiLocker}
                className="px-5 py-3 rounded-xl bg-[#1A1D1A] hover:bg-[#303530] text-white text-sm font-semibold"
              >
                Verify via DigiLocker
              </button>
            </div>
          </form>
        </div>
      </div>

      <div className="card-surface p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="font-display font-bold text-xl text-[#1A1D1A]">
              Privacy &amp; Data Controls (DPDP Rules 2025)
            </h3>
            <p className="text-xs text-[#5C615C] mt-0.5">
              Manage purpose-specific consent, export your data in JSON, or anonymize your account.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleDownloadMyData}
              className="px-3.5 py-2 rounded-xl bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white text-xs font-semibold transition-colors"
            >
              Download My Data (JSON)
            </button>
            <button
              type="button"
              onClick={handleEraseAccount}
              className="px-3.5 py-2 rounded-xl bg-[#C84B31]/10 hover:bg-[#C84B31] text-[#C84B31] hover:text-white text-xs font-semibold transition-colors"
            >
              Delete / Anonymize Account
            </button>
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {CONSENT_PURPOSES.map(([purpose, label]) => {
            const granted = Boolean(activeConsents[purpose])
            return (
              <div
                key={purpose}
                className="p-3.5 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/12 flex items-center justify-between gap-3"
              >
                <div>
                  <div className="text-xs font-bold text-[#1A1D1A]">{label}</div>
                  <div className="text-[11px] text-[#5C615C]">
                    {granted ? 'Consent active' : 'Not granted / withdrawn'}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleToggleConsent(purpose)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                    granted
                      ? 'bg-[#1F6E43] text-white'
                      : 'bg-white border border-[#1A1D1A]/20 text-[#1A1D1A]'
                  }`}
                >
                  {granted ? 'Withdraw' : 'Grant'}
                </button>
              </div>
            )
          })}
        </div>
      </div>

      <div className="card-surface p-6 space-y-4">
        <h3 className="font-display font-bold text-xl text-[#1A1D1A]">NGO ratings &amp; feedback</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {reviews.map((r) => (
            <div key={r.id} className="sand-surface p-4 space-y-1">
              <div className="flex justify-between text-sm font-bold">
                <span>{r.ngo}</span>
                <span className="text-[#E59A1A]">{r.score} ★</span>
              </div>
              <p className="text-xs text-[#5C615C]">{r.comment}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
