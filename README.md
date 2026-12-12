# DABERIA Connect — Android companion

**Repository:** [davoodb1371/DABERIA-Mobile-Connect](https://github.com/davoodb1371/DABERIA-Mobile-Connect)  
**Visibility:** Public  
**Application:** DABERIA Connect  
**Android application ID:** `com.daberia.connect`  
**Suggested tagline:** DABERIA — the maintenance team's mobile companion

A secure Android companion for an existing DABERIA Enterprise Central server. It validates the configured HTTPS server before connecting, supports the organization's public root CA installation flow, spreadsheet uploads, and authenticated downloads through Android WebView.

> This is a mobile client for an existing DABERIA Central installation. It does not replace the Windows server, host the SQLite database on the phone, or provide offline operation.

## Current build status

<badge color="success">Build passed</badge>

The latest verified GitHub Actions run is [Android CI #22](https://github.com/davoodb1371/DABERIA-Mobile-Connect/actions/runs/48931916505) on 12 December 2026.

- Unit tests passed.
- Android Lint completed successfully.
- Debug APK assembly passed.
- The APK artifact was uploaded as `DABERIA-Connect-debug-apk`.
- The Lint report contains two remaining security-design warnings described below.
- The APK is a Debug build for internal testing, not a production-signed Cafe Bazaar release.
- Real-device QA and connection testing against a company's live DABERIA Central server remain outstanding.

## Repository contents

- `app/` — Java Android application and unit tests.
- `.github/workflows/android-ci.yml` — Android CI on pushes to `main`, pull requests to `main`, and manual dispatch.
- `docs/PROJECT_AUDIT_FA.md` — audit of the supplied Windows enterprise ZIP.
- `docs/BAZAAR_RELEASE_FA.md` — Cafe Bazaar release checklist.
- `docs/PRIVACY_POLICY_FA.md` — privacy-policy draft; publisher contact details and public hosting must be completed.
- `docs/FREE_BUILD_FA.md` — free public-runner and local build instructions.
- `README_FA.md` — Persian project guide.

## Build configuration

- Android Gradle Plugin: 8.10.1
- Gradle: 8.11.1
- Compile SDK / Target SDK: Android 16, API 36
- Minimum SDK: API 26 (Android 8.0)
- Java: 17
- Application version: 1.0.0 (versionCode 1)

Standard GitHub-hosted `ubuntu-latest` runners are used. GitHub documents standard hosted runners as free for public repositories: [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage).

## Security model and remaining warnings

The app accepts HTTPS only and disables cleartext traffic. WebView file access and content access are disabled, mixed content is blocked, third-party cookies are disabled, multiple windows are disabled, and navigation is restricted to the configured HTTPS origin. TLS errors are rejected.

Two Lint warnings remain intentionally visible:

1. **JavaScript in WebView:** required for the existing DABERIA web interface. It is limited to the configured HTTPS server origin; external HTTPS links are opened outside the app.
2. **User-installed CA certificates:** the Windows Central deployment uses a per-installation Caddy root CA. Android must trust the company's public root certificate. The app validates the selected certificate and displays its SHA-256 fingerprint so company IT can verify it before installation. Android's `src="user"` trust anchor also trusts other user-installed CAs; this is a documented trade-off, not certificate pinning.

Never place a CA private key, APK signing key, passwords, API tokens, or real company data in this repository.

## Company prerequisites

1. DABERIA Central must be installed and running on the organization's Windows server.
2. The Android device must be on the company LAN/Wi-Fi or an approved private network with access to the server.
3. The user needs the HTTPS server address and the public `root.crt` from company IT.
4. The Windows server remains responsible for authentication, business logic, and SQLite data.

## Before Cafe Bazaar publication

The current APK is only for internal testing. Before a public store release, complete real-device QA, test authentication and all workflows against a live company server, review the two security warnings and CA trust model, complete and publicly host the privacy policy, provide publisher support details and screenshots, and create a production Release signed with a durable owner-controlled keystore. Keep that keystore and its passwords out of GitHub. Verify the current required package format and submission fields in the publisher panel at the time of submission.

See `README_FA.md`, `docs/BAZAAR_RELEASE_FA.md`, and `docs/PRIVACY_POLICY_FA.md` before preparing a public release.
