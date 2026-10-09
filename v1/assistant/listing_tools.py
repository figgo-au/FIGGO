"""Real-estate tools for the front desk: searching and describing the agency's listings.

Filled in with the listings table (migration 014). Until a business has listings, the
assistant simply has no listing tools and answers from its knowledge base.
"""

from __future__ import annotations

TOOLS: list[dict] = []
HANDLERS: dict = {}
