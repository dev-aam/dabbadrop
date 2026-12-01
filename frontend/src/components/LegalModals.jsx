import { useEffect, useState } from 'react'
import { api } from '../api/client'

export function LegalFooter({ onOpenLegal }) {
  return (
    <footer className="border-t border-[#1A1D1A]/12 bg-[#FAF8F5] py-5 mt-8">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[#5C615C]">
        <div>
          <strong className="text-[#1A1D1A]">DabbaDrop</strong> • Dehradun (248xxx), Chandigarh (160xxx) &amp; Bangalore (560xxx)
        </div>
        <div className="flex flex-wrap items-center gap-4 font-semibold">
          <button onClick={() => onOpenLegal('dpdp')} className="hover:text-[#1A1D1A]">
            Privacy Notice (DPDP)
          </button>
          <button onClick={() => onOpenLegal('terms')} className="hover:text-[#1A1D1A]">
            Terms of Service
          </button>
          <button onClick={() => onOpenLegal('fssai')} className="hover:text-[#1A1D1A]">
            FSSAI Surplus Food Guidelines
          </button>
        </div>
      </div>
    </footer>
  )
}

export function LegalModal({ docType, onClose }) {
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    if (docType === 'dpdp' && !notice) {
      api.getDpdpNotice().then(setNotice).catch(() => {})
    }
  }, [docType, notice])

  if (!docType) return null

  const titles = {
    dpdp: 'Privacy Notice (DPDP Rules 2025)',
    terms: 'Terms of Service',
    fssai: 'FSSAI Surplus Food Guidelines',
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1D1A]/55 p-4">
      <div className="w-full max-w-lg bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 overflow-hidden flex flex-col max-h-[85vh]">
        <div className="px-5 py-4 bg-[#1A1D1A] text-[#FAF8F5] flex items-center justify-between">
          <h3 className="font-display font-bold text-lg">{titles[docType]}</h3>
          <button
            onClick={onClose}
            className="px-2.5 py-1 rounded-lg bg-white/15 text-xs font-semibold"
          >
            Close
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-3 text-xs text-[#1A1D1A] leading-relaxed">
          {docType === 'dpdp' && (
            <>
              <p className="text-[#5C615C]">
                {notice?.statute || 'Digital Personal Data Protection Act, 2023 & DPDP Rules, 2025 (G.S.R. 846(E), Rule 3)'}
              </p>
              <div className="p-3 rounded-xl bg-[#F2EDE4] space-y-1">
                <div><strong>Data Fiduciary:</strong> {notice?.data_fiduciary || 'DabbaDrop Food Rescue Foundation'}</div>
                <div><strong>Grievance Officer:</strong> {notice?.grievance_officer_email || 'grievance@dabbadrop.in'}</div>
                <div><strong>Policy Version:</strong> {notice?.policy_version || '2025.1-dpdp'}</div>
              </div>
              {(notice?.items || []).map((item) => (
                <div key={item.purpose} className="p-3 rounded-xl border border-[#1A1D1A]/12 space-y-1">
                  <div className="font-bold capitalize">{item.purpose.replace('_', ' ')}</div>
                  <div className="text-[#5C615C]"><strong>Data:</strong> {item.data_items.join(', ')}</div>
                  <div>{item.description}</div>
                </div>
              ))}
              <p className="text-[#5C615C]">
                {notice?.dpb_complaint_note ||
                  'You may withdraw consent, export your data as JSON, or anonymize your account in Profile & KYC.'}
              </p>
            </>
          )}

          {docType === 'terms' && (
            <>
              <p>
                <strong>1. Strict 3-City Geo-Fence:</strong> DabbaDrop operates exclusively in Dehradun (248xxx), Chandigarh (160xxx), and Bangalore (560xxx).
              </p>
              <p>
                <strong>2. Trust &amp; 3-Strike Policy:</strong> Unverified donors are capped at 15 servings per drop. Abuse reports validated by Safety Admins increment strikes; 3 strikes result in automatic suspension across all cities.
              </p>
              <p>
                <strong>3. Privacy-First KYC:</strong> Raw Aadhaar digits are never stored; only one-way SHA-256 reference hashes are retained.
              </p>
            </>
          )}

          {docType === 'fssai' && (
            <>
              <p>
                <strong>FSSAI Food Safety and Standards (Recovery and Distribution of Surplus Food) Regulations, 2019 (Save Food, Share Food / IFSA):</strong>
              </p>
              <ul className="list-disc pl-4 space-y-1.5 text-[#5C615C]">
                <li>Only freshly prepared, unserved, and safely stored food within its safe consumption window may be listed.</li>
                <li>Hot food must be packed in clean, covered food-grade containers and kept free from contamination.</li>
                <li>Every surplus food listing requires live photo evidence and logs the donor&apos;s hygiene declaration timestamp and hashed IP.</li>
                <li>Listings past their expiry window automatically transition to <code>expired</code> and are blocked from handover.</li>
              </ul>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
