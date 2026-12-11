// Campaigns (a preview, 9 Dec 2026): the ideas shown under "What's on your mind today?",
// picked for the kind of business. Tapping one puts its words in the message box, for the
// owner to change before sending. Four per kind, so they fit a 2 x 2 grid.
//
// The words follow DESIGN.md, section 8: plain, written as the owner would say it, and no
// figures (no prices, percentages or counts the business didn't give).

import type { Category } from './businessSetup'

// What the idea is about; the screen gives each one its icon.
export type IdeaKind = 'new' | 'rent' | 'season' | 'offer' | 'busy' | 'story'
export type CampaignIdea = { kind: IdeaKind; title: string; prompt: string }

export const CAMPAIGN_IDEAS: Record<Category, CampaignIdea[]> = {
  real_estate: [
    { kind: 'new', title: 'New listing', prompt: 'I have a new flat listing. Plan a week of posts to build interest before the first open home.' },
    { kind: 'rent', title: 'Room for rent', prompt: 'I have a room for rent. Help me find a good tenant quickly.' },
    { kind: 'season', title: 'Christmas offer', prompt: 'Plan a Christmas campaign: thank our clients and offer a free appraisal before the new year.' },
    { kind: 'story', title: 'Just sold', prompt: 'We just sold a home. Share the news and find more sellers in the same suburb.' },
  ],
  cafes_restaurants: [
    { kind: 'new', title: 'New on the menu', prompt: 'We have a new dish. Plan a week of posts to get people in to try it.' },
    { kind: 'season', title: 'Christmas bookings', prompt: 'Fill our tables for Christmas parties and end-of-year lunches.' },
    { kind: 'busy', title: 'Quiet afternoons', prompt: 'Bring more people in on our quiet weekday afternoons.' },
    { kind: 'story', title: 'Meet the team', prompt: 'Introduce our chef and the people behind the coffee.' },
  ],
  beauty_wellness: [
    { kind: 'new', title: 'New treatment', prompt: 'Launch a new treatment and fill its first weeks of bookings.' },
    { kind: 'season', title: 'Christmas gift cards', prompt: 'Sell our gift cards as Christmas presents.' },
    { kind: 'busy', title: 'Fill empty slots', prompt: 'Fill the empty appointments in my diary this week.' },
    { kind: 'story', title: 'Meet the team', prompt: 'Introduce our therapists and what each one does best.' },
  ],
  home_living: [
    { kind: 'new', title: 'New range', prompt: 'Launch our new range and show it styled in real homes.' },
    { kind: 'season', title: 'Christmas gift guide', prompt: 'Plan a Christmas gift guide from what we sell.' },
    { kind: 'offer', title: 'End-of-year sale', prompt: 'Clear last season’s stock with an end-of-year sale.' },
    { kind: 'story', title: 'How it’s made', prompt: 'Show how our pieces are made and who makes them.' },
  ],
  events_party: [
    { kind: 'new', title: 'New package', prompt: 'Promote our new party package to local families.' },
    { kind: 'season', title: 'Christmas parties', prompt: 'Book more Christmas and end-of-year work parties.' },
    { kind: 'busy', title: 'Wedding season', prompt: 'Get in front of couples planning next year’s weddings.' },
    { kind: 'story', title: 'Our last event', prompt: 'Share highlights from our last event to win the next booking.' },
  ],
  health_fitness: [
    { kind: 'new', title: 'New class', prompt: 'Launch a new class and fill it from the first week.' },
    { kind: 'season', title: 'New year, fresh start', prompt: 'Plan a New Year campaign for people starting fresh in January.' },
    { kind: 'offer', title: 'Christmas gift', prompt: 'Sell memberships and class passes as Christmas gifts.' },
    { kind: 'story', title: 'Meet the coaches', prompt: 'Introduce our coaches and what a first class is like.' },
  ],
  fashion_accessories: [
    { kind: 'new', title: 'New arrivals', prompt: 'Show off this week’s new arrivals.' },
    { kind: 'season', title: 'Christmas gift guide', prompt: 'Plan a Christmas gift guide with something for every budget.' },
    { kind: 'offer', title: 'Boxing Day sale', prompt: 'Get people ready for our Boxing Day sale.' },
    { kind: 'story', title: 'Ways to wear it', prompt: 'Show different ways to wear one of our pieces.' },
  ],
  electronics_gadgets: [
    { kind: 'new', title: 'New arrival', prompt: 'A new gadget just landed. Plan a short launch that shows what it does.' },
    { kind: 'season', title: 'Christmas gift guide', prompt: 'Plan a Christmas gift guide from our gadgets, with something for every budget.' },
    { kind: 'offer', title: 'Boxing Day sale', prompt: 'Get people ready for our Boxing Day sale on accessories.' },
    { kind: 'story', title: 'Problem solved', prompt: 'Show everyday problems our gadgets fix, one a day.' },
  ],
  other: [
    { kind: 'new', title: 'Something new', prompt: 'We have something new to sell. Plan a week of posts to launch it.' },
    { kind: 'season', title: 'Christmas', prompt: 'Plan a Christmas campaign for our customers.' },
    { kind: 'offer', title: 'Special offer', prompt: 'Promote a special offer to bring in new customers.' },
    { kind: 'story', title: 'Our story', prompt: 'Tell people who we are and why we started.' },
  ],
}

export function campaignIdeas(category: Category): CampaignIdea[] {
  return CAMPAIGN_IDEAS[category] ?? CAMPAIGN_IDEAS.other
}

// Campaigns can't be planned yet: what the assistant says to any message, so the screen
// never pretends. It says what the finished screen will do.
export const PREVIEW_REPLY =
  'This is a preview of Campaigns, so I can’t plan this one yet. When it’s ready, I’ll ask you ' +
  'a question or two (the dates, where you post, any offer), then draft the whole campaign: ' +
  'the posts, their pictures and reels, and when each one goes out. You’ll check all of it ' +
  'before anything is posted.'
