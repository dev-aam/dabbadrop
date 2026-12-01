import { useCallback, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken } from './api/client'
import AdminSafetyTab from './components/AdminSafetyTab'
import Header from './components/Header'
import LiveRescueMapTab from './components/LiveRescueMapTab'
import { LegalFooter, LegalModal } from './components/LegalModals'
import {
  LightboxModal,
  PingModal,
  RateModal,
  ReportModal,
  RoleModal,
  UpiModal,
} from './components/Modals'
import NgoDirectoryTab from './components/NgoDirectoryTab'
import PartnerOnboardingTab from './components/PartnerOnboardingTab'
import ProfileKycTab from './components/ProfileKycTab'
import SendFoodDrawer from './components/SendFoodDrawer'
import SponsorThaliTab from './components/SponsorThaliTab'
import { CITIES } from './constants/cities'

export default function App() {
  const [activeCity, setActiveCity] = useState('dehradun')
  const [activeTab, setActiveTab] = useState('ngos')
  const [currentUser, setCurrentUser] = useState(null)
  const [reviews, setReviews] = useState([])
  const [ngos, setNgos] = useState([])
  const [ngoSearch, setNgoSearch] = useState('')
  const [listings, setListings] = useState([])
  const [analytics, setAnalytics] = useState(null)
  const [adminData, setAdminData] = useState({
    pending_partners: [],
    open_reports: [],
    audit_logs: [],
  })

  // Send food drawer & modal states
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerNgoId, setDrawerNgoId] = useState(null)
  const [pingNgo, setPingNgo] = useState(null)
  const [lightboxListing, setLightboxListing] = useState(null)
  const [rateListing, setRateListing] = useState(null)
  const [reportListing, setReportListing] = useState(null)
  const [upiModalOpen, setUpiModalOpen] = useState(false)
  const [roleModalOpen, setRoleModalOpen] = useState(false)
  const [legalDoc, setLegalDoc] = useState(null)

  // Sponsor a Thali state
  const [thaliAmt, setThaliAmt] = useState(150)
  const [thaliNgoId, setThaliNgoId] = useState('')
  const [thaliDonorName, setThaliDonorName] = useState('')
  const [thaliReceipt, setThaliReceipt] = useState(null)

  // Live notifications & unread chat
  const [notifications, setNotifications] = useState([])
  const [unreadNotifCount, setUnreadNotifCount] = useState(0)
  const [unreadChatCount, setUnreadChatCount] = useState(0)

  // Toast stack
  const [toasts, setToasts] = useState([])

  const showToast = useCallback((msg, tone = 'ink') => {
    const id = Date.now() + Math.random()
    setToasts((prev) => [...prev, { id, msg, tone }])
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 3200)
  }, [])

  const bootstrapSession = useCallback(async () => {
    try {
      if (getStoredToken()) {
        const me = await api.getMe()
        setCurrentUser(me.user)
        setReviews(me.reviews)
        return
      }
    } catch {
      setStoredToken(null)
    }
    try {
      const auth = await api.demoSession('donor', 'dehradun')
      setStoredToken(auth.access_token)
      setCurrentUser(auth.user)
      const me = await api.getMe()
      setReviews(me.reviews)
    } catch (err) {
      if (err.status !== 403) {
        showToast(err.message, 'sindoor')
      }
    }
  }, [showToast])

  const refreshData = useCallback(
    async (city = activeCity) => {
      try {
        const [ngoList, listingList, cityStats] = await Promise.all([
          api.getCityNgos(city),
          api.getListings(city, CITIES[city].lat, CITIES[city].lng),
          api.getCityAnalytics(),
        ])
        setNgos(ngoList)
        setListings(listingList)
        setAnalytics(cityStats)
      } catch (err) {
        showToast(err.message, 'sindoor')
      }
    },
    [activeCity, showToast]
  )

  const refreshAdminData = useCallback(async () => {
    try {
      // If current user is admin use their token; otherwise fetch a scoped admin demo token for viva inspection
      let token = undefined
      if (currentUser?.role !== 'admin') {
        const adminAuth = await api.demoSession('admin', activeCity)
        token = adminAuth.access_token
      }
      const data = await api.getAdminModeration(token)
      setAdminData(data)
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }, [currentUser?.role, activeCity, showToast])

  useEffect(() => {
    bootstrapSession()
  }, [bootstrapSession])

  useEffect(() => {
    refreshData(activeCity)
  }, [activeCity, refreshData])

  const refreshLiveInbox = useCallback(async () => {
    if (!getStoredToken()) return
    try {
      const [notifData, threads] = await Promise.all([
        api.getNotifications(),
        api.getChatThreads(),
      ])
      setNotifications(notifData.items || [])
      setUnreadNotifCount(notifData.unread_count || 0)
      const totalUnreadChat = (threads || []).reduce((acc, t) => acc + (t.unread_count || 0), 0)
      setUnreadChatCount(totalUnreadChat)
    } catch {
      // silent when guest
    }
  }, [])

  useEffect(() => {
    if (!currentUser) return
    refreshLiveInbox()
    const token = getStoredToken()
    if (!token) return
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/notifications?token=${encodeURIComponent(token)}`)
    ws.onmessage = (evt) => {
      try {
        const notif = JSON.parse(evt.data)
        setNotifications((prev) => [notif, ...prev.filter((x) => x.id !== notif.id)])
        setUnreadNotifCount((c) => c + 1)
        showToast(`${notif.title}: ${notif.body}`, 'coriander')
      } catch {
        // ignore
      }
    }
    return () => ws.close()
  }, [currentUser?.id, refreshLiveInbox, showToast])

  useEffect(() => {
    if (activeTab === 'admin') {
      refreshAdminData()
    }
  }, [activeTab, refreshAdminData])

  async function handleEmailLogin(email, password) {
    try {
      const auth = await api.login(email, password)
      setStoredToken(auth.access_token)
      setCurrentUser(auth.user)
      const me = await api.getMe()
      setReviews(me.reviews)
      setRoleModalOpen(false)
      showToast(`Signed in as ${auth.user.full_name} (${auth.user.role}).`, 'coriander')
      if (activeTab === 'admin' && auth.user.role === 'admin') {
        refreshAdminData()
      }
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleSwitchRole(role) {
    try {
      const auth = await api.demoSession(role, activeCity)
      setStoredToken(auth.access_token)
      setCurrentUser(auth.user)
      const me = await api.getMe()
      setReviews(me.reviews)
      setRoleModalOpen(false)
      showToast(`Switched active session to ${auth.user.full_name} (${auth.user.role}).`, 'coriander')
      if (activeTab === 'admin' && role === 'admin') {
        refreshAdminData()
      }
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleClaimBatch(listingId) {
    try {
      let token = undefined
      if (currentUser?.role !== 'ngo' && currentUser?.role !== 'admin') {
        const ngoAuth = await api.demoSession('ngo', activeCity)
        token = ngoAuth.access_token
      }
      const res = await api.claimListing(listingId, token)
      showToast(res.message, 'coriander')
      await refreshData(activeCity)
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleVerifyPin(listingId, pin) {
    if (!/^\d{4}$/.test(pin.trim())) {
      showToast('Enter the 4-digit Pickup PIN.', 'sindoor')
      return
    }
    try {
      // Verify as listing owner or admin if current user isn't the donor of that seeded batch
      let res
      try {
        res = await api.verifyPin(listingId, pin.trim())
      } catch (err) {
        if (err.status === 403) {
          const adminAuth = await api.demoSession('admin', activeCity)
          res = await api.verifyPin(listingId, pin.trim(), adminAuth.access_token)
        } else {
          throw err
        }
      }
      showToast(res.message, 'coriander')
      await refreshData(activeCity)
      setRateListing({
        id: res.listing_id,
        claim_id: res.claim_id,
        donor_id: res.donor_id,
        donor_name: res.donor_name,
        batch_code: res.batch_code,
      })
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleRateSubmit(listing, stars, description) {
    try {
      let token = undefined
      if (currentUser?.role !== 'ngo' && currentUser?.role !== 'admin') {
        const ngoAuth = await api.demoSession('ngo', activeCity)
        token = ngoAuth.access_token
      }
      await api.rateOrReport(
        {
          claim_id: listing.claim_id,
          listing_id: listing.id,
          target_user_id: listing.donor_id,
          stars,
          is_abuse_report: false,
          description,
        },
        token
      )
      setRateListing(null)
      showToast('Donor rating recorded!', 'coriander')
      await refreshData(activeCity)
      const me = await api.getMe()
      setCurrentUser(me.user)
      setReviews(me.reviews)
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleReportSubmit(listing, reason, description) {
    try {
      let token = undefined
      if (currentUser?.role !== 'ngo' && currentUser?.role !== 'admin') {
        const ngoAuth = await api.demoSession('ngo', activeCity)
        token = ngoAuth.access_token
      }
      await api.rateOrReport(
        {
          listing_id: listing.id,
          target_user_id: listing.donor_id,
          is_abuse_report: true,
          reason,
          description,
        },
        token
      )
      setReportListing(null)
      showToast('Report sent to Admin & safety queue.', 'sindoor')
      await refreshData(activeCity)
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleStartThaliCheckout() {
    try {
      const ngoId = Number(thaliNgoId || ngos[0]?.id)
      const order = await api.createDonationOrder({
        donor_name: thaliDonorName.trim() || currentUser?.full_name || 'Aarav Rawat',
        ngo_id: ngoId,
        city: activeCity,
        amount_inr: thaliAmt,
      })

      if (order.mode === 'mock') {
        setUpiModalOpen(true)
        return
      }

      if (!window.Razorpay) {
        await new Promise((resolve, reject) => {
          const script = document.createElement('script')
          script.src = 'https://checkout.razorpay.com/v1/checkout.js'
          script.onload = resolve
          script.onerror = () => reject(new Error('Failed to load Razorpay Checkout'))
          document.body.appendChild(script)
        })
      }

      const rzp = new window.Razorpay({
        key: order.key_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: 'DabbaDrop',
        description: `Sponsor Thali at ${order.ngo_name}`,
        order_id: order.order_id,
        method: { upi: true },
        handler: async () => {
          showToast('Verifying payment via Razorpay webhook...', 'ink')
          for (let i = 0; i < 10; i += 1) {
            await new Promise((r) => setTimeout(r, 1200))
            const st = await api.getDonationStatus(order.order_id)
            if (st.status === 'paid') {
              setThaliReceipt(st)
              showToast(`Thank you! ${st.thali_count} thalis sponsored.`, 'coriander')
              await refreshData(activeCity)
              return
            }
          }
          showToast('Payment pending webhook confirmation.', 'ink')
        },
      })
      rzp.open()
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleConfirmUpi() {
    try {
      const ngoId = Number(thaliNgoId || ngos[0]?.id)
      const res = await api.sponsorThali({
        donor_name: thaliDonorName.trim() || currentUser?.full_name || 'Aarav Rawat',
        ngo_id: ngoId,
        city: activeCity,
        amount_inr: thaliAmt,
      })
      setThaliReceipt(res)
      setUpiModalOpen(false)
      showToast(`Thank you! ${res.thali_count} thalis sponsored.`, 'coriander')
      await refreshData(activeCity)
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  function handleCopyReceipt() {
    if (!thaliReceipt) return
    const text = `DabbaDrop Receipt ${thaliReceipt.receipt_code}: Sponsored ${thaliReceipt.thali_count} thalis (₹${thaliReceipt.amount_inr}) at ${thaliReceipt.ngo_name} (${thaliReceipt.city_name}).`
    navigator.clipboard?.writeText(text).catch(() => {})
    showToast('Receipt copied to clipboard.', 'ink')
  }

  async function handleDecidePartner(partnerId, action) {
    try {
      let token = undefined
      if (currentUser?.role !== 'admin') {
        const adminAuth = await api.demoSession('admin', activeCity)
        token = adminAuth.access_token
      }
      const res = await api.resolveModeration(partnerId, 'partner', action, token)
      showToast(res.message, action === 'approve' ? 'coriander' : 'sindoor')
      await Promise.all([refreshAdminData(), refreshData(activeCity)])
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleViewPartnerCertificate(partnerId) {
    try {
      let token = undefined
      if (currentUser?.role !== 'admin') {
        const adminAuth = await api.demoSession('admin', activeCity)
        token = adminAuth.access_token
      }
      const res = await api.getAdminPartnerDocumentUrl(partnerId, token)
      window.open(res.signed_url, '_blank', 'noopener,noreferrer')
      await refreshAdminData()
      showToast('Opened 5-minute signed certificate link (audited).', 'coriander')
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  async function handleResolveReport(reportId, action) {
    try {
      let token = undefined
      if (currentUser?.role !== 'admin') {
        const adminAuth = await api.demoSession('admin', activeCity)
        token = adminAuth.access_token
      }
      const res = await api.resolveModeration(reportId, 'report', action, token)
      showToast(res.message, action === 'dismiss' ? 'ink' : 'sindoor')
      await Promise.all([refreshAdminData(), refreshData(activeCity)])
    } catch (err) {
      showToast(err.message, 'sindoor')
    }
  }

  const toastStyles = {
    ink: 'bg-[#1A1D1A] text-[#FAF8F5]',
    coriander: 'bg-[#1F6E43] text-white',
    sindoor: 'bg-[#C84B31] text-white',
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Header
        activeCity={activeCity}
        onSwitchCity={(city) => setActiveCity(city)}
        activeTab={activeTab}
        onSwitchTab={(tab) => setActiveTab(tab)}
        currentUser={currentUser}
        adminCount={analytics?.admin_pending_count ?? 4}
        unreadChatCount={unreadChatCount}
        notifications={notifications}
        unreadNotifCount={unreadNotifCount}
        onMarkNotifRead={async (id) => {
          await api.markNotificationRead(id)
          refreshLiveInbox()
        }}
        onMarkAllNotifsRead={async () => {
          await api.markAllNotificationsRead()
          refreshLiveInbox()
        }}
        onOpenRoleModal={() => setRoleModalOpen(true)}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-7">
        {activeTab === 'ngos' && (
          <NgoDirectoryTab
            activeCity={activeCity}
            ngos={ngos}
            cityMetric={analytics?.cities?.[activeCity]}
            searchQuery={ngoSearch}
            onSearchChange={setNgoSearch}
            onOpenSendFood={(ngoId) => {
              setDrawerNgoId(ngoId)
              setDrawerOpen(true)
            }}
            onSwitchTab={setActiveTab}
            onOpenPingModal={(ngo) => setPingNgo(ngo)}
          />
        )}

        {activeTab === 'rescue' && (
          <LiveRescueMapTab
            activeCity={activeCity}
            ngos={ngos}
            listings={listings}
            onOpenSendFood={(ngoId) => {
              setDrawerNgoId(ngoId)
              setDrawerOpen(true)
            }}
            onClaimBatch={handleClaimBatch}
            onVerifyPin={handleVerifyPin}
            onOpenLightbox={(b) => setLightboxListing(b)}
            onOpenRateModal={(b) => setRateListing(b)}
            onOpenReportModal={(b) => setReportListing(b)}
          />
        )}

        {activeTab === 'onboarding' && (
          <PartnerOnboardingTab
            onSubmitted={() => refreshData(activeCity)}
            showToast={showToast}
          />
        )}

        {activeTab === 'thali' && (
          <SponsorThaliTab
            activeCity={activeCity}
            ngos={ngos}
            thalisTotal={analytics?.thalis_total ?? 142}
            selectedAmt={thaliAmt}
            onSelectAmt={setThaliAmt}
            selectedNgoId={thaliNgoId}
            onSelectNgoId={setThaliNgoId}
            donorName={thaliDonorName}
            onDonorNameChange={setThaliDonorName}
            onOpenUpiModal={handleStartThaliCheckout}
            receipt={thaliReceipt}
            onCopyReceipt={handleCopyReceipt}
          />
        )}

        {activeTab === 'profile' && (
          <ProfileKycTab
            currentUser={currentUser}
            reviews={reviews}
            onKycSuccess={async () => {
              const me = await api.getMe()
              setCurrentUser(me.user)
              setReviews(me.reviews)
            }}
            onAccountErased={() => {
              setStoredToken(null)
              setCurrentUser(null)
              setReviews([])
              setRoleModalOpen(true)
            }}
            showToast={showToast}
          />
        )}

        {activeTab === 'admin' && (
          <AdminSafetyTab
            pendingPartners={adminData.pending_partners}
            openReports={adminData.open_reports}
            auditLogs={adminData.audit_logs}
            cityMetrics={analytics?.cities}
            onDecidePartner={handleDecidePartner}
            onResolveReport={handleResolveReport}
            onViewCertificate={handleViewPartnerCertificate}
          />
        )}
      </main>

      <SendFoodDrawer
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        activeCity={activeCity}
        ngos={ngos}
        initialNgoId={drawerNgoId}
        currentUser={currentUser}
        onSuccess={() => refreshData(activeCity)}
        showToast={showToast}
      />

      <PingModal
        ngo={pingNgo}
        currentUser={currentUser}
        onClose={() => setPingNgo(null)}
        onUnreadRefresh={refreshLiveInbox}
        showToast={showToast}
      />
      <LightboxModal listing={lightboxListing} onClose={() => setLightboxListing(null)} />
      <RateModal
        listing={rateListing}
        onClose={() => setRateListing(null)}
        onSubmit={handleRateSubmit}
      />
      <ReportModal
        listing={reportListing}
        onClose={() => setReportListing(null)}
        onSubmit={handleReportSubmit}
      />
      <UpiModal
        isOpen={upiModalOpen}
        onClose={() => setUpiModalOpen(false)}
        onConfirm={handleConfirmUpi}
      />
      <RoleModal
        isOpen={roleModalOpen}
        currentUser={currentUser}
        onClose={() => setRoleModalOpen(false)}
        onSwitchRole={handleSwitchRole}
        onEmailLogin={handleEmailLogin}
        onAuthSuccess={async (auth) => {
          setStoredToken(auth.access_token)
          setCurrentUser(auth.user)
          const me = await api.getMe()
          setReviews(me.reviews)
          setRoleModalOpen(false)
        }}
        showToast={showToast}
      />

      <LegalFooter onOpenLegal={(doc) => setLegalDoc(doc)} />
      <LegalModal docType={legalDoc} onClose={() => setLegalDoc(null)} />

      {/* Toast Stack */}
      <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto px-4 py-3 rounded-xl text-xs font-semibold shadow-md ${
              toastStyles[t.tone] || toastStyles.ink
            }`}
          >
            {t.msg}
          </div>
        ))}
      </div>
    </div>
  )
}
