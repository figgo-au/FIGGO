import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/AppLayout'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { SetupPage } from '@/pages/SetupPage'
import { LandingPage } from '@/pages/landing/LandingPage'
import { LoginPage } from '@/pages/auth/LoginPage'
import { SignupPage } from '@/pages/auth/SignupPage'
import { NewListingPage } from '@/pages/products/NewListingPage'
import { ProductFormPage } from '@/pages/products/ProductFormPage'
import { ProductPage } from '@/pages/products/ProductPage'
import { ProductsPage } from '@/pages/products/ProductsPage'
import { ConnectionsPage } from '@/pages/settings/ConnectionsPage'
import { NewPostPage } from '@/pages/posts/NewPostPage'
import { PostPage } from '@/pages/posts/PostPage'
import { PostsPage } from '@/pages/posts/PostsPage'
import { InsightsPage } from '@/pages/insights/InsightsPage'
import { PlatformPostsPage } from '@/pages/insights/PlatformPostsPage'

// Every page of the app. Each one is also listed in backend/app.py, so the server hands
// out the app when someone opens that address directly.
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/setup" element={<SetupPage />} />
        {/* The app, behind login: one frame that stays while the page inside it changes
            (DESIGN.md, "Adding a screen"). */}
        <Route element={<AppLayout />}>
          <Route path="/products" element={<ProductsPage />} />
          <Route path="/products/new" element={<NewListingPage />} />
          <Route path="/products/:id" element={<ProductPage />} />
          <Route path="/products/:id/edit" element={<ProductFormPage />} />
          <Route path="/products/:id/create" element={<NewListingPage />} />
          <Route path="/products/:id/posts/new" element={<NewPostPage />} />
          <Route path="/posts" element={<PostsPage />} />
          <Route path="/posts/:id" element={<PostPage />} />
          <Route path="/settings/connections" element={<ConnectionsPage />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/insights/:platform" element={<PlatformPostsPage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}
