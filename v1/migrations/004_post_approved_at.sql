-- 004_post_approved_at.sql -- when a post was approved, not just when it's due.
--
-- scheduled_at is the intended posting time; nothing recorded the approval moment itself,
-- so "median time from generated to approved" had no data to compute from. NULL for every
-- post approved before this shipped -- the metric has no history for those, not a guess.

ALTER TABLE posts ADD COLUMN IF NOT EXISTS approved_at timestamptz;
