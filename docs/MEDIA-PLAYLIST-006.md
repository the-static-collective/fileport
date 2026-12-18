# FILEPORT 006 — One good link, a whole playlist

Candidate extending main c826d90975a6dd418140f9ff3a64d067897ca7f5. No production deployment or database migration performed by author.

## Owner path
Drop multiple files (sequential uploads; 25 MiB each). Approve the files intended for sharing. Select media in playback order, adjust with Move up/down, optionally enter title, artist and album, and select one included approved image as cover. Create the usual private invitation with an expiry. No duplicate uploads needed to make another playlist from existing files. A package can include ordinary files alongside media; all remain downloadable. Maximum 30 files per invitation, including cover and documents.

## Recipient path
Open the exact existing invitation URL. A playable package opens with a single audio/video queue, optional artwork and track data, native seek/volume controls and previous/next. No account, autoplay on arrival or unrelated page. Subsequent tracks advance on completion; final track stops. Unsupported codecs or expired/unavailable media report failure and offer download/another track. A MIME allowlist is not a guarantee that a browser decodes the file.

## Inheritance
HUMKIN/embed.js supplies the finite ordered queue and explicit first-play/end behavior. HUMKIN/fm/orchard/orchard.js supplies the title/artist/album/artwork presentation pattern. The implementations are adapted to Fileport, not remotely embedded: all byte URLs use Fileport's existing same-origin authenticated endpoint, with no added external requests or public buckets. See https://github.com/the-static-collective/HUMKIN/blob/main/embed.js and https://github.com/the-static-collective/HUMKIN/blob/main/fm/orchard/orchard.js .

## Rollout
Apply migrations/004_media_playlist.sql to the dedicated Fileport Neon database BEFORE deploying this branch. The migration is additive; old packages keep their existing membership and default alphabetical order. New playlist metadata is written only for media packages. Rollback to prior code can leave the nullable column in place. No storage copy or provider change. Do not deploy a new Vercel service.

## Privacy and remaining gates
The API validates every track and cover against approved selected workspace files; recipient projection excludes disabled files. Existing token hash, expiration, revocation, range handling and membership checks remain in effect. Link forwarding and already downloaded/buffered copies cannot be revoked. As before, the share cookie is origin-wide: opening two different invitations in separate tabs can replace the active token; test and address separately before promising concurrent independent players.
Metadata is manual with filename fallback; embedded ID3 metadata/art extraction, per-track covers, waveform, larger/resumable upload, persistent playlist editing, permanent publication and public distribution rights are not implemented. Share only authorized content. No change to expiry or approval policy.

Run npm run check and Pages Functions bundling. Field test a real multi-file upload; a mixed MP3/MP4 playlist and cover; open a fresh unauthenticated recipient tab; seek, advance, finish and download; revoke and make a fresh byte request; ensure a disabled cover and track vanish on reopening. Check mobile and accessibility. Do not declare live readiness before testing.
