import { lazy, Suspense } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { EmailLinkHandler } from '@/components/EmailLinkHandler'
import { PalettePicker } from '@/components/PalettePicker'
import { Toaster } from '@/components/ui/sonner'
import { ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'
import { AboutPage } from '@/pages/marketing/AboutPage'
import { LandingPage } from '@/pages/marketing/LandingPage'
import { MarketingLayout } from '@/pages/marketing/MarketingLayout'
import { crmAppRoutes, crmPublicRoutes } from '@/pages/app/crmRoutes'

// The marketing pages load up front; everything behind sign-in is split into its own
// files and fetched on first visit, so the landing page stays small and fast.
const AuthPage = lazy(() => import('@/pages/auth/AuthPage').then(m => ({ default: m.AuthPage })))
const ForgotPasswordPage = lazy(() => import('@/pages/auth/PasswordResetPages').then(m => ({ default: m.ForgotPasswordPage })))
const ResetPasswordPage = lazy(() => import('@/pages/auth/PasswordResetPages').then(m => ({ default: m.ResetPasswordPage })))
const OnboardingPage = lazy(() => import('@/pages/onboarding/OnboardingPage').then(m => ({ default: m.OnboardingPage })))
const AppShell = lazy(() => import('@/pages/app/AppShell').then(m => ({ default: m.AppShell })))
const DashboardPage = lazy(() => import('@/pages/app/DashboardPage').then(m => ({ default: m.DashboardPage })))
const CampaignPage = lazy(() => import('@/pages/app/CampaignPage').then(m => ({ default: m.CampaignPage })))
const AnalyticsPage = lazy(() => import('@/pages/app/AnalyticsPage').then(m => ({ default: m.AnalyticsPage })))
const BusinessPage = lazy(() => import('@/pages/app/BusinessPage').then(m => ({ default: m.BusinessPage })))
const PostsPage = lazy(() => import('@/pages/app/PostsPage').then(m => ({ default: m.PostsPage })))
const CalendarPage = lazy(() => import('@/pages/app/CalendarPage').then(m => ({ default: m.CalendarPage })))
const ComposePage = lazy(() => import('@/pages/app/ComposePage').then(m => ({ default: m.ComposePage })))
const LossCalculatorPage = lazy(() => import('@/pages/marketing/LossCalculatorPage').then(m => ({ default: m.LossCalculatorPage })))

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
        <EmailLinkHandler />
        <Suspense fallback={<div className="min-h-dvh" />}>
        <Routes>
          <Route element={<MarketingLayout />}>
            <Route index element={<LandingPage />} />
            <Route path="about" element={<AboutPage />} />
            <Route path="loss-calculator" element={<LossCalculatorPage />} />
          </Route>
          <Route path="login" element={<AuthPage mode="login" />} />
          <Route path="signup" element={<AuthPage mode="signup" />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="reset-password" element={<ResetPasswordPage />} />
          <Route path="onboarding" element={<OnboardingPage />} />
          <Route path="app" element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="calendar" element={<CalendarPage />} />
            <Route path="posts" element={<PostsPage />} />
            <Route path="new-post" element={<ComposePage />} />
            <Route path="campaign" element={<CampaignPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="business" element={<BusinessPage />} />
            {crmAppRoutes()}
          </Route>
          {crmPublicRoutes()}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </BrowserRouter>
      <Toaster position="top-center" />
      <PalettePicker />
    </QueryClientProvider>
  )
}
