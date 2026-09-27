-- 003_usage_ledger.sql -- per-business daily spend, and a guard against two agent turns
-- running for the same business at once (a held-down button, or two open tabs).
--
-- One row per business, not one row per day: `day` is compared and reset in place on
-- each check (see usage_guard.py), so nothing has to run a scheduled job to roll it over,
-- and it's correct even after the app sits idle for a week.
--
-- in_flight_since is set when a turn starts and cleared when it ends; usage_guard.py
-- treats a value older than config.USAGE_STALE_S as abandoned, so a crashed worker can
-- never wedge a business shut permanently.

CREATE TABLE IF NOT EXISTS usage_ledger (
    business_id      text        PRIMARY KEY REFERENCES businesses(id) ON DELETE CASCADE,
    day              date        NOT NULL DEFAULT CURRENT_DATE,
    cost_usd_today   numeric     NOT NULL DEFAULT 0,
    requests_today   integer     NOT NULL DEFAULT 0,
    in_flight_since  timestamptz
);
