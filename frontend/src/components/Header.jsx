import { useState } from 'react'
import { Bell } from 'lucide-react'

export default function Header({
  activeCity,
  onSwitchCity,
  activeTab,
  onSwitchTab,
  currentUser,
  adminCount,
  unreadChatCount = 0,
  notifications = [],
  unreadNotifCount = 0,
  onMarkNotifRead,
  onMarkAllNotifsRead,
  onOpenRoleModal,
}) {
  const [notifOpen, setNotifOpen] = useState(false)

  const kycBadgeText =
    currentUser?.kyc_status === 'verified'
      ? 'Verified'
      : currentUser?.kyc_status === 'pending'
      ? 'Pending'
      : 'Unverified'

  const trustRating = currentUser ? Number(currentUser.trust_rating || 4.8).toFixed(1) : '4.8'

  const tabs = [
    { id: 'ngos', label: 'Connect with NGOs', chatBadge: unreadChatCount },
    { id: 'rescue', label: 'Live rescue map' },
    { id: 'onboarding', label: 'Partner onboarding', dot: true },
    { id: 'thali', label: 'Sponsor a thali' },
    { id: 'profile', label: 'My profile & KYC' },
    { id: 'admin', label: 'Admin & safety', count: adminCount },
  ]

  return (
    <header className="sticky top-0 z-40 bg-[#FAF8F5]/95 backdrop-blur border-b-[1.5px] border-[#1A1D1A]/12">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Top Row: Brand + 3-City Switcher + Quick Profile Pill */}
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          {/* Brand Mark */}
          <button onClick={() => onSwitchTab('ngos')} className="flex items-center gap-2.5 text-left">
            <div className="w-9 h-9 rounded-xl bg-[#1A1D1A] text-[#FAF8F5] flex items-center justify-center">
              <svg
                viewBox="0 0 24 24"
                className="w-5 h-5"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M8 6V4a4 4 0 0 1 8 0v2" />
                <rect x="4" y="6" width="16" height="4" rx="1" />
                <rect x="5" y="10" width="14" height="5" rx="1" />
                <rect x="5" y="15" width="14" height="5" rx="1.5" />
              </svg>
            </div>
            <span className="font-display font-bold text-xl text-[#1A1D1A]">DabbaDrop</span>
          </button>

          {/* Prominent 3-City Geo-Fence Switcher Pill */}
          <div className="flex items-center bg-[#F2EDE4] p-1 rounded-full border border-[#1A1D1A]/15 text-xs sm:text-sm font-semibold">
            {['dehradun', 'chandigarh', 'bangalore'].map((cityKey) => (
              <button
                key={cityKey}
                onClick={() => onSwitchCity(cityKey)}
                className={`city-btn px-3.5 py-1.5 rounded-full transition-colors capitalize ${
                  activeCity === cityKey
                    ? 'bg-[#1A1D1A] text-[#FAF8F5]'
                    : 'text-[#5C615C] hover:text-[#1A1D1A]'
                }`}
              >
                {cityKey}
              </button>
            ))}
          </div>

          {/* Quick Profile Pill + Notification Bell + Role Switcher */}
          <div className="hidden sm:flex items-center gap-2 relative">
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="relative p-2 rounded-xl bg-white border border-[#1A1D1A]/15 hover:border-[#1A1D1A] text-[#1A1D1A]"
              >
                <Bell className="w-4 h-4" />
                {unreadNotifCount > 0 && (
                  <span className="tabular absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-[#C84B31] text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadNotifCount}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 shadow-lg z-50 overflow-hidden">
                  <div className="px-4 py-2.5 bg-[#F2EDE4] border-b border-[#1A1D1A]/10 flex items-center justify-between">
                    <span className="font-display font-bold text-xs text-[#1A1D1A]">
                      Live Alerts &amp; Handovers
                    </span>
                    {unreadNotifCount > 0 && (
                      <button
                        onClick={onMarkAllNotifsRead}
                        className="text-[11px] font-semibold text-[#1F6E43] hover:underline"
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-64 overflow-y-auto divide-y divide-[#1A1D1A]/10">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-xs text-[#5C615C] text-center">
                        No alerts yet. Nearby drops within 5 km appear here live.
                      </div>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          onClick={() => onMarkNotifRead?.(n.id)}
                          className={`w-full text-left px-4 py-2.5 hover:bg-[#FAF8F5] ${
                            !n.is_read ? 'bg-[#1F6E43]/5' : ''
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-bold text-[#1A1D1A]">{n.title}</span>
                            {!n.is_read && <span className="w-2 h-2 rounded-full bg-[#C84B31]" />}
                          </div>
                          <div className="text-[11px] text-[#5C615C] mt-0.5">{n.body}</div>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={onOpenRoleModal}
              title="Switch active RBAC role or sign in"
              className="px-2.5 py-1.5 rounded-xl bg-[#F2EDE4] border border-[#1A1D1A]/15 text-[11px] font-semibold text-[#1A1D1A] hover:border-[#1A1D1A] capitalize"
            >
              Role: {currentUser?.role || 'guest'}
            </button>
            <button
              onClick={() => onSwitchTab('profile')}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white border border-[#1A1D1A]/15 text-xs font-semibold hover:border-[#1A1D1A]"
            >
              <span
                className={`px-1.5 py-0.5 rounded ${
                  currentUser?.kyc_status === 'verified'
                    ? 'bg-[#1F6E43]/15 text-[#1F6E43]'
                    : 'bg-[#F2EDE4] text-[#5C615C]'
                }`}
              >
                {kycBadgeText}
              </span>
              <span className="tabular text-[#1A1D1A]">{trustRating} ★</span>
            </button>
          </div>
        </div>

        {/* Bottom Row: 6 Clean Navigation Tabs */}
        <nav aria-label="Main navigation" className="flex items-center gap-1 overflow-x-auto pb-2.5">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id
            return (
              <button
                key={tab.id}
                onClick={() => onSwitchTab(tab.id)}
                className={`nav-tab px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold whitespace-nowrap transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'bg-[#1A1D1A] text-[#FAF8F5]'
                    : 'text-[#5C615C] hover:bg-[#F2EDE4]'
                }`}
              >
                <span>{tab.label}</span>
                {tab.dot && <span className="w-2 h-2 rounded-full bg-[#1F6E43]" />}
                {typeof tab.chatBadge === 'number' && tab.chatBadge > 0 && (
                  <span className="tabular text-[11px] font-bold px-1.5 py-0.5 rounded-full bg-[#1F6E43] text-white">
                    {tab.chatBadge}
                  </span>
                )}
                {typeof tab.count === 'number' && (
                  <span className="tabular text-[11px] font-bold px-1.5 py-0.5 rounded-full bg-[#C84B31] text-white">
                    {tab.count}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}
