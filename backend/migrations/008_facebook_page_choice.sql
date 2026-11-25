-- 008_facebook_page_choice.sql: FIGGO's own "which Facebook Page?" screen (25 Nov 2026).
--
-- Additive only: one empty column and a rule about it. Nothing existing changes, and code
-- already deployed (which never reads this column) keeps working.
--
-- (008: the generation engine's migrations, prototype plan M5, start at 009. Numbers have
-- no gaps, so every database applies them in the same order: tests/test_migrations.py.)
--
-- page_choice: while the customer chooses their Page, what Zernio gave us for it after the
--   Facebook sign-in: {"temp_token", "user_profile", "connect_token"}. The temporary token
--   is a Facebook permission, so it lives only here, never in the browser, and only while
--   the link is pending: the server clears it the moment a Page is chosen or the link ends,
--   and the CHECK below makes the database refuse to keep it any longer than that.

ALTER TABLE figgo.channel_connections
    ADD COLUMN page_choice jsonb,
    ADD CONSTRAINT channel_connections_page_choice_only_while_pending
        CHECK (page_choice IS NULL OR status = 'pending');
