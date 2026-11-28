import React from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { FileText, List, LayoutDashboard } from 'lucide-react'

function NavItem({ to, icon: Icon, label }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className={({ isActive }) =>
        `flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
          isActive
            ? 'bg-blue-50 text-blue-700'
            : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
        }`
      }
    >
      <Icon size={16} aria-hidden="true" />
      {label}
    </NavLink>
  )
}

export default function Layout() {
  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <header className="bg-white border-b border-gray-200 sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <NavLink to="/" className="flex items-center gap-2 text-blue-700 font-bold text-lg">
            <FileText size={22} aria-hidden="true" />
            InvoiceIQ
          </NavLink>
          <nav className="flex items-center gap-1" aria-label="Main navigation">
            <NavItem to="/" icon={FileText} label="Process" />
            <NavItem to="/runs" icon={List} label="Runs" />
            <NavItem to="/dashboard" icon={LayoutDashboard} label="Dashboard" />
          </nav>
        </div>
      </header>
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}
