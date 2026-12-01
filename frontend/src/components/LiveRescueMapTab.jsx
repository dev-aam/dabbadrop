import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import { CITIES, formatCountdown } from '../constants/cities'
import SampleFoodSvg from './SampleFoodSvg'

export default function LiveRescueMapTab({
  activeCity,
  ngos,
  listings,
  onOpenSendFood,
  onClaimBatch,
  onVerifyPin,
  onOpenLightbox,
  onOpenRateModal,
  onOpenReportModal,
}) {
  const mapContainerRef = useRef(null)
  const mapRef = useRef(null)
  const layerRef = useRef(null)
  const [pinInputs, setPinInputs] = useState({})
  const [nowTick, setNowTick] = useState(Date.now())

  const cfg = CITIES[activeCity]

  useEffect(() => {
    const id = setInterval(() => setNowTick(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return
    const map = L.map(mapContainerRef.current).setView([cfg.lat, cfg.lng], 12)
    L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 18,
    }).addTo(map)
    const layer = L.layerGroup().addTo(map)
    mapRef.current = map
    layerRef.current = layer

    setTimeout(() => map.invalidateSize(), 150)

    return () => {
      map.remove()
      mapRef.current = null
      layerRef.current = null
    }
  }, [])

  useEffect(() => {
    if (mapRef.current) {
      mapRef.current.setView([cfg.lat, cfg.lng], 12)
      setTimeout(() => mapRef.current?.invalidateSize(), 120)
    }
  }, [activeCity, cfg.lat, cfg.lng])

  useEffect(() => {
    if (!layerRef.current) return
    layerRef.current.clearLayers()

    ngos.forEach((n) => {
      const icon = L.divIcon({
        className: '',
        html: `<div style="background:#1A1D1A;color:#FAF8F5;width:26px;height:26px;border-radius:999px;border:2px solid #fff;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;">NGO</div>`,
        iconSize: [26, 26],
        iconAnchor: [13, 13],
      })
      L.marker([n.lat, n.lng], { icon })
        .bindPopup(`<strong>${n.name}</strong><br>${n.locality}`)
        .addTo(layerRef.current)
    })

    listings
      .filter((b) => b.status === 'available')
      .forEach((b) => {
        const expMs = new Date(b.expires_at).getTime()
        const urgent = expMs - Date.now() < 90 * 60 * 1000
        const bg = urgent ? '#C84B31' : '#1F6E43'
        const icon = L.divIcon({
          className: '',
          html: `<div style="background:${bg};color:#fff;width:30px;height:30px;border-radius:999px;border:2px solid #1A1D1A;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;">${b.servings}</div>`,
          iconSize: [30, 30],
          iconAnchor: [15, 15],
        })
        L.marker([b.lat, b.lng], { icon })
          .bindPopup(`<strong>${b.food_name}</strong><br>${b.servings} servings`)
          .addTo(layerRef.current)
      })
  }, [ngos, listings])

  return (
    <section className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h2 className="font-display font-bold text-2xl sm:text-3xl text-[#1A1D1A]">
            Live rescue map — {cfg.name}
          </h2>
          <p className="text-sm text-[#5C615C] mt-1">
            Inspect food photo evidence, claim batches, verify handover PINs (test with PIN 4829), or report malicious listings.
          </p>
        </div>
        <button
          onClick={() => onOpenSendFood(null)}
          className="self-start sm:self-auto px-4 py-2.5 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold"
        >
          Post surplus batch
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-6 space-y-4 max-h-[680px] overflow-y-auto pr-1">
          {listings.map((b) => {
            const rem = Math.max(0, new Date(b.expires_at).getTime() - nowTick)
            const urgent = b.status === 'available' && rem < 90 * 60 * 1000
            const isVeg = b.dietary_type === 'veg'
            const hasRealUpload = b.photo_url && b.photo_url.startsWith('/uploads/')
            const placeholderPin = b.pickup_pin || b.demo_pin_hint || '4-digit PIN'

            return (
              <div
                key={b.id}
                className={`card-surface p-4 space-y-3 ${urgent ? 'border-[#C84B31]/50' : ''}`}
              >
                <div className="flex gap-3.5">
                  <button
                    onClick={() => onOpenLightbox(b)}
                    className="w-24 h-20 rounded-xl overflow-hidden border border-[#1A1D1A]/15 shrink-0 relative"
                  >
                    {hasRealUpload ? (
                      <img src={b.photo_url} alt={b.food_name} className="w-full h-full object-cover" />
                    ) : (
                      <SampleFoodSvg label={isVeg ? 'Veg' : 'Non-Veg'} />
                    )}
                    <span className="absolute bottom-1 right-1 px-1.5 py-0.5 rounded bg-[#1A1D1A]/80 text-[9px] text-white font-semibold">
                      Photo
                    </span>
                  </button>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className={isVeg ? 'fssai-veg' : 'fssai-nonveg'} />
                        <h3 className="font-display font-bold text-base truncate">{b.food_name}</h3>
                      </div>
                      {b.status === 'available' ? (
                        <span
                          className={`tabular text-[11px] font-bold px-2 py-0.5 rounded shrink-0 ${
                            urgent ? 'bg-[#C84B31]/15 text-[#C84B31]' : 'bg-[#F2EDE4]'
                          }`}
                        >
                          {formatCountdown(rem)}
                        </span>
                      ) : (
                        <span className="text-[11px] font-semibold px-2 py-0.5 rounded bg-[#F2EDE4] capitalize shrink-0">
                          {b.status}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-[#5C615C] mt-0.5">
                      {b.servings} servings • {b.locality}
                    </div>
                    <div className="text-xs font-semibold text-[#1A1D1A] mt-1.5">
                      Donor: {b.donor_name}
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-[#1A1D1A]/10 flex items-center justify-between gap-2">
                  <button
                    onClick={() => onOpenReportModal(b)}
                    className="text-xs font-semibold text-[#5C615C] hover:text-[#C84B31]"
                  >
                    ⚑ Report user
                  </button>

                  {b.status === 'available' && (
                    <button
                      onClick={() => onClaimBatch(b.id)}
                      className="px-4 py-2 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
                    >
                      Claim batch
                    </button>
                  )}

                  {b.status === 'claimed' && (
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        maxLength={4}
                        value={pinInputs[b.id] || ''}
                        onChange={(e) =>
                          setPinInputs((prev) => ({ ...prev, [b.id]: e.target.value }))
                        }
                        placeholder={placeholderPin.length === 4 ? `PIN (${placeholderPin})` : placeholderPin}
                        className="tabular w-24 px-2 py-1.5 rounded-lg bg-[#F2EDE4] border border-[#1A1D1A]/20 text-xs font-bold text-center"
                      />
                      <button
                        onClick={() => onVerifyPin(b.id, pinInputs[b.id] || '')}
                        className="px-3 py-1.5 rounded-lg bg-[#1A1D1A] text-white text-xs font-semibold"
                      >
                        Verify PIN
                      </button>
                    </div>
                  )}

                  {b.status === 'completed' &&
                    (b.rated ? (
                      <span className="text-xs font-semibold text-[#1F6E43]">
                        ✓ Completed &amp; rated
                      </span>
                    ) : (
                      <button
                        onClick={() => onOpenRateModal(b)}
                        className="px-3.5 py-1.5 rounded-xl bg-[#E59A1A] text-[#1A1D1A] text-xs font-bold"
                      >
                        Rate this donor
                      </button>
                    ))}
                </div>
              </div>
            )
          })}
        </div>

        <div className="lg:col-span-6 card-surface overflow-hidden sticky top-28">
          <div className="px-4 py-3 bg-[#F2EDE4] border-b-[1.5px] border-[#1A1D1A]/12 flex items-center justify-between text-xs font-semibold text-[#1A1D1A]">
            <span>{cfg.name} live radar</span>
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#C84B31]" /> Urgent (&lt;90m)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#1F6E43]" /> Fresh
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#1A1D1A]" /> NGO
              </span>
            </div>
          </div>
          <div ref={mapContainerRef} className="w-full h-[480px] lg:h-[580px] z-10" />
        </div>
      </div>
    </section>
  )
}
