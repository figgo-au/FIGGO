-- 006_connection_safety.sql: safer Instagram linking (prototype milestone M3, 24 Nov 2026).
--
-- Additive only: two empty columns and an index. Nothing existing changes, and the code
-- already deployed (which never reads these) keeps working.
--
-- connect_token_hash: FIGGO's own one-time check on the return from Instagram. When linking
--   starts, the server makes a random token, puts it in the address Zernio sends the browser
--   back to, and keeps only its SHA-256 here. The return is accepted only with the right
--   token, once, and within 30 minutes (connect_started_at), so a copied, replayed or forged
--   return address changes nothing.
-- The unique index: one Instagram account (Zernio's account id) can be linked to one FIGGO
--   business at a time. A second business trying to link it is refused by the database
--   itself, even if two tries race.

ALTER TABLE figgo.channel_connections
    ADD COLUMN connect_token_hash  text,
    ADD COLUMN connect_started_at  timestamptz;

CREATE UNIQUE INDEX channel_connections_one_business_per_account
    ON figgo.channel_connections (platform, zernio_account_id)
    WHERE status = 'connected' AND zernio_account_id IS NOT NULL;
