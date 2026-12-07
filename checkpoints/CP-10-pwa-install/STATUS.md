# CP-10 — Installable PWA Shell

## Delivered
- Web app manifest with UCENG TECH STUDIO name, theme colors, standalone display mode, and app icon.
- HTML metadata links the manifest, icon, and description.
- Vite serves the manifest and icon from the public directory.

## Verification
**PASS — CI VERIFIED**
- PWA manifest, icon, and HTML references passed frontend production build in GitHub Actions run 47856399700.
- Android installation itself remains pending on the target phone.

## Install
With the local app running, open http://127.0.0.1:5173 in Android Chrome and choose Install app / Add to Home screen when offered.

## Limitations
- This is an installable web app shortcut, not a native APK.
- The FastAPI backend and Vite server must remain running on the device.
- No offline cache or background sync is claimed.
- Actual installation behavior must be verified on the user's Android browser.
