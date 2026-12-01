import { useEffect, useRef } from 'react'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
  Tooltip,
} from 'chart.js'
import { CITIES } from '../constants/cities'

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip)

export default function AdminSafetyTab({
  pendingPartners,
  openReports,
  auditLogs,
  cityMetrics,
  onDecidePartner,
  onResolveReport,
  onViewCertificate,
}) {
  const canvasRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    if (!canvasRef.current) return
    if (chartRef.current) {
      chartRef.current.destroy()
    }
    const ctx = canvasRef.current.getContext('2d')
    chartRef.current = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: ['Dehradun', 'Chandigarh', 'Bangalore'],
        datasets: [
          {
            label: 'Meals Rescued Today',
            data: [
              cityMetrics?.dehradun?.meals_today ?? 148,
              cityMetrics?.chandigarh?.meals_today ?? 194,
              cityMetrics?.bangalore?.meals_today ?? 312,
            ],
            backgroundColor: ['#1F6E43', '#E59A1A', '#1A1D1A'],
            borderRadius: 10,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true },
          x: { grid: { display: false } },
        },
      },
    })
    return () => {
      chartRef.current?.destroy()
      chartRef.current = null
    }
  }, [cityMetrics])

  return (
    <section className="space-y-7">
      {/* Unified Onboarding Verification Queue */}
      <div className="card-surface p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-display font-bold text-xl text-[#1A1D1A]">
              Unified partner onboarding queue
            </h3>
            <p className="text-xs text-[#5C615C] mt-0.5">
              Pending NGOs &amp; Restaurants submitted via Partner onboarding. Approving an NGO adds it straight to its city directory.
            </p>
          </div>
          <span className="tabular text-xs font-bold px-2.5 py-1 rounded-full bg-[#E59A1A]/20 text-[#1A1D1A]">
            {pendingPartners.length} pending
          </span>
        </div>

        <div className="space-y-3">
          {pendingPartners.length === 0 ? (
            <div className="p-4 rounded-xl bg-[#F2EDE4] text-xs text-[#5C615C] text-center">
              All partner applications processed.
            </div>
          ) : (
            pendingPartners.map((o) => (
              <div
                key={o.id}
                className="p-4 rounded-xl bg-[#FAF8F5] border border-[#1A1D1A]/12 flex flex-col md:flex-row md:items-center justify-between gap-3"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                        o.partner_type === 'NGO'
                          ? 'bg-[#1F6E43]/15 text-[#1F6E43]'
                          : 'bg-[#E59A1A]/20 text-[#1A1D1A]'
                      }`}
                    >
                      {o.partner_type}
                    </span>
                    <span className="font-display font-bold text-sm">{o.name}</span>
                    <span className="text-xs text-[#5C615C]">
                      {CITIES[o.city]?.name || o.city} ({o.pincode})
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {o.badges.map((b) => (
                      <span
                        key={b}
                        className="text-[11px] px-2 py-0.5 rounded bg-white border border-[#1A1D1A]/12 font-medium"
                      >
                        {b}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="flex gap-2 shrink-0 flex-wrap">
                  {o.certificate_object_key && (
                    <button
                      onClick={() => onViewCertificate?.(o.id)}
                      className="px-3 py-1.5 rounded-lg bg-[#F2EDE4] hover:bg-[#1A1D1A] hover:text-white text-xs font-semibold transition-colors"
                    >
                      View certificate (5m link)
                    </button>
                  )}
                  <button
                    onClick={() => onDecidePartner(o.id, 'approve')}
                    className="px-3.5 py-1.5 rounded-lg bg-[#1F6E43] text-white text-xs font-semibold"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => onDecidePartner(o.id, 'reject')}
                    className="px-3.5 py-1.5 rounded-lg bg-white border border-[#1A1D1A]/20 text-xs font-semibold"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* NGO Abuse Reports Queue */}
      <div className="card-surface p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-display font-bold text-xl text-[#1A1D1A]">
              NGO abuse &amp; safety reports
            </h3>
            <p className="text-xs text-[#5C615C] mt-0.5">
              3 strikes automatically suspend a user across all 3 cities.
            </p>
          </div>
          <span className="tabular text-xs font-bold px-2.5 py-1 rounded-full bg-[#C84B31]/15 text-[#C84B31]">
            {openReports.length} open
          </span>
        </div>

        <div className="space-y-3">
          {openReports.length === 0 ? (
            <div className="p-4 rounded-xl bg-[#F2EDE4] text-xs text-[#5C615C] text-center">
              No open abuse reports.
            </div>
          ) : (
            openReports.map((r) => (
              <div
                key={r.id}
                className="p-4 rounded-xl bg-[#FAF8F5] border border-[#C84B31]/25 flex flex-col md:flex-row md:items-center justify-between gap-3"
              >
                <div>
                  <div className="text-xs font-bold text-[#C84B31]">
                    {r.reason} • {r.city}
                  </div>
                  <div className="text-sm font-bold">
                    {r.target_name}{' '}
                    <span className="text-[11px] font-medium text-[#5C615C]">
                      ({r.target_strikes}/3 strikes)
                    </span>
                  </div>
                  <div className="text-xs text-[#5C615C]">{r.description}</div>
                </div>
                <div className="flex flex-wrap gap-2 shrink-0">
                  <button
                    onClick={() => onResolveReport(r.id, 'dismiss')}
                    className="px-3 py-1.5 rounded-lg bg-white border border-[#1A1D1A]/20 text-xs font-semibold"
                  >
                    Dismiss
                  </button>
                  <button
                    onClick={() => onResolveReport(r.id, 'strike_issued')}
                    className="px-3 py-1.5 rounded-lg bg-[#E59A1A] text-[#1A1D1A] text-xs font-bold"
                  >
                    Issue Strike (+1)
                  </button>
                  <button
                    onClick={() => onResolveReport(r.id, 'suspended')}
                    className="px-3 py-1.5 rounded-lg bg-[#C84B31] text-white text-xs font-semibold"
                  >
                    Suspend
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* 3-City Comparison Chart + Live Audit Log */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 card-surface p-5 space-y-3">
          <h3 className="font-display font-bold text-lg text-[#1A1D1A]">
            3-City meals rescued comparison
          </h3>
          <div className="h-64">
            <canvas ref={canvasRef} />
          </div>
        </div>

        <div className="lg:col-span-6 card-surface p-5 space-y-3">
          <h3 className="font-display font-bold text-lg text-[#1A1D1A]">
            Live safety &amp; audit log
          </h3>
          <div className="divide-y divide-[#1A1D1A]/10 text-xs sm:text-sm max-h-64 overflow-y-auto">
            {auditLogs.map((a) => (
              <div key={a.id} className="py-2.5 flex justify-between gap-3">
                <span>{a.message}</span>
                <span className="tabular text-[11px] text-[#5C615C] shrink-0">
                  {new Date(a.created_at).toLocaleTimeString('en-IN', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
