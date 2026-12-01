import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: error?.message || 'Unexpected rendering error' }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#FAF8F5] text-[#1A1D1A] flex items-center justify-center p-6">
          <div className="max-w-md w-full bg-white rounded-2xl border-[1.5px] border-[#1A1D1A]/20 p-6 space-y-4 text-center">
            <h1 className="font-display font-bold text-2xl">Something went wrong</h1>
            <p className="text-xs text-[#5C615C]">{this.state.message}</p>
            <button
              onClick={() => window.location.reload()}
              className="px-5 py-2.5 rounded-xl bg-[#1F6E43] text-white text-xs font-semibold"
            >
              Reload DabbaDrop
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
