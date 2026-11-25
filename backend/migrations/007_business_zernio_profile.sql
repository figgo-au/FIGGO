-- 007_business_zernio_profile.sql: one Zernio profile per business, shared by every platform
-- (prototype milestone M4, Facebook Page linking, 25 Nov 2026).
--
-- A business's Zernio profile is its folder at Zernio, holding all its linked accounts.
-- Until now its id was kept on the Instagram row of channel_connections. With Facebook too,
-- it belongs to the business, so both platforms use the same folder.
--
-- Additive: one new column, filled from the Instagram rows that already have a profile.
-- channel_connections.zernio_profile_id stays, and is still written, so code from before
-- this change (on a branch not yet merged, say) keeps working against the same database.

ALTER TABLE figgo.businesses ADD COLUMN zernio_profile_id text;

UPDATE figgo.businesses b
   SET zernio_profile_id = c.zernio_profile_id
  FROM figgo.channel_connections c
 WHERE c.business_id = b.id
   AND c.platform = 'instagram'
   AND c.zernio_profile_id IS NOT NULL
   AND b.zernio_profile_id IS NULL;
