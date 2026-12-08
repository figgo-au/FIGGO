import { APP_HOME } from '@/config/nav'

// Every word on the landing page, kept here so the wording can be reviewed and changed
// (Kalam, then Sadaf, Rahman and Nikhil) without touching the layout (pages/landing/).
// FIRST DRAFT, 4 Nov 2026: not yet agreed with anyone.
//
// Rules for this copy (landing.test.ts checks the ones a test can):
// - Only what FIGGO does or is agreed to do (the 7 Oct scope). Nothing from a public
//   directory or marketplace, which isn't in that scope.
// - Each feature says honestly whether it is available yet.
// - No numbers: no prices, percentages, counts or results. Figures we can't stand behind
//   are misleading under Australian Consumer Law.
// - "businesses in Australia", never "small businesses"; FIGGO in capitals.

export type FeatureStatus = 'available' | 'coming_soon'

export const STATUS_LABEL: Record<FeatureStatus, string> = {
  available: 'Available',
  coming_soon: 'Coming soon',
}

export type Feature = { key: string; title: string; body: string; status: FeatureStatus }
export type Step = { title: string; body: string }
export type Question = { q: string; a: string }

// Where the header's links go: sections of this page, by id.
export const NAV = [
  { href: '#how-it-works', label: 'How it works' },
  { href: '#features', label: 'Features' },
  { href: '#faq', label: 'FAQ' },
] as const

export const HERO = {
  eyebrow: 'Early access · For businesses in Australia',
  // Shown as three parts so the page can colour them like Sadaf's samples.
  title: ['Everything,', 'figured', 'out.'] as const,
  body:
    // "will": every feature is still coming soon (FEATURES below). Change with them.
    'FIGGO will plan and write your social posts, keep every enquiry in one place, and ' +
    'answer your phone when you can\'t. You stay in charge: nothing goes out until you approve it.',
  // Where it goes depends on who is looking (lib/getStarted.ts).
  primary: { label: 'Get started' },
  secondary: { href: '#how-it-works', label: 'See how it works' },
}

// The kinds of business FIGGO is for: the same list as business set-up.
export const BUSINESS_TYPES = [
  'Cafés & Restaurants',
  'Beauty & Wellness',
  'Home & Living',
  'Events & Party Services',
  'Health & Fitness',
  'Fashion & Accessories',
  'Real Estate',
  'Professional Services',
]

export const STEPS: Step[] = [
  {
    title: 'Tell FIGGO about your business',
    body: 'What you sell, who you sell to, and how you like to sound. Plain words, no marketing jargon.',
  },
  {
    title: 'FIGGO drafts the work',
    body: 'Posts for Instagram and Facebook, and listings for your products and services, written in your voice.',
  },
  {
    title: 'You approve, FIGGO does the rest',
    body: 'Approve or edit each post before it goes out. Enquiries from every channel land in one place.',
  },
]

// The demo video (made by Sadaf and Rahman, 13 Nov). The video itself says "Concept preview —
// features in development", so the line under it says the same: nothing in it is available
// yet. It is at the top of the page, beside the headline (Sadaf, 18 Nov). The file sits in
// the repo for now (assets/landing/); YouTube later (Kalam, 13 Nov).
export const DEMO = {
  // The line under the video.
  note: 'Concept preview · features in development',
  // What a screen reader says the video is.
  label: 'FIGGO concept preview video',
  // For a browser that can't play it.
  fallback: 'Your browser can\'t play this video.',
}

export const FEATURES: Feature[] = [
  {
    key: 'posts',
    title: 'Social posts, written for you',
    body: 'FIGGO plans your posts and writes them in your voice. Each one waits for your approval before it is published.',
    status: 'coming_soon',
  },
  {
    key: 'listings',
    title: 'Product and service listings',
    body: 'Add what you sell once. FIGGO helps polish the wording, using only the details and prices you give it.',
    status: 'coming_soon',
  },
  {
    key: 'insights',
    title: 'See how your posts are doing',
    body: 'Instagram and Facebook, each counted on its own, with posts made through FIGGO kept apart from the rest.',
    status: 'coming_soon',
  },
  {
    key: 'enquiries',
    title: 'Never miss an enquiry',
    body: 'A chat on your website and a simple pop-up form turn visitors into enquiries, all in one inbox.',
    status: 'coming_soon',
  },
  {
    key: 'crm',
    title: 'Contacts and bookings in one place',
    body: 'Everyone who gets in touch, their conversations and their bookings, without a spreadsheet.',
    status: 'coming_soon',
  },
  {
    key: 'voice',
    title: 'An AI receptionist for your phone',
    body: 'Answers when you can\'t, asks the right questions and books the job, so a missed call isn\'t a missed customer.',
    status: 'coming_soon',
  },
]

export const TRUST = [
  {
    title: 'You approve everything',
    body: 'No post is published and no message is sent on your behalf without your say-so.',
  },
  {
    title: 'No made-up figures',
    body: 'FIGGO never invents prices, discounts or results. It uses only the details you give it.',
  },
  {
    title: 'Your business, kept separate',
    body: 'Each business sees only its own customers, posts and numbers.',
  },
]

export const FAQ: Question[] = [
  {
    q: 'Who is FIGGO for?',
    a: 'Businesses in Australia: anyone who wins work when people get in touch, from cafés and salons to trades and real estate.',
  },
  {
    q: 'Do I need to be good at social media?',
    a: 'No. Tell FIGGO about your business in your own words and it does the drafting. You only decide what goes out.',
  },
  {
    q: 'Will FIGGO post without asking me?',
    a: 'Never. Every post waits for your approval, and you can edit it first.',
  },
  {
    q: 'Which platforms does it work with?',
    a: 'Instagram and Facebook first. More will follow.',
  },
  {
    q: 'Can I use it now?',
    a: 'FIGGO is in early access. Create an account and we\'ll let you know as each feature opens.',
  },
]

export const CLOSING = {
  title: 'Get your business figured out.',
  body: 'Create your account now and be among the first to use FIGGO.',
  cta: { label: 'Get started' },               // goes where HERO.primary does
}

// The pages a link on the landing page may lead to (landing.test.ts checks each link).
export const KNOWN_PAGES = ['/signup', '/login', APP_HOME]
