import { useState } from 'react'
import { api } from '../api/client'
import { CITIES, GEOFENCE_ERROR, isValidGeoPincode } from '../constants/cities'

export default function PartnerOnboardingTab({ onSubmitted, showToast }) {
  const [role, setRole] = useState('ngo')

  // NGO State
  const [ngoName, setNgoName] = useState('')
  const [ngoCity, setNgoCity] = useState('dehradun')
  const [ngoPin, setNgoPin] = useState('')
  const [ngoDarpan, setNgoDarpan] = useState('')
  const [ngoTrust, setNgoTrust] = useState('')
  const [ngoEkycOk, setNgoEkycOk] = useState(false)
  const [ngoPhotoOk, setNgoPhotoOk] = useState(false)
  const [ngoCertKey, setNgoCertKey] = useState('')
  const [ngoCertName, setNgoCertName] = useState('')

  // Restaurant State
  const [restName, setRestName] = useState('')
  const [restCity, setRestCity] = useState('dehradun')
  const [restPin, setRestPin] = useState('')
  const [restGst, setRestGst] = useState('')
  const [restGstMsg, setRestGstMsg] = useState('')
  const [restFssai, setRestFssai] = useState('')
  const [restFssaiOk, setRestFssaiOk] = useState(false)
  const [restFssaiMsg, setRestFssaiMsg] = useState('Enter a 14-digit FSSAI license and verify via FoSCoS.')
  const [restPhotoOk, setRestPhotoOk] = useState(false)
  const [restEkycOk, setRestEkycOk] = useState(false)
  const [restPledge, setRestPledge] = useState(false)
  const [restCertKey, setRestCertKey] = useState('')
  const [restCertName, setRestCertName] = useState('')

  const ngoPinValid = ngoPin.length > 0 && isValidGeoPincode(ngoPin)
  const ngoDarpanOk = ngoDarpan.trim().length > 4 && ngoTrust.trim().length > 3
  const ngoChecks = [ngoPinValid, ngoDarpanOk, ngoEkycOk, ngoPhotoOk]
  const ngoScore = ngoChecks.filter(Boolean).length

  const restPinValid = restPin.length > 0 && isValidGeoPincode(restPin)
  const restChecks = [restPinValid, restFssaiOk, restPhotoOk, restEkycOk]
  const restScore = restChecks.filter(Boolean).length

  async function handleVerifyFssai() {
    const val = restFssai.trim()
    try {
      const res = await api.verifyFssai(val)
      setRestFssaiOk(res.valid)
      setRestFssaiMsg(res.valid ? `✓ ${res.message}` : res.message)
      if (res.valid) {
        showToast('14-digit FSSAI license validated via FoSCoS.', 'coriander')
      }
    } catch (err) {
      setRestFssaiOk(false)
      setRestFssaiMsg(err.message)
    }
  }

  async function handleVerifyGstin() {
    try {
      const res = await api.verifyGstin(restGst.trim().toUpperCase(), restCity)
      setRestGstMsg(`✓ ${res.message}`)
      showToast('GSTIN checksum & state code verified.', 'coriander')
    } catch (err) {
      setRestGstMsg(err.message)
      showToast(err.message, 'sindoor')
    }
  }

  async function handlePrivateCertChange(file, target) {
    if (!file) return
    try {
      const objectKey = await api.uploadPrivateViaPresign('certificates', file)
      if (target === 'ngo') {
        setNgoCertKey(objectKey)
        setNgoCertName(file.name)
      } else {
        setRestCertKey(objectKey)
        setRestCertName(file.name)
      }
      showToast('Certificate encrypted & stored in private vault.', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleSubmitNgo(e) {
    e.preventDefault()
    if (!ngoPinValid) {
      showToast(GEOFENCE_ERROR, 'sindoor')
      return
    }
    if (!ngoEkycOk || !ngoPhotoOk) {
      showToast('Complete Signatory e-KYC and Shelter Photo first.', 'sindoor')
      return
    }
    try {
      await api.onboardPartner({
        partner_type: 'ngo',
        name: ngoName.trim(),
        city: ngoCity,
        pincode: ngoPin.trim(),
        darpan_id: ngoDarpan.trim(),
        trust_reg_no: ngoTrust.trim(),
        ekyc_completed: true,
        hygiene_pledged: true,
        certificate_object_key: ngoCertKey || null,
      })
      showToast(`${ngoName.trim()} submitted! Review & approve in Admin & safety.`, 'coriander')
      setNgoName('')
      setNgoPin('')
      setNgoDarpan('')
      setNgoTrust('')
      setNgoEkycOk(false)
      setNgoPhotoOk(false)
      setNgoCertKey('')
      setNgoCertName('')
      onSubmitted()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleSubmitRest(e) {
    e.preventDefault()
    if (!restPinValid) {
      showToast(GEOFENCE_ERROR, 'sindoor')
      return
    }
    if (!restFssaiOk || !restPhotoOk || !restEkycOk) {
      showToast('Complete FoSCoS FSSAI validation, Kitchen Photo, and Manager e-KYC.', 'sindoor')
      return
    }
    try {
      await api.onboardPartner({
        partner_type: 'restaurant',
        name: restName.trim(),
        city: restCity,
        pincode: restPin.trim(),
        fssai_license: restFssai.trim(),
        gstin: restGst.trim(),
        ekyc_completed: true,
        hygiene_pledged: restPledge,
        certificate_object_key: restCertKey || null,
      })
      showToast(`${restName.trim()} submitted! Review in Admin & safety.`, 'coriander')
      setRestName('')
      setRestPin('')
      setRestGst('')
      setRestGstMsg('')
      setRestFssai('')
      setRestFssaiOk(false)
      setRestFssaiMsg('Enter a 14-digit FSSAI license and verify via FoSCoS.')
      setRestPhotoOk(false)
      setRestEkycOk(false)
      setRestPledge(false)
      setRestCertKey('')
      setRestCertName('')
      onSubmitted()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h2 className="font-display font-bold text-2xl sm:text-3xl text-[#1A1D1A]">
            Partner onboarding
          </h2>
          <p className="text-sm text-[#5C615C] mt-1">
            Multi-layer security verification for NGOs and Restaurants in Dehradun (248xxx), Chandigarh (160xxx), and Bangalore (560xxx).
          </p>
        </div>

        <div className="inline-flex bg-[#F2EDE4] p-1 rounded-xl border border-[#1A1D1A]/15 text-xs sm:text-sm font-semibold self-start md:self-auto">
          <button
            onClick={() => setRole('ngo')}
            className={`px-4 py-2 rounded-lg transition-colors ${
              role === 'ngo' ? 'bg-[#1A1D1A] text-[#FAF8F5]' : 'text-[#5C615C] hover:text-[#1A1D1A]'
            }`}
          >
            Onboard an NGO
          </button>
          <button
            onClick={() => setRole('restaurant')}
            className={`px-4 py-2 rounded-lg transition-colors ${
              role === 'restaurant' ? 'bg-[#1A1D1A] text-[#FAF8F5]' : 'text-[#5C615C] hover:text-[#1A1D1A]'
            }`}
          >
            Onboard a Restaurant / Caterer
          </button>
        </div>
      </div>

      {role === 'ngo' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <form onSubmit={handleSubmitNgo} className="lg:col-span-8 card-surface p-6 space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">Organization name</label>
                <input
                  type="text"
                  required
                  value={ngoName}
                  onChange={(e) => setNgoName(e.target.value)}
                  placeholder="e.g., Shivalik Seva Shelter"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">Operating city</label>
                <select
                  value={ngoCity}
                  onChange={(e) => setNgoCity(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                >
                  <option value="dehradun">Dehradun (248xxx)</option>
                  <option value="chandigarh">Chandigarh (160xxx)</option>
                  <option value="bangalore">Bangalore (560xxx)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  Pincode (Geo-fence check)
                </label>
                <input
                  type="text"
                  maxLength={6}
                  required
                  value={ngoPin}
                  onChange={(e) => setNgoPin(e.target.value)}
                  placeholder="e.g., 248001"
                  className="tabular w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
                {ngoPin.length > 0 && (
                  <p
                    className={`text-[11px] mt-1 font-semibold ${
                      ngoPinValid ? 'text-[#1F6E43]' : 'text-[#C84B31]'
                    }`}
                  >
                    {ngoPinValid ? '✓ Pincode inside active 3-city geo-fence' : GEOFENCE_ERROR}
                  </p>
                )}
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  NGO Darpan Unique ID
                </label>
                <input
                  type="text"
                  required
                  value={ngoDarpan}
                  onChange={(e) => setNgoDarpan(e.target.value)}
                  placeholder="e.g., UK/2023/0341298"
                  className="tabular w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  12A / 80G or Trust Reg No.
                </label>
                <input
                  type="text"
                  required
                  value={ngoTrust}
                  onChange={(e) => setNgoTrust(e.target.value)}
                  placeholder="e.g., AAATS1234E"
                  className="tabular w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-[#1A1D1A]">Authorized Signatory Offline e-KYC</div>
                <div className="text-xs text-[#5C615C] mt-0.5">
                  {ngoEkycOk ? (
                    <span className="font-semibold text-[#1F6E43]">
                      ✓ Signatory Selfie + [Aadhaar Redacted] Verified
                    </span>
                  ) : (
                    'Pending verification ([Aadhaar Redacted] — zero raw digits stored)'
                  )}
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setNgoEkycOk(true)
                  showToast('Signatory offline e-KYC verified ([Aadhaar Redacted]).', 'coriander')
                }}
                className="shrink-0 px-3.5 py-2 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold"
              >
                Simulate selfie + ID check
              </button>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 space-y-2.5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-[#1A1D1A]">
                    Physical Shelter / Kitchen Geo-Tagged Photo
                  </div>
                  <div className="text-xs text-[#5C615C] mt-0.5">
                    Required to prove active shelter address
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setNgoPhotoOk(true)
                    showToast('Geo-tagged shelter photo attached with EXIF GPS lock.', 'coriander')
                  }}
                  className="shrink-0 px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 hover:border-[#1A1D1A] text-xs font-semibold"
                >
                  Attach sample geo-tagged shelter photo
                </button>
              </div>
              {ngoPhotoOk && (
                <div className="px-3 py-2 rounded-lg bg-[#1F6E43]/12 text-[#1F6E43] text-xs font-semibold">
                  ✓ EXIF GPS Locked • Shelter storefront verified within {CITIES[ngoCity].name} bounds
                </div>
              )}
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-[#1A1D1A]">
                  Darpan / 12A-80G Certificate (Private Vault)
                </div>
                <div className="text-xs text-[#5C615C] mt-0.5">
                  {ngoCertName ? (
                    <span className="font-semibold text-[#1F6E43]">✓ Uploaded: {ngoCertName}</span>
                  ) : (
                    'PDF, JPEG, or PNG (max 5 MB) — accessible only to Admin via 5m signed URL'
                  )}
                </div>
              </div>
              <label className="shrink-0 px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 hover:border-[#1A1D1A] text-xs font-semibold cursor-pointer">
                Upload certificate
                <input
                  type="file"
                  accept="application/pdf,image/jpeg,image/png"
                  className="hidden"
                  onChange={(e) => handlePrivateCertChange(e.target.files?.[0], 'ngo')}
                />
              </label>
            </div>

            <button
              type="submit"
              className="w-full py-3.5 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold transition-colors"
            >
              Submit NGO application for Admin review
            </button>
          </form>

          <div className="lg:col-span-4 sand-surface p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg text-[#1A1D1A]">NGO security layers</h3>
              <span className="tabular text-xs font-bold px-2.5 py-1 rounded-full bg-white border border-[#1A1D1A]/15">
                {ngoScore} / 4 verified
              </span>
            </div>
            <ul className="space-y-2.5 text-xs">
              {[
                '3-City Geo-Fence Pincode',
                'NGO Darpan + 12A/80G Reg ID',
                'Signatory Offline e-KYC ([Aadhaar Redacted])',
                'Geo-tagged Shelter Photo (EXIF GPS)',
              ].map((label, idx) => (
                <li
                  key={label}
                  className={`flex items-center gap-2 ${
                    ngoChecks[idx] ? 'text-[#1F6E43] font-semibold' : 'text-[#5C615C]'
                  }`}
                >
                  <span>{ngoChecks[idx] ? '✓' : '○'}</span> {label}
                </li>
              ))}
            </ul>
            <p className="text-[11px] text-[#5C615C] pt-2 border-t border-[#1A1D1A]/10">
              Approved NGOs appear immediately in their city&apos;s live directory and can claim surplus batches.
            </p>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <form onSubmit={handleSubmitRest} className="lg:col-span-8 card-surface p-6 space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  Restaurant / Caterer name
                </label>
                <input
                  type="text"
                  required
                  value={restName}
                  onChange={(e) => setRestName(e.target.value)}
                  placeholder="e.g., Spice Route Kitchen"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">Operating city</label>
                <select
                  value={restCity}
                  onChange={(e) => setRestCity(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                >
                  <option value="dehradun">Dehradun (248xxx)</option>
                  <option value="chandigarh">Chandigarh (160xxx)</option>
                  <option value="bangalore">Bangalore (560xxx)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  Pincode (Geo-fence check)
                </label>
                <input
                  type="text"
                  maxLength={6}
                  required
                  value={restPin}
                  onChange={(e) => setRestPin(e.target.value)}
                  placeholder="e.g., 560034"
                  className="tabular w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                />
                {restPin.length > 0 && (
                  <p
                    className={`text-[11px] mt-1 font-semibold ${
                      restPinValid ? 'text-[#1F6E43]' : 'text-[#C84B31]'
                    }`}
                  >
                    {restPinValid ? '✓ Pincode inside active 3-city geo-fence' : GEOFENCE_ERROR}
                  </p>
                )}
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                  GSTIN (15-char state &amp; checksum verified)
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    maxLength={15}
                    required
                    value={restGst}
                    onChange={(e) => {
                      setRestGst(e.target.value.toUpperCase())
                      setRestGstMsg('')
                    }}
                    placeholder="e.g., 05AAACP1234A1Z6"
                    className="tabular flex-1 px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
                  />
                  <button
                    type="button"
                    onClick={handleVerifyGstin}
                    className="px-3 py-2 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold shrink-0"
                  >
                    Verify
                  </button>
                </div>
                {restGstMsg && (
                  <p
                    className={`text-[11px] mt-1 font-semibold ${
                      restGstMsg.startsWith('✓') ? 'text-[#1F6E43]' : 'text-[#C84B31]'
                    }`}
                  >
                    {restGstMsg}
                  </p>
                )}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 space-y-2">
              <label className="block text-xs font-bold text-[#1A1D1A]">
                14-Digit FSSAI License Number
              </label>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  maxLength={14}
                  required
                  value={restFssai}
                  onChange={(e) => {
                    setRestFssai(e.target.value)
                    setRestFssaiOk(false)
                  }}
                  placeholder="e.g., 12623005000412"
                  className="tabular flex-1 px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/15 text-sm"
                />
                <button
                  type="button"
                  onClick={handleVerifyFssai}
                  className="px-4 py-2 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold shrink-0"
                >
                  Verify via FoSCoS
                </button>
              </div>
              <div
                className={`text-xs ${
                  restFssaiOk
                    ? 'font-semibold text-[#1F6E43]'
                    : restFssaiMsg.includes('valid 14-digit')
                    ? 'font-semibold text-[#C84B31]'
                    : 'text-[#5C615C]'
                }`}
              >
                {restFssaiMsg}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-[#1A1D1A]">Kitchen Hygiene &amp; Storefront Photo</div>
                <div className="text-xs text-[#5C615C] mt-0.5">
                  {restPhotoOk ? (
                    <span className="font-semibold text-[#1F6E43]">
                      ✓ Kitchen Hygiene Photo attached (EXIF GPS Verified)
                    </span>
                  ) : (
                    'EXIF GPS verification required'
                  )}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setRestPhotoOk(true)}
                className="shrink-0 px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 hover:border-[#1A1D1A] text-xs font-semibold"
              >
                Attach sample kitchen photo
              </button>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-xs font-bold text-[#1A1D1A]">
                  FSSAI / GST Certificate (Private Vault)
                </div>
                <div className="text-xs text-[#5C615C] mt-0.5">
                  {restCertName ? (
                    <span className="font-semibold text-[#1F6E43]">✓ Uploaded: {restCertName}</span>
                  ) : (
                    'PDF, JPEG, or PNG (max 5 MB) — Admin 5m signed URL access only'
                  )}
                </div>
              </div>
              <label className="shrink-0 px-3.5 py-2 rounded-xl bg-white border border-[#1A1D1A]/20 hover:border-[#1A1D1A] text-xs font-semibold cursor-pointer">
                Upload certificate
                <input
                  type="file"
                  accept="application/pdf,image/jpeg,image/png"
                  className="hidden"
                  onChange={(e) => handlePrivateCertChange(e.target.files?.[0], 'restaurant')}
                />
              </label>
            </div>

            <div className="p-4 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-bold text-[#1A1D1A]">Manager Offline e-KYC</div>
                  <div className="text-xs text-[#5C615C]">
                    {restEkycOk ? (
                      <span className="font-semibold text-[#1F6E43]">
                        ✓ Manager Offline e-KYC Verified ([Aadhaar Redacted])
                      </span>
                    ) : (
                      '[Aadhaar Redacted] — Offline token pending'
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setRestEkycOk(true)}
                  className="shrink-0 px-3.5 py-1.5 rounded-xl bg-[#1A1D1A] text-white text-xs font-semibold"
                >
                  Simulate manager e-KYC
                </button>
              </div>
              <label className="flex items-start gap-2 text-xs text-[#1A1D1A] cursor-pointer pt-2 border-t border-[#1A1D1A]/10">
                <input
                  type="checkbox"
                  required
                  checked={restPledge}
                  onChange={(e) => setRestPledge(e.target.checked)}
                  className="mt-0.5 accent-[#1F6E43]"
                />
                <span>
                  I accept the <strong>FSSAI Surplus Food Safety Pledge</strong>: only freshly prepared, unserved, and safely stored food will be listed on DabbaDrop.
                </span>
              </label>
            </div>

            <button
              type="submit"
              className="w-full py-3.5 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold transition-colors"
            >
              Submit Restaurant application for Admin review
            </button>
          </form>

          <div className="lg:col-span-4 sand-surface p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg text-[#1A1D1A]">Kitchen security layers</h3>
              <span className="tabular text-xs font-bold px-2.5 py-1 rounded-full bg-white border border-[#1A1D1A]/15">
                {restScore} / 4 verified
              </span>
            </div>
            <ul className="space-y-2.5 text-xs">
              {[
                '3-City Geo-Fence Pincode',
                '14-Digit FSSAI (FoSCoS Validated)',
                'Kitchen Hygiene Photo (EXIF GPS)',
                'Manager e-KYC ([Aadhaar Redacted])',
              ].map((label, idx) => (
                <li
                  key={label}
                  className={`flex items-center gap-2 ${
                    restChecks[idx] ? 'text-[#1F6E43] font-semibold' : 'text-[#5C615C]'
                  }`}
                >
                  <span>{restChecks[idx] ? '✓' : '○'}</span> {label}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  )
}
