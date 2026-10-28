"""Insights: how a business's posts and accounts are performing on each platform (FIGG-25).

- zernio_analytics: reads the numbers from Zernio (GET only).
- performance: turns one post's numbers into what we can honestly show.
- summary: one card per platform, where a failing platform never hides the others; inside
  it, per-post numbers for posts made through FIGGO, made elsewhere, and all.
- snapshot: what is saved on each fetch (the finished card and its fetch time), and what
  the dashboard shows when a fetch fails.
- schema: the dashboard's answer format, what the screens receive.

Three rules run through all of it, from the ticket:
- Unknown is never shown as zero.
- Every number says where it came from and when it was last updated.
- One business only ever sees its own accounts' numbers.
"""
