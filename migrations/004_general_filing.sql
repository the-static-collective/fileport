-- Run on the Fileport metadata database before deploying general filing.
-- Existing files stay in Unfiled; object keys and invitations are untouched.
ALTER TABLE public.fileport_files
  ADD COLUMN IF NOT EXISTS collection text NOT NULL DEFAULT ''
    CHECK (char_length(collection) <= 80),
  ADD COLUMN IF NOT EXISTS tags text[] NOT NULL DEFAULT '{}'::text[]
    CHECK (cardinality(tags) <= 12),
  ADD COLUMN IF NOT EXISTS note text NOT NULL DEFAULT ''
    CHECK (char_length(note) <= 500);

CREATE INDEX IF NOT EXISTS fileport_files_collection
  ON public.fileport_files(workspace_id, collection, created_at DESC);
