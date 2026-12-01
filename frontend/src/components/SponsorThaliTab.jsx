import { useEffect, useState } from 'react'
import { CITIES } from '../constants/cities'

export default function SponsorThaliTab({
  activeCity,
  ngos,
  thalisTotal,
  selectedAmt,
  onSelectAmt,
  selectedNgoId,
  onSelectNgoId,
  donorName,
  onDonorNameChange,
  onOpenUpiModal,
  receipt,
  onCopyReceipt,
}) {
  const cfg = CITIES[activeCity]
  const amounts = [
    { amt: 50, label: '₹50', sub: '1 thali' },
    { amt: 150, label: '₹150', sub: '3 thalis' },
    { amt: 500, label: '₹500', sub: '10 thalis' },
    { amt: 1000, label: '₹1,000', sub: '20 thalis' },
  ]

  useEffect(() => {
    if (ngos.length > 0 && !ngos.some((n) => String(n.id) === String(selectedNgoId))) {
      onSelectNgoId(String(ngos[0].id))
    }
  }, [ngos, selectedNgoId, onSelectNgoId])

  return (
    <section className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-7 items-start">
        <div className="lg:col-span-7 card-surface p-6 space-y-6">
          <div>
            <h2 className="font-display font-bold text-2xl sm:text-3xl text-[#1A1D1A]">
              Sponsor a hot thali
            </h2>
            <p className="text-sm text-[#5C615C] mt-1">
              Fund freshly cooked meals at verified community kitchens in{' '}
              <span className="font-semibold text-[#1A1D1A]">{cfg.name}</span> via UPI.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {amounts.map((item) => {
              const active = selectedAmt === item.amt
              return (
                <button
                  key={item.amt}
                  type="button"
                  onClick={() => onSelectAmt(item.amt)}
                  className={`p-3.5 rounded-xl border-[1.5px] text-center transition-colors ${
                    active
                      ? 'border-[#1A1D1A] bg-[#E59A1A] text-[#1A1D1A] font-bold'
                      : 'border-[#1A1D1A]/15 bg-white text-[#1A1D1A]'
                  }`}
                >
                  <div className="tabular font-display font-bold text-lg">{item.label}</div>
                  <div className="text-xs opacity-75">{item.sub}</div>
                </button>
              )
            })}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">
                Recipient city NGO
              </label>
              <select
                value={selectedNgoId}
                onChange={(e) => onSelectNgoId(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
              >
                {ngos.map((n) => (
                  <option key={n.id} value={String(n.id)}>
                    {n.name} ({n.locality})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#1A1D1A] mb-1">Your name</label>
              <input
                type="text"
                value={donorName}
                onChange={(e) => onDonorNameChange(e.target.value)}
                placeholder="e.g., Aarav Rawat"
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F5] border-[1.5px] border-[#1A1D1A]/15 text-sm"
              />
            </div>
          </div>

          <button
            onClick={onOpenUpiModal}
            className="w-full py-3.5 rounded-xl bg-[#E59A1A] hover:bg-[#cf8812] text-[#1A1D1A] text-sm font-bold transition-colors"
          >
            Proceed to UPI QR (₹{selectedAmt})
          </button>
        </div>

        <div className="lg:col-span-5 space-y-5">
          <div className="p-6 rounded-2xl bg-[#1A1D1A] text-[#FAF8F5]">
            <div className="text-sm text-[#FAF8F5]/75">Thalis sponsored across 3 cities today</div>
            <div className="tabular font-display font-bold text-5xl text-[#E59A1A] mt-1">
              {thalisTotal}
            </div>
            <p className="text-xs text-[#FAF8F5]/70 mt-2">
              100% routed to verified kitchens in Dehradun, Chandigarh &amp; Bangalore.
            </p>
          </div>

          {receipt && (
            <div className="card-surface p-5 border-[#1F6E43] space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-display font-bold text-lg text-[#1F6E43]">
                  Thali impact receipt
                </span>
                <span className="tabular text-xs font-bold px-2 py-1 rounded bg-[#1F6E43]/10 text-[#1F6E43]">
                  {receipt.receipt_code}
                </span>
              </div>
              <div className="space-y-1.5 text-sm border-y border-[#1A1D1A]/10 py-3">
                <div className="flex justify-between">
                  <span className="text-[#5C615C]">Supporter</span>
                  <span className="font-semibold">{receipt.donor_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#5C615C]">Kitchen</span>
                  <span className="font-semibold">
                    {receipt.ngo_name} ({receipt.city_name})
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#5C615C]">Contribution</span>
                  <span className="tabular font-bold text-[#1F6E43]">
                    {receipt.thali_count} thalis (₹{receipt.amount_inr})
                  </span>
                </div>
              </div>
              <button
                onClick={onCopyReceipt}
                className="w-full py-2.5 rounded-xl bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white text-xs font-semibold transition-colors"
              >
                Copy shareable receipt
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
