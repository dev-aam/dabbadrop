import React from 'react'
import ReactDOM from 'react-dom/client'
import * as Sentry from '@sentry/react'
import App from './App.jsx'
import ErrorBoundary from './components/ErrorBoundary.jsx'
import './index.css'

const sentryDsn = import.meta.env.VITE_SENTRY_DSN
if (sentryDsn) {
  Sentry.init({
    dsn: sentryDsn,
    environment: import.meta.env.MODE,
    sendDefaultPii: false,
    tracesSampleRate: 0.1,
  })
}

const RootTree = sentryDsn ? (
  <Sentry.ErrorBoundary
    fallback={
      <div className="min-h-screen bg-[#FAF8F5] text-[#1A1D1A] flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 p-6 space-y-4 text-center">
          <h1 className="font-display font-bold text-2xl">Something went wrong</h1>
          <button
            onClick={() => window.location.reload()}
            className="px-5 py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
          >
            Reload DabbaDrop
          </button>
        </div>
      </div>
    }
  >
    <App />
  </Sentry.ErrorBoundary>
) : (
  <ErrorBoundary>
    <App />
  </ErrorBoundary>
)

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>{RootTree}</React.StrictMode>
)
