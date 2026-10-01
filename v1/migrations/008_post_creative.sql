-- 008_post_creative.sql -- each post's creative spec, and where its picture came from.
--
-- One jsonb document rather than a column per field, because it is read and written as a
-- unit by media/autogen.py and its shape will keep growing with the creative system
-- (campaigns/creative.py documents it): the family, micro label, key points and machine-
-- facing image prompt the agent wrote; the layout, picture source and disclosure labels the
-- policy chose; and the provenance record -- model, prompt, QA verdict, source asset --
-- that the playbook asks to be kept for every generated or edited image. NULL for posts
-- saved before this shipped; code infers a safe spec for those (creative.legacy_creative).

ALTER TABLE posts ADD COLUMN IF NOT EXISTS creative jsonb;
