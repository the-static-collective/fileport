-- Additive only. Existing packages retain null metadata and alphabetical file order.
ALTER TABLE public.fileport_shares
 ADD COLUMN IF NOT EXISTS playlist jsonb
 CHECK (playlist IS NULL OR jsonb_typeof(playlist) = 'object');
