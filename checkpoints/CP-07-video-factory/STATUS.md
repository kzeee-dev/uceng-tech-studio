# CP-07 — Video Factory

## Scope
Implement a first renderable FFmpeg workflow from one local video asset to an MP4 export.

## Delivered
- Safe FFmpeg command construction using subprocess argument arrays (no shell interpolation).
- 9:16 output at 1080x1920 for Shorts/Reels.
- 16:9 output at 1920x1080 for YouTube.
- Optional source audio mapping or replacement with a generated Voice Studio MP3; H.264 video and AAC audio output.
- Background render job API with queued/processing/completed/failed status.
- Rendered output registered in the Local Media Library and downloadable through its media endpoint.
- Frontend Video Factory screen with source selection, ratio selection, job status, and output link.
- Clear 503 response if FFmpeg is not installed.

## Safety and limitations
- Only video assets already present in the local Media Library are accepted.
- This first version renders one source clip; it does not yet provide multi-clip editing, transitions, overlays, subtitles, TTS, or a timeline.
- FFmpeg availability on the target Android/Termux environment has not yet been verified.
- CI uses a mocked FFmpeg process for deterministic tests; it does not prove codec availability on the user's device.
- Rendering can consume significant CPU, storage, and time. Keep sufficient free storage.

## Verification
**PASS — CI VERIFIED**
- Backend tests cover safe FFmpeg argument construction, job creation, completed output registration, missing FFmpeg, and non-video rejection.
- Frontend production build passed in GitHub Actions run 47855446911.
- Backend and frontend passed in GitHub Actions runs 47855438751 and 47855446911.
- Final CP-07 implementation and checkpoint commits are present on main.
- Device-level FFmpeg execution remains pending; CI uses a mocked FFmpeg process.
- Voice Studio MP3 can be selected as the replacement audio track for render jobs; integrated tests passed in run 47857326602.

## Recovery
- Revert the CP-07 feature commits in reverse order if required.
- Existing CP-01 through CP-06 features and database tables are retained.
