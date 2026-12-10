# CP-24 — End-to-End Integration & Device Readiness

**Project:** UCENG TECH STUDIO  
**Application version:** 0.5.0  
**Checkpoint status:** IMPLEMENTED — automated integration validation pending CI; on-device validation pending user execution  
**Branch:** `feature/intelligent-content-style-engine`  
**PR:** #3 (draft, open, unmerged)

## Scope

Close the gap between isolated CP-16–23 tests by exercising the production flow through the mounted FastAPI application and by providing a safe local readiness diagnostic.

## Delivered

- Added `backend/tests/test_cp24_pipeline_integration.py`.
- Added an API-level end-to-end test covering health/database initialization, script persistence, storyboard generation and retrieval, channel identity retrieval, Muse production-pack generation, asset-plan persistence, asset verification through PATCH, QA creation, and reopening saved plans/reviews.
- Added a CORS preflight regression test for the visual asset tracker's PATCH endpoint.
- Updated CORS allowed methods to include PATCH. The local Vite preview proxies `/api` to the backend; this change also makes direct browser-origin API use consistent with the tracker contract.
- Added `scripts/doctor.sh`, a non-destructive local readiness check. It checks required directories/dependencies, production frontend build, FFmpeg, local data-directory writability, and the presence of Whisper path settings. It never prints environment-file values or API keys.

## Validation plan

CI validation is being run against `main` as the comparison base so this stacked feature is checked against the complete current application baseline.

### Automated CI
- Backend: full pytest suite, including the new CP-24 API integration test.
- Frontend: TypeScript project build and Vite production build.
- Package: clean source package assembly and artifact upload.
- Record exact workflow run, test count, artifact size, and SHA-256 after successful CI.

### Local Android / PRoot smoke test — pending user execution

Run from Termux:

```bash
proot-distro login ubuntu --shared-tmp -- bash -lc 'cd /root/uceng-tech-studio && bash scripts/doctor.sh'
```

Then start the app:

```bash
proot-distro login ubuntu --shared-tmp -- bash -lc 'cd /root/uceng-tech-studio && bash scripts/start-local.sh'
```

Open `http://127.0.0.1:5173` and verify:

1. Overview and Settings load; backend and database report online.
2. Save a script, reload Draft Library, and confirm it remains present.
3. Generate storyboard and confirm scene order and content.
4. Generate a Muse production pack; copy the narration and production prompt for the manual Muse handoff. Do not treat this as an automated Muse integration.
5. Save an asset plan; update source, license, verification notes; mark an asset verified; reload the plan and confirm persistence.
6. Create a QA review; confirm missing asset evidence blocks readiness and a complete human-attested checklist yields READY.
7. Confirm QA history remains after page reload/server restart.
8. If FFmpeg is installed, test a small local render and inspect the output manually.
9. In Voice Studio, confirm Whisper status and CPU transcription on a short sample. Do not install CUDA, cuDNN, or NVIDIA packages; this device uses CPU Whisper.
10. Stop the server with Ctrl+C and confirm no unexpected process or data cleanup occurred.

## Boundaries

- CI/API tests are not a substitute for testing on the Samsung device.
- This checkpoint does not claim the local phone runtime, browser UI, real FFmpeg render, or Whisper model execution was tested in this environment.
- Muse remains a manual external handoff. UCENG does not submit Muse jobs or verify Muse's rendered output.
- QA READY is a human attestation, not automatic inspection or legal/factual certification of the video.
- No API key or secret value is logged by the diagnostic script.

## Recovery

- Revert commit(s) for CP-24 to remove only the integration test, CORS method addition, diagnostic script, and checkpoint documentation.
- Existing CP-16–23 features and data schema remain unchanged.
- No merge to `main` is performed by this checkpoint.
