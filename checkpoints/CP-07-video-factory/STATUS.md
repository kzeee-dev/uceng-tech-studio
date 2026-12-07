# CP-07 — Video Factory

## Scope
Implement a first renderable FFmpeg workflow from one local video asset to an MP4 export.

## Delivered
- Safe FFmpeg command construction using subprocess argument arrays (no shell interpolation).
- 9:16 output at 1080x1920 for Shorts/Reels.
- 16:9 output at 1920x1080 for YouTube.
- Optional source audio mapping; H.264 video and AAC audio output.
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
- Backend tests cover job creation, completed output registration, missing FFmpeg, and non-video rejection.
- Frontend production build is covered by GitHub Actions.
- Mark PASS only after the workflow run for the final checkpoint commit has both backend and frontend jobs successful.

## Recovery
- Revert the CP-07 feature commits in reverse order if required.
- Existing CP-01 through CP-06 features and database tables are retained.
