import { lazy } from 'react'
import { Navigate, Route } from 'react-router-dom'

// Routes for the CRM side of the app (the 7 Oct scope), kept here so App.tsx only needs one
// line for all of them. Each screen is its own lazily-loaded file.

const ContactsPage = lazy(() => import('@/pages/app/contacts/ContactsPage').then(m => ({ default: m.ContactsPage })))
const ContactDetailPage = lazy(() => import('@/pages/app/contacts/ContactDetailPage').then(m => ({ default: m.ContactDetailPage })))
const SettingsLayout = lazy(() => import('@/pages/app/settings/SettingsLayout').then(m => ({ default: m.SettingsLayout })))
const TeamTab = lazy(() => import('@/pages/app/settings/TeamTab').then(m => ({ default: m.TeamTab })))
const BookingsPage = lazy(() => import('@/pages/app/bookings/BookingsPage').then(m => ({ default: m.BookingsPage })))
const HoursTab = lazy(() => import('@/pages/app/settings/HoursTab').then(m => ({ default: m.HoursTab })))
const InboxPage = lazy(() => import('@/pages/app/inbox/InboxPage').then(m => ({ default: m.InboxPage })))
const AssistantTab = lazy(() => import('@/pages/app/settings/AssistantTab').then(m => ({ default: m.AssistantTab })))
const HostedChatPage = lazy(() => import('@/pages/public/HostedChatPage').then(m => ({ default: m.HostedChatPage })))
const ConnectionsTab = lazy(() => import('@/pages/app/settings/ConnectionsTab').then(m => ({ default: m.ConnectionsTab })))
const ReelLeadPage = lazy(() => import('@/pages/public/ReelLeadPage').then(m => ({ default: m.ReelLeadPage })))
const LinkHubPage = lazy(() => import('@/pages/public/LinkHubPage').then(m => ({ default: m.LinkHubPage })))
const FlashOfferPage = lazy(() => import('@/pages/app/FlashOfferPage').then(m => ({ default: m.FlashOfferPage })))
const LanguagesTab = lazy(() => import('@/pages/app/settings/LanguagesTab').then(m => ({ default: m.LanguagesTab })))
const CallsPage = lazy(() => import('@/pages/app/calls/CallsPage').then(m => ({ default: m.CallsPage })))
const VoiceTestPage = lazy(() => import('@/pages/app/calls/VoiceTestPage').then(m => ({ default: m.VoiceTestPage })))
const ListingsPage = lazy(() => import('@/pages/app/listings/ListingsPage').then(m => ({ default: m.ListingsPage })))
const ListingDetailPage = lazy(() => import('@/pages/app/listings/ListingDetailPage').then(m => ({ default: m.ListingDetailPage })))
const ReferralsPage = lazy(() => import('@/pages/app/listings/ReferralsPage').then(m => ({ default: m.ReferralsPage })))
const RecoveryPage = lazy(() => import('@/pages/app/insights/RecoveryPage').then(m => ({ default: m.RecoveryPage })))
const BusinessPage = lazy(() => import('@/pages/app/BusinessPage').then(m => ({ default: m.BusinessPage })))

/** Children of the /app route. */
export function crmAppRoutes() {
  return (
    <>
      <Route path="contacts" element={<ContactsPage />} />
      <Route path="contacts/:id" element={<ContactDetailPage />} />
      <Route path="bookings" element={<BookingsPage />} />
      <Route path="inbox" element={<InboxPage />} />
      <Route path="flash" element={<FlashOfferPage />} />
      <Route path="calls" element={<CallsPage />} />
      <Route path="calls/try" element={<VoiceTestPage />} />
      <Route path="inbox/:id" element={<InboxPage />} />
      <Route path="listings" element={<ListingsPage />} />
      <Route path="listings/:id" element={<ListingDetailPage />} />
      <Route path="referrals" element={<ReferralsPage />} />
      <Route path="recovery" element={<RecoveryPage />} />
      <Route path="settings" element={<SettingsLayout />}>
        <Route index element={<Navigate to="business" replace />} />
        <Route path="business" element={<BusinessPage />} />
        <Route path="team" element={<TeamTab />} />
        <Route path="hours" element={<HoursTab />} />
        <Route path="assistant" element={<AssistantTab />} />
        <Route path="connections" element={<ConnectionsTab />} />
        <Route path="languages" element={<LanguagesTab />} />
      </Route>
    </>
  )
}

/** Public, customer-facing pages: top-level routes, outside the app and marketing frames. */
export function crmPublicRoutes() {
  return (
    <>
      <Route path="c/:slug" element={<HostedChatPage />} />
      <Route path="r/:slug" element={<ReelLeadPage />} />
      <Route path="l/:slug" element={<LinkHubPage />} />
    </>
  )
}
