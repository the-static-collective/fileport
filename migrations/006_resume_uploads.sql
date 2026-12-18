-- Apply after 005. Older unfinished uploads lack a byte manifest and cannot be resumed by this protocol.
ALTER TABLE public.fileport_uploads ADD COLUMN IF NOT EXISTS fingerprint text;
ALTER TABLE public.fileport_uploads ADD COLUMN IF NOT EXISTS part_hashes jsonb;
ALTER TABLE public.fileport_uploads ADD COLUMN IF NOT EXISTS lease_id uuid;
ALTER TABLE public.fileport_uploads ADD COLUMN IF NOT EXISTS lease_until timestamptz;
ALTER TABLE public.fileport_uploads DROP CONSTRAINT IF EXISTS fileport_uploads_state_check;
ALTER TABLE public.fileport_uploads ADD CONSTRAINT fileport_uploads_state_check CHECK(state IN ('open','busy','finishing','aborting'));
CREATE UNIQUE INDEX IF NOT EXISTS fileport_uploads_resume_identity ON public.fileport_uploads(workspace_id,fingerprint) WHERE fingerprint IS NOT NULL;
ALTER TABLE public.fileport_files ADD COLUMN IF NOT EXISTS upload_fingerprint text;
