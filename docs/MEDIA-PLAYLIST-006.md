# FILEPORT 006 — One good link, a whole playlist

Candidate extending main c826d90975a6dd418140f9ff3a64d067897ca7f5. No production deployment or database migration performed by author.

## Owner path
Drop multiple files (sequential uploads; 512 MiB each; above 25 MiB uses 8 MiB multipart requests). Approve the files intended for sharing. Select media in playback order, adjust with Move up/down, review automatically extracted MP3 title, artist and album (editable), and optionally select one included approved image as a cover override. Create the usual private invitation with an expiry. No duplicate uploads needed to make another playlist from existing files. A package can include ordinary files alongside media; all remain downloadable. Maximum 30 files per invitation, including cover and documents.

## Recipient path
Open the exact existing invitation URL. A playable package opens with a single audio/video queue, embedded MP3 artwork or explicit package cover and track data, native seek/volume controls and previous/next. No account, autoplay on arrival or unrelated page. Subsequent tracks advance on completion; final track stops. Unsupported codecs or expired/unavailable media report failure and offer download/another track. A MIME allowlist is not a guarantee that a browser decodes the file.

## Inheritance
HUMKIN/embed.js supplies the finite ordered queue and explicit first-play/end behavior. HUMKIN/fm/orchard/orchard.js supplies the title/artist/album/artwork presentation pattern. The implementations are adapted to Fileport, not remotely embedded: all byte URLs use Fileport's existing same-origin authenticated endpoint, with no added external requests or public buckets. See https://github.com/the-static-collective/HUMKIN/blob/main/embed.js and https://github.com/the-static-collective/HUMKIN/blob/main/fm/orchard/orchard.js .

## Rollout
Apply migrations/004_media_playlist.sql and migrations/005_large_media.sql in order to the dedicated Fileport Neon database BEFORE deploying this branch. The migration is additive; old packages keep their existing membership and default alphabetical order. New playlist metadata is written only for media packages. Rollback to prior code can leave the nullable column in place. No storage copy or provider change. Do not deploy a new Vercel service.

## Privacy and remaining gates
The API validates every track and cover against approved selected workspace files; recipient projection excludes disabled files. Existing token hash, expiration, revocation, range handling and membership checks remain in effect. Link forwarding and already downloaded/buffered copies cannot be revoked. As before, the share cookie is origin-wide: opening two different invitations in separate tabs can replace the active token; test and address separately before promising concurrent independent players.
MP3 ID3v2.3/v2.4 title, artist, album and JPEG/PNG APIC artwork are extracted within the first 4 MiB (cover maximum 2 MiB); unsupported flags, large or absent tags fall back to filename/manual metadata or no artwork. Recipient art is derived from approved media via bounded authorized range reads, not a public duplicate. Other containers, ID3v1/v2.2, waveform, cross-reload resumability, persistent playlist editing, permanent publication and public distribution rights are not implemented. Share only authorized content. No change to expiry or approval policy.

Run npm run check and Pages Functions bundling. Field test a real multi-file upload; a mixed MP3/MP4 playlist and cover; open a fresh unauthenticated recipient tab; seek, advance, finish and download; revoke and make a fresh byte request; ensure a disabled cover and track vanish on reopening. Check mobile and accessibility. Do not declare live readiness before testing.

## Large media transport
The original buffered endpoint stays limited to 25 MiB. Large files use sequential 8 MiB parts, private provider multipart operations, and exact size verification before a staged file row appears. Maximum 512 MiB. No bucket or file is made public; no new storage provider is required. Neon multipart and optional R2 paths require live verification with the actual account and runtime. A failed finalization retains its upload ID for review rather than deleting potentially completed data. Browser reload, lost connectivity, or a failed abort can leave orphan multipart state; no automated expiry/cleanup or cross-session resume is implemented. Do not blindly retry an uncertain completed upload. The owner must review incomplete sessions and storage charges before adding cleanup.
Test with 26 MiB, 200 MiB and 512 MiB files, seek across an 8 MiB boundary, download and compare hashes, and verify interrupted uploads do not produce shareable file rows. Test tagged and untagged MP3s, explicit cover override, malformed tags, and existing invitations. Keep the live deployment unchanged until the migration and field gates are approved.
