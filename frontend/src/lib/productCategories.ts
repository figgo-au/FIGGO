// The categories offered on Add product, step 1. One tap picks one; "Something else" lets the
// owner write their own. The business's own kind decides which are shown. Whatever is
// picked is saved as plain text in the product's category (up to 100 characters), so this
// list can change at any time without touching saved products.

import type { Category } from './businessSetup'

export const PRODUCT_CATEGORIES: Record<Exclude<Category, 'other'>, string[]> = {
  cafes_restaurants: ['Coffee', 'Tea', 'Cold drinks', 'Breakfast', 'Lunch and mains', 'Cakes and pastries', 'Desserts', 'Catering'],
  beauty_wellness: ['Skincare', 'Makeup', 'Hair care', 'Fragrance', 'Body care', 'Nails', 'Wellness', 'Treatments'],
  home_living: ['Home décor', 'Furniture', 'Candles and scents', 'Kitchen and dining', 'Bedding and linen', 'Plants', 'Lighting', 'Art and prints'],
  events_party: ['Balloons and décor', 'Party packs', 'Cakes and treats', 'Flowers', 'Hire items', 'Invitations', 'Event packages'],
  health_fitness: ['Supplements', 'Sports nutrition', 'Activewear', 'Gym equipment', 'Classes', 'Recovery'],
  fashion_accessories: ['Clothing', 'Shoes', 'Bags', 'Jewellery', 'Watches', 'Sunglasses', 'Hats and scarves', 'Kids’ clothing'],
  electronics_gadgets: ['Phones and tablets', 'Phone accessories', 'Chargers and cables', 'Audio', 'Smart home', 'Wearables', 'Computer accessories', 'Gaming', 'Cameras'],
  real_estate: ['House', 'Apartment', 'Townhouse', 'Land', 'Rental', 'Commercial'],
}

// A business that is "something else" gets a mix of everyday categories.
const MIXED = ['Gifts', 'Handmade', 'Skincare', 'Clothing', 'Jewellery', 'Home décor', 'Food and drink', 'Pet products', 'Toys and games', 'Books and stationery']

export function categoriesFor(kind: Category): string[] {
  return kind === 'other' ? MIXED : PRODUCT_CATEGORIES[kind]
}

// Whether a saved category is one of the chips (otherwise it was written by the owner and
// shows in the "Something else" box).
export function isListedCategory(kind: Category, category: string): boolean {
  return categoriesFor(kind).includes(category.trim())
}
