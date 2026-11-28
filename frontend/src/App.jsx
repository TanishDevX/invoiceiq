import React from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { MetaProvider } from './meta.jsx'
import Layout from './components/Layout'
import ProcessPage from './pages/ProcessPage'
import RunPage from './pages/RunPage'
import RunsPage from './pages/RunsPage'
import ReviewPage from './pages/ReviewPage'
import DashboardPage from './pages/DashboardPage'
import './index.css'

export default function App() {
  return (
    <MetaProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<ProcessPage />} />
            <Route path="/runs" element={<RunsPage />} />
            <Route path="/runs/:id" element={<RunPage />} />
            <Route path="/review" element={<ReviewPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </MetaProvider>
  )
}
