import { useState } from 'react'
import { CITIES } from '../constants/cities'

export default function NgoDirectoryTab({
  activeCity,
  ngos,
  cityMetric,
  searchQuery,
  onSearchChange,
  onOpenSendFood,
  onSwitchTab,
  onOpenPingModal,
}) {
  const [activeTier, setActiveTier] = useState(1)
  const cfg = CITIES[activeCity]
  const mealsToday = cityMetric?.meals_today ?? 148
  const activeNgosCount = cityMetric?.active_ngos ?? ngos.length
  const avgPickup = `${cityMetric?.avg_pickup_minutes ?? 22}m`

  const caption =
    activeTier === 1
      ? `${mealsToday} meals rescued across ${cfg.name} today.`
      : activeTier === 2
      ? `${activeNgosCount} Darpan & Geo-verified NGOs online in ${cfg.name}.`
      : `Average ${avgPickup} from donor photo upload to 4-digit PIN handover.`

  const filteredNgos = ngos.filter((n) => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return true
    return n.name.toLowerCase().includes(q) || n.locality.toLowerCase().includes(q)
  })

  return (
    <section className="space-y-9">
      {/* Hero Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-7 space-y-5">
          <h1 className="font-display font-bold text-4xl sm:text-5xl leading-[1.08] text-[#1A1D1A] max-w-[19ch]">
            Extra food in {cfg.name}? Drop it straight to a verified shelter.
          </h1>
          <p className="text-base text-[#5C615C] leading-relaxed max-w-[54ch]">
            Strictly geo-fenced to Dehradun, Chandigarh, and Bangalore. Every food drop requires live photo evidence, FSSAI hygiene checks, and verified partner credentials.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              onClick={() => onOpenSendFood(null)}
              className="px-5 py-3 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-sm font-semibold transition-colors"
            >
              Send food now
            </button>
            <button
              onClick={() => onSwitchTab('onboarding')}
              className="px-5 py-3 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/20 hover:border-[#1A1D1A] text-[#1A1D1A] text-sm font-semibold transition-colors"
            >
              Onboard your NGO or kitchen
            </button>
          </div>
        </div>

        {/* Interactive 3-Tier Stainless-Steel Tiffin Hero Widget */}
        <div className="lg:col-span-5">
          <div className="sand-surface p-5 sm:p-6">
            <div className="flex items-center justify-between mb-3">
              <span className="font-display font-bold text-base text-[#1A1D1A]">
                {cfg.name} live tiffin
              </span>
              <span className="text-xs text-[#5C615C]">Tap any tier</span>
            </div>

            <div className="flex flex-col items-center">
              {/* Metallic Tiffin Handle */}
              <svg viewBox="0 0 220 30" className="w-44 h-7 text-[#1A1D1A]" fill="none" aria-hidden="true">
                <path d="M80 26 C80 6, 140 6, 140 26" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
                <rect x="24" y="21" width="172" height="8" rx="4" fill="#E4E7EB" stroke="#1A1D1A" strokeWidth="1.8" />
              </svg>

              <div className="w-full space-y-2 mt-1">
                <button
                  onClick={() => setActiveTier(1)}
                  className={`steel-tier w-full text-left px-4 py-3.5 rounded-xl flex items-center justify-between gap-3 ${
                    activeTier === 1 ? 'active' : ''
                  }`}
                >
                  <div>
                    <div className="text-xs font-medium text-[#5C615C]">Meals rescued today</div>
                    <div className="font-display font-bold text-sm text-[#1A1D1A]">Photo-checked handovers</div>
                  </div>
                  <div className="tabular font-display font-bold text-2xl text-[#1F6E43]">{mealsToday}</div>
                </button>

                <button
                  onClick={() => setActiveTier(2)}
                  className={`steel-tier w-full text-left px-4 py-3.5 rounded-xl flex items-center justify-between gap-3 ${
                    activeTier === 2 ? 'active' : ''
                  }`}
                >
                  <div>
                    <div className="text-xs font-medium text-[#5C615C]">Active verified NGOs</div>
                    <div className="font-display font-bold text-sm text-[#1A1D1A]">Darpan + Geo-verified</div>
                  </div>
                  <div className="tabular font-display font-bold text-2xl text-[#1A1D1A]">{activeNgosCount}</div>
                </button>

                <button
                  onClick={() => setActiveTier(3)}
                  className={`steel-tier w-full text-left px-4 py-3.5 rounded-xl flex items-center justify-between gap-3 ${
                    activeTier === 3 ? 'active' : ''
                  }`}
                >
                  <div>
                    <div className="text-xs font-medium text-[#5C615C]">Avg pickup time</div>
                    <div className="font-display font-bold text-sm text-[#1A1D1A]">From post to PIN verified</div>
                  </div>
                  <div className="tabular font-display font-bold text-2xl text-[#E59A1A]">{avgPickup}</div>
                </button>
              </div>

              <div className="w-full mt-3.5 p-3.5 rounded-xl bg-[#1A1D1A] text-[#FAF8F5] text-xs sm:text-sm flex items-center justify-between gap-3">
                <span>{caption}</span>
                <button
                  onClick={() => onSwitchTab('rescue')}
                  className="shrink-0 px-3 py-1.5 rounded-lg bg-[#E59A1A] text-[#1A1D1A] text-xs font-bold"
                >
                  Open map
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Searchable City NGO Directory */}
      <div className="space-y-4">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <h2 className="font-display font-bold text-2xl sm:text-3xl text-[#1A1D1A]">
              Verified NGOs in {cfg.name}
            </h2>
            <p className="text-sm text-[#5C615C] mt-1">
              All shelters are verified via NGO Darpan and physical geo-tagged kitchen checks.
            </p>
          </div>
          <div className="w-full md:w-80">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search NGO or locality..."
              className="w-full px-4 py-2.5 rounded-xl bg-white border-[1.5px] border-[#1A1D1A]/15 text-sm text-[#1A1D1A]"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredNgos.map((n) => (
            <div key={n.id} className="card-surface p-5 flex flex-col justify-between gap-4">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-display font-bold text-lg text-[#1A1D1A]">{n.name}</h3>
                    <div className="text-xs text-[#5C615C]">
                      {n.locality}, {cfg.name}
                    </div>
                  </div>
                  <span className="px-2.5 py-1 rounded-full bg-[#1F6E43]/10 text-[#1F6E43] text-xs font-semibold shrink-0">
                    {n.capacity_label}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold">
                  <span className="px-2 py-0.5 rounded-md bg-[#1F6E43]/10 text-[#1F6E43]">✓ NGO Darpan</span>
                  <span className="px-2 py-0.5 rounded-md bg-[#F2EDE4] text-[#1A1D1A]">✓ Geo-verified</span>
                </div>
              </div>
              <div className="flex gap-2 pt-3 border-t border-[#1A1D1A]/10">
                <button
                  onClick={() => onOpenSendFood(n.id)}
                  className="flex-1 py-2.5 rounded-xl bg-[#1F6E43] hover:bg-[#175534] text-white text-xs font-semibold"
                >
                  Send food here
                </button>
                <button
                  onClick={() => onOpenPingModal(n)}
                  className="flex-1 py-2.5 rounded-xl bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white text-xs font-semibold"
                >
                  Ping NGO
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
