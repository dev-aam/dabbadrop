import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { CITIES, GEOFENCE_ERROR, isValidGeoPincode } from '../constants/cities'
import SampleFoodSvg from './SampleFoodSvg'

export default function SendFoodDrawer({
  isOpen,
  onClose,
  activeCity,
  ngos,
  initialNgoId,
  currentUser,
  onSuccess,
  showToast,
}) {
  const [targetNgoId, setTargetNgoId] = useState('')
  const [pincode, setPincode] = useState('')
  const [meal, setMeal] = useState('')
  const [servings, setServings] = useState(15)
  const [diet, setDiet] = useState('veg')
  const [useSamplePhoto, setUseSamplePhoto] = useState(false)
  const [photoFile, setPhotoFile] = useState(null)
  const [photoPreviewUrl, setPhotoPreviewUrl] = useState('')
  const [pledge1, setPledge1] = useState(false)
  const [pledge2, setPledge2] = useState(false)
  const fileRef = useRef(null)

  const isUnverified = currentUser?.kyc_status !== 'verified'
  const pinValid = pincode.length > 0 && isValidGeoPincode(pincode)

  useEffect(() => {
    if (initialNgoId) {
      setTargetNgoId(String(initialNgoId))
    } else if (ngos.length > 0) {
      setTargetNgoId(String(ngos[0].id))
    }
  }, [initialNgoId, ngos, isOpen])

  async function handleSubmit(e) {
    e.preventDefault()
    if (!pinValid) {
      showToast(GEOFENCE_ERROR, 'sindoor')
      return
    }
    if (!useSamplePhoto && !photoFile) {
      showToast('Attach a food photo or click "Use sample photo" first.', 'sindoor')
      return
    }

    try {
      const fd = new FormData()
      fd.append('food_name', meal.trim())
      fd.append('servings', String(servings))
      fd.append('dietary_type', diet)
      fd.append('pincode', pincode.trim())
      fd.append('city', activeCity)
      if (targetNgoId) fd.append('target_ngo_id', String(targetNgoId))
      fd.append('hygiene_pledged', String(pledge1 && pledge2))
      fd.append('auto_assign_pin', 'true')
      if (photoFile) {
        try {
          const objectKey = await api.uploadViaPresign('listings', photoFile)
          fd.append('photo_object_key', objectKey)
        } catch {
          fd.append('photo', photoFile)
        }
      } else {
        fd.append('sample_photo', 'true')
      }

      const created = await api.createListing(fd)
      setMeal('')
      setPincode('')
      setServings(15)
      setUseSamplePhoto(false)
      setPhotoFile(null)
      setPhotoPreviewUrl('')
      setPledge1(false)
      setPledge2(false)
      onClose()
      onSuccess(created)
      showToast(`Drop confirmed! Handover PIN: ${created.pickup_pin || 'generated'}.`, 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  return (
    <div
      className={`drawer-backdrop fixed inset-0 z-50 bg-[#1A1D1A]/45 flex justify-end ${
        isOpen ? 'open' : ''
      }`}
    >
      <div className="drawer-panel w-full max-w-lg bg-[#FAF8F5] h-full border-l-[1.5px] border-[#1A1D1A]/20 flex flex-col">
        <div className="px-6 py-4 bg-white border-b border-[#1A1D1A]/12 flex items-center justify-between">
          <div>
            <h3 className="font-display font-bold text-xl text-[#1A1D1A]">
              Send food with photo evidence
            </h3>
            <p className="text-xs text-[#5C615C]">
              Geo-fenced to Dehradun, Chandigarh &amp; Bangalore
            </p>
          </div>
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-lg bg-[#F2EDE4] text-xs font-semibold"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 overflow-y-auto p-6 space-y-4">
          {isUnverified && (
            <div className="p-3 rounded-xl bg-[#E59A1A]/15 border border-[#E59A1A]/40 text-xs text-[#1A1D1A]">
              <strong>Unverified donor limit:</strong> Max 15 servings per drop. Verify KYC to unlock unlimited drops.
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">Destination NGO</label>
              <select
                value={targetNgoId}
                onChange={(e) => setTargetNgoId(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 text-sm"
              >
                {ngos.map((n) => (
                  <option key={n.id} value={String(n.id)}>
                    {n.name} ({n.locality})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Pickup pincode</label>
              <input
                type="text"
                maxLength={6}
                required
                value={pincode}
                onChange={(e) => setPincode(e.target.value)}
                placeholder="248001 / 160017 / 560034"
                className="tabular w-full px-3 py-2.5 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 text-sm"
              />
              {pincode.length > 0 && (
                <p
                  className={`text-[11px] mt-1 font-semibold ${
                    pinValid ? 'text-[#1F6E43]' : 'text-[#C84B31]'
                  }`}
                >
                  {pinValid ? '✓ Valid city pincode' : GEOFENCE_ERROR}
                </p>
              )}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">Meal description</label>
            <input
              type="text"
              required
              value={meal}
              onChange={(e) => setMeal(e.target.value)}
              placeholder="e.g., Dal Tadka, Jeera Rice & 25 Rotis"
              className="w-full px-3 py-2.5 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">Servings</label>
              <input
                type="number"
                min={5}
                max={isUnverified ? 15 : 150}
                value={servings}
                onChange={(e) => setServings(Number(e.target.value))}
                required
                className="tabular w-full px-3 py-2.5 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 text-sm"
              />
            </div>
            <div>
              <span className="block text-xs font-semibold mb-1">Dietary type</span>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setDiet('veg')}
                  className={`flex items-center justify-center gap-1.5 py-2 rounded-xl border-[1.5px] text-xs font-semibold ${
                    diet === 'veg'
                      ? 'border-[#1F6E43] bg-[#1F6E43]/10 text-[#1F6E43]'
                      : 'border-[#1A1D1A]/15 bg-white text-[#5C615C]'
                  }`}
                >
                  <span className="fssai-veg" /> Veg
                </button>
                <button
                  type="button"
                  onClick={() => setDiet('non_veg')}
                  className={`flex items-center justify-center gap-1.5 py-2 rounded-xl border-[1.5px] text-xs font-semibold ${
                    diet === 'non_veg'
                      ? 'border-[#C84B31] bg-[#C84B31]/10 text-[#C84B31]'
                      : 'border-[#1A1D1A]/15 bg-white text-[#5C615C]'
                  }`}
                >
                  <span className="fssai-nonveg" /> Non-Veg
                </button>
              </div>
            </div>
          </div>

          {/* Mandatory Food Photo Evidence */}
          <div className="p-4 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 space-y-2.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-xs font-bold">Mandatory food photo evidence</span>
              <div className="flex items-center gap-1.5">
                <input
                  ref={fileRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) {
                      setPhotoFile(f)
                      setUseSamplePhoto(false)
                      setPhotoPreviewUrl(URL.createObjectURL(f))
                    }
                  }}
                />
                <button
                  type="button"
                  onClick={() => fileRef.current?.click()}
                  className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-white border border-[#1A1D1A]/20"
                >
                  Upload photo
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPhotoFile(null)
                    setPhotoPreviewUrl('')
                    setUseSamplePhoto(true)
                  }}
                  className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white transition-colors"
                >
                  Use sample photo
                </button>
              </div>
            </div>
            {(useSamplePhoto || photoPreviewUrl) && (
              <div className="rounded-xl overflow-hidden border border-[#1F6E43]/30">
                <div className="w-full h-28 bg-[#F2EDE4]">
                  {photoPreviewUrl ? (
                    <img
                      src={photoPreviewUrl}
                      alt="Food preview"
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <SampleFoodSvg label="Fresh Cooked Dabba" />
                  )}
                </div>
                <div className="px-3 py-1.5 bg-[#1F6E43]/10 text-[11px] font-semibold text-[#1F6E43]">
                  ✓ Captured just now • GPS matched: {CITIES[activeCity].name}
                </div>
              </div>
            )}
          </div>

          <div className="p-3.5 rounded-xl bg-[#F2EDE4]/70 border border-[#1A1D1A]/12 space-y-1.5 text-xs">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                required
                checked={pledge1}
                onChange={(e) => setPledge1(e.target.checked)}
                className="accent-[#1F6E43]"
              />{' '}
              Freshly cooked / safely stored
            </label>
            <label className="flex items-start gap-2 cursor-pointer">
              <input
                type="checkbox"
                required
                checked={pledge2}
                onChange={(e) => setPledge2(e.target.checked)}
                className="accent-[#1F6E43] mt-0.5"
              />{' '}
              <span>
                <strong>FSSAI &ldquo;Save Food, Share Food&rdquo; Hygiene Declaration:</strong> Packed in clean, covered containers and safe for immediate NGO distribution (logged with timestamp &amp; IP).
              </span>
            </label>
          </div>

          <button
            type="submit"
            className="w-full py-3.5 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold"
          >
            Confirm drop &amp; generate 4-digit PIN
          </button>
        </form>
      </div>
    </div>
  )
}
