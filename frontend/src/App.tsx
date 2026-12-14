import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AppLayout } from '@/components/AppLayout'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { SetupPage } from '@/pages/SetupPage'
import { AppHomePage } from '@/pages/home/AppHomePage'
import { CampaignsPage } from '@/pages/campaigns/CampaignsPage'
import { LandingPage } from '@/pages/landing/LandingPage'
import { LossCalculatorPage } from '@/pages/landing/LossCalculatorPage'
import { ForgotPasswordPage } from '@/pages/auth/ForgotPasswordPage'
import { LoginPage } from '@/pages/auth/LoginPage'
import { ResetPasswordPage } from '@/pages/auth/ResetPasswordPage'
import { SignupPage } from '@/pages/auth/SignupPage'
import { NewListingPage } from '@/pages/products/NewListingPage'
import { ProductFormPage } from '@/pages/products/ProductFormPage'
import { ListingChatView, ListingDetailsView, ListingPicturesView, ListingReelsView, ProductPage } from '@/pages/products/ProductPage'
import { ProductsPage } from '@/pages/products/ProductsPage'
import { AboutPage } from '@/pages/settings/AboutPage'
import { ConnectionsPage } from '@/pages/settings/ConnectionsPage'
import { NewPostPage } from '@/pages/posts/NewPostPage'
import { PostPage } from '@/pages/posts/PostPage'
import { PostsPage } from '@/pages/posts/PostsPage'
import { InsightsPage } from '@/pages/insights/InsightsPage'
import { PlatformPostsPage } from '@/pages/insights/PlatformPostsPage'
import { fromOldProductsAddress } from '@/lib/oldAddress'

// Every page of the app. Each one is also listed in backend/app.py, so the server hands
// out the app when someone opens that address directly.
//
// "Products" are called "Listings" on screen (Kalam, 8 Dec 2026), so their pages live at
// /listings. The code keeps the word "product" (ProductPage, /api/products, the `products`
// table): only what people see changed. Old /products links redirect.
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/loss-calculator" element={<LossCalculatorPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/setup" element={<SetupPage />} />
        {/* The app, behind login: one frame that stays while the page inside it changes
            (DESIGN.md, "Adding a screen"). */}
        <Route element={<AppLayout />}>
          <Route path="/home" element={<AppHomePage />} />
          <Route path="/campaigns" element={<CampaignsPage />} />
          <Route path="/campaigns/:id" element={<CampaignsPage />} />
          <Route path="/listings" element={<ProductsPage />} />
          <Route path="/listings/new" element={<NewListingPage />} />
          <Route path="/listings/:id" element={<ProductPage />}>
            <Route index element={<ListingDetailsView />} />
            <Route path="pictures" element={<ListingPicturesView />} />
            <Route path="reels" element={<ListingReelsView />} />
            <Route path="chat" element={<ListingChatView />} />
          </Route>
          <Route path="/listings/:id/edit" element={<ProductFormPage />} />
          <Route path="/listings/:id/create" element={<NewListingPage />} />
          <Route path="/listings/:id/posts/new" element={<NewPostPage />} />
          <Route path="/posts" element={<PostsPage />} />
          <Route path="/posts/:id" element={<PostPage />} />
          <Route path="/settings/about" element={<AboutPage />} />
          <Route path="/settings/connections" element={<ConnectionsPage />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/insights/:platform" element={<PlatformPostsPage />} />
        </Route>
        <Route path="/products/*" element={<OldProductsAddress />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}

// Outside the app's frame, so an old link moves on before anything is loaded.
function OldProductsAddress() {
  const { pathname, search, hash } = useLocation()
  return <Navigate to={fromOldProductsAddress(pathname, search, hash)} replace />
}
