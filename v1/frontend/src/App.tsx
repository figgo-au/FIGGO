import { lazy, Suspense } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { PalettePicker } from '@/components/PalettePicker'
import { Toaster } from '@/components/ui/sonner'
import { ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'
import { AboutPage } from '@/pages/marketing/AboutPage'
import { LandingPage } from '@/pages/marketing/LandingPage'
import { MarketingLayout } from '@/pages/marketing/MarketingLayout'

// The marketing pages load up front; everything behind sign-in is split into its own
// files and fetched on first visit, so the landing page stays small and fast.
const AuthPage = lazy(() => import('@/pages/auth/AuthPage').then(m => ({ default: m.AuthPage })))
const OnboardingPage = lazy(() => import('@/pages/onboarding/OnboardingPage').then(m => ({ default: m.OnboardingPage })))
const AppShell = lazy(() => import('@/pages/app/AppShell').then(m => ({ default: m.AppShell })))
const DashboardPage = lazy(() => import('@/pages/app/DashboardPage').then(m => ({ default: m.DashboardPage })))
const CalendarPage = lazy(() => import('@/pages/app/CalendarPage').then(m => ({ default: m.CalendarPage })))
const ComingSoon = lazy(() => import('@/pages/app/ComingSoon').then(m => ({ default: m.ComingSoon })))

const queryClient: QueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // A 401/409 won't fix itself by retrying; a network blip might.
      retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2,
      refetchOnWindowFocus: true,
    },
  },
})

// A session can expire, or onboarding turn out unfinished, while a page is open. Any
// call that discovers it updates the session, and the /app gate redirects accordingly.
queryClient.getQueryCache().subscribe(ev => {
  const e = ev.query.state.error
  if (!(e instanceof ApiError) || ev.query.queryKey[0] === SESSION_KEY[0]) return
  if (e.status === 401) queryClient.setQueryData(SESSION_KEY, { signed_in: false })
  if (e.code === 'onboarding_required') void queryClient.invalidateQueries({ queryKey: SESSION_KEY })
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<div className="min-h-dvh" />}>
        <Routes>
          <Route element={<MarketingLayout />}>
            <Route index element={<LandingPage />} />
            <Route path="about" element={<AboutPage />} />
          </Route>
          <Route path="login" element={<AuthPage mode="login" />} />
          <Route path="signup" element={<AuthPage mode="signup" />} />
          <Route path="onboarding" element={<OnboardingPage />} />
          <Route path="app" element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="calendar" element={<CalendarPage />} />
            <Route path="campaign" element={<ComingSoon title="New campaign" body="The new campaign chat is being rebuilt. You can ask for a campaign in the classic app in the meantime." />} />
            <Route path="analytics" element={<ComingSoon title="Analytics" body="Analytics is being moved over. The full charts are in the classic app for now." />} />
            <Route path="business" element={<ComingSoon title="Business" body="Your profile, brand kit and photos are managed in the classic app for now." />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </BrowserRouter>
      <Toaster position="top-center" />
      <PalettePicker />
    </QueryClientProvider>
  )
}
