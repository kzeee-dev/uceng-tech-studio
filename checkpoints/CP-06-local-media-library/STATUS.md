# CP-06 — Local Media Library

Status: IMPLEMENTED — CI VERIFICATION PENDING
Version: 0.8.0
Base: CP-05 Storyboard (CI verified)

## Scope
- Upload common image, video, and audio formats up to 100 MB per file.
- Reject unsupported extensions and empty/oversized files.
- Store uploads under backend/data/media with generated UUID filenames; original names are metadata only.
- SQLite metadata includes original name, stored name, media category, MIME type, size, and timestamp.
- API lists assets and serves file previews/downloads.
- Responsive frontend supports upload, image/video/audio preview, and library listing.

## Verification
- Automated tests cover successful upload/list/download and unsupported extension rejection.
- GitHub Actions verification pending.
- No FFmpeg editing/render pipeline is claimed in this checkpoint.

## Recovery
- CP-05 Storyboard verified base: commit b93bbf29010c8f9173efa15af646a7349ceee88d.
