-- Apply after 004. Existing file rows and object keys are preserved.
ALTER TABLE public.fileport_files DROP CONSTRAINT IF EXISTS fileport_files_bytes_check;
ALTER TABLE public.fileport_files ADD CONSTRAINT fileport_files_bytes_check CHECK (bytes BETWEEN 0 AND 536870912);
ALTER TABLE public.fileport_files ADD COLUMN IF NOT EXISTS media_metadata jsonb;
CREATE TABLE IF NOT EXISTS public.fileport_uploads (
 id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES public.fileport_workspaces(id),
 storage_provider text NOT NULL CHECK(storage_provider IN ('neon','r2')),
 storage_key text NOT NULL UNIQUE, upload_id text NOT NULL,
 display_name text NOT NULL, mime_type text NOT NULL, bytes bigint NOT NULL CHECK(bytes BETWEEN 26214401 AND 536870912),
 media_metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
 parts jsonb NOT NULL DEFAULT '[]'::jsonb CHECK(jsonb_typeof(parts)='array'),
 state text NOT NULL DEFAULT 'open' CHECK(state IN ('open','busy','finishing')),
 created_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON public.fileport_uploads FROM PUBLIC;
