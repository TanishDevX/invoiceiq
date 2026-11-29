import React, { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Upload, ListChecks, ClipboardCheck, BarChart3, FileText } from 'lucide-react'
import { getDashboard } from '../api'
import { ErrorBoundary } from './ErrorBoundary'

function NavItem({ to, icon: Icon, label, badge }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className={({ isActive }) =>
        `flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
          isActive
            ? 'bg-blue-50 text-blue-700 shadow-xs'
            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
        }`
      }
    >
      <Icon size={16} aria-hidden="true" />
      <span>{label}</span>
      {badge > 0 && (
        <span className="ml-1 px-1.5 py-0.5 text-xs font-bold rounded-full bg-amber-500 text-white">
          {badge}
        </span>
      )}
    </NavLink>
  )
}

export default function Layout() {
  const [pendingCount, setPendingCount] = useState(0)
  const location = useLocation()

  useEffect(() => {
    function check() {
      getDashboard()
        .then(d => setPendingCount(d?.pending_review_count || 0))
        .catch(() => {})
    }
    check()
    const id = setInterval(check, 4000)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="bg-white border-b border-slate-200 sticky top-0 z-40 shadow-xs">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <NavLink to="/" className="flex items-center gap-2 text-blue-700 font-bold text-lg focus-visible:ring-blue-500">
            <FileText size={22} aria-hidden="true" />
            <span>InvoiceIQ</span>
          </NavLink>
          <nav className="flex items-center gap-1" aria-label="Main navigation">
            <NavItem to="/" icon={Upload} label="Process" />
            <NavItem to="/runs" icon={ListChecks} label="Runs" />
            <NavItem to="/review" icon={ClipboardCheck} label="Review" badge={pendingCount} />
            <NavItem to="/dashboard" icon={BarChart3} label="Dashboard" />
          </nav>
        </div>
      </header>
      <main className="flex-1 min-h-0 max-w-7xl w-full mx-auto px-4 sm:px-6 py-8">
        <ErrorBoundary key={location.pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>
    </div>
  )
}
