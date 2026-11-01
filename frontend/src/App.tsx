import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { HomePage } from '@/pages/HomePage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { LoginPage } from '@/pages/auth/LoginPage'
import { SignupPage } from '@/pages/auth/SignupPage'
import { InsightsPage } from '@/pages/insights/InsightsPage'
import { PlatformPostsPage } from '@/pages/insights/PlatformPostsPage'

// Every page of the app. Each one is also listed in backend/app.py, so the server hands
// out the app when someone opens that address directly.
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/insights" element={<InsightsPage />} />
        <Route path="/insights/:platform" element={<PlatformPostsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}
