// "Products" became "Listings" (Kalam, 8 Dec 2026), and their pages moved from /products to
// /listings. Links saved before then (bookmarks, an open tab, a message to a tester) still
// land on the same page: /products/abc/edit?x=1 becomes /listings/abc/edit?x=1.
// Only the screens moved. The API stays at /api/products, and the database table stays
// `products`.

export function fromOldProductsAddress(pathname: string, search = '', hash = ''): string {
  const rest = pathname.replace(/^\/products(?=\/|$)/, '')
  return `/listings${rest}${search}${hash}`
}
