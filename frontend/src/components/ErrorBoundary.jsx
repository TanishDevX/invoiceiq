import React, { Component } from 'react'
import { AlertCircle, RotateCcw } from 'lucide-react'

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null, errorInfo: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, errorInfo) {
    console.error('Uncaught error in ErrorBoundary:', error, errorInfo)
    this.setState({ errorInfo })
  }

  handleReload = () => {
    window.location.reload()
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-6 my-6 shadow-sm">
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-lg bg-rose-100 text-rose-700 shrink-0">
              <AlertCircle size={22} />
            </div>
            <div className="flex-1 min-w-0">
              <h2 className="text-base font-bold text-rose-900">Something went wrong</h2>
              <p className="text-xs text-rose-700 mt-1">
                An unexpected rendering error occurred in this view.
              </p>

              {this.state.error && (
                <div className="mt-3 p-3 bg-white/80 rounded-lg border border-rose-200 text-xs text-rose-800 font-mono overflow-auto max-h-32">
                  {this.state.error.toString()}
                </div>
              )}

              {this.state.errorInfo?.componentStack && (
                <details className="mt-2 text-2xs text-rose-600">
                  <summary className="cursor-pointer font-medium hover:underline">Component Stack Trace</summary>
                  <pre className="mt-1 p-2 bg-rose-100/50 rounded overflow-auto max-h-40 font-mono">
                    {this.state.errorInfo.componentStack}
                  </pre>
                </details>
              )}

              <div className="mt-4">
                <button
                  type="button"
                  onClick={this.handleReload}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-rose-600 hover:bg-rose-700 text-white transition-colors cursor-pointer"
                >
                  <RotateCcw size={13} />
                  <span>Reload page</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
