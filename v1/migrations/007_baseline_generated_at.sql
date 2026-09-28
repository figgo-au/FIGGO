-- 007_baseline_generated_at.sql -- has this business's first-two-weeks auto-generation
-- already run? Checked before starting, set once the campaign is actually saved -- not
-- before, so a failed attempt (the agent asks a question instead of saving, say) leaves
-- the door open to retry rather than permanently refusing.

ALTER TABLE businesses ADD COLUMN IF NOT EXISTS baseline_generated_at timestamptz;
