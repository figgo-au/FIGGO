import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { PalettePicker } from '@/components/PalettePicker'
import { Toaster } from '@/components/ui/sonner'
import { ApiError } from '@/lib/api'
import { SESSION_KEY } from '@/lib/session'
import { AboutPage } from '@/pages/marketing/AboutPage'
import { LandingPage } from '@/pages/marketing/LandingPage'
import { MarketingLayout } from '@/pages/marketing/MarketingLayout'
import { AuthPage } from '@/pages/auth/AuthPage'
import { OnboardingPage } from '@/pages/onboarding/OnboardingPage'
import { AppShell } from '@/pages/app/AppShell'
import { ComingSoon } from '@/pages/app/ComingSoon'
import { DashboardPage } from '@/pages/app/DashboardPage'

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
            <Route path="calendar" element={<ComingSoon title="Calendar" body="The new calendar is next on the list. Drag-to-reschedule and the post editor live in the classic app until then." />} />
            <Route path="campaign" element={<ComingSoon title="New campaign" body="The new campaign chat is being rebuilt. You can ask for a campaign in the classic app in the meantime." />} />
            <Route path="analytics" element={<ComingSoon title="Analytics" body="Analytics is being moved over. The full charts are in the classic app for now." />} />
            <Route path="business" element={<ComingSoon title="Business" body="Your profile, brand kit and photos are managed in the classic app for now." />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-center" />
      <PalettePicker />
    </QueryClientProvider>
  )
}
