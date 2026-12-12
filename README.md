# DABERIA — Android edition

**Repository:** [davoodb1371/DABERIA-Mobile-Connect](https://github.com/davoodb1371/DABERIA-Mobile-Connect)  
**Visibility:** Public  
**Application:** DABERIA  
**Android application ID:** `com.daberia.connect`  
**Product:** Maintenance management and equipment reliability analysis

DABERIA is a maintenance management and equipment reliability analysis system. Its core modules include maintenance request tracking, equipment records, corrective actions, and analytical dashboards for reliability, Weibull, Pareto, repeat failures, ABC, SLA, compliance, equipment analysis, goals, monthly reporting, and shift handover. This repository contains its Android companion client. The server address can point to a personal computer, private/VPS host, cloud deployment, or organization server. The app validates the DABERIA health endpoint before opening the workspace and supports a public root CA installation flow, spreadsheet uploads, and authenticated downloads through Android WebView.

> Android scope: the mobile app connects to a compatible DABERIA backend hosted on a PC, private/cloud server, or organization infrastructure; it does **not** make the Android phone a server. The DABERIA backend and database must still run on a separate host. Phone-hosted backend, local database lifecycle, and background server service are not included in this build.

## Current build status

<badge color="success">Build passed</badge>

The latest verified build is tracked in the repository's [GitHub Actions](https://github.com/davoodb1371/DABERIA-Mobile-Connect/actions) workflow.

- Unit tests passed.
- Android Lint completed successfully.
- Debug APK assembly passed.
- The APK artifact was uploaded as `DABERIA-Connect-debug-apk`.
- The Lint report contains two remaining security-design warnings described below.
- The APK is a Debug build for internal testing, not a production-signed Cafe Bazaar release.
- Real-device QA and connection testing against personal, cloud, and organization DABERIA-compatible servers remain outstanding.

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
- Application version: 1.1.1 (versionCode 3)

Standard GitHub-hosted `ubuntu-latest` runners are used. GitHub documents standard hosted runners as free for public repositories: [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage).

## Security model and remaining warnings

The app accepts HTTPS only and disables cleartext traffic. WebView file access and content access are disabled, mixed content is blocked, third-party cookies are disabled, multiple windows are disabled, and navigation is restricted to the configured HTTPS origin. TLS errors are rejected.

Two Lint warnings remain intentionally visible:

1. **JavaScript in WebView:** required for the existing DABERIA web interface. It is limited to the configured HTTPS server origin; external HTTPS links are opened outside the app.
2. **User-installed CA certificates:** the Windows Central deployment uses a per-installation Caddy root CA. Android must trust the company's public root certificate. The app validates the selected certificate and displays its SHA-256 fingerprint so company IT can verify it before installation. Android's `src="user"` trust anchor also trusts other user-installed CAs; this is a documented trade-off, not certificate pinning.

Never place a CA private key, APK signing key, passwords, API tokens, or real company data in this repository.

## Supported server locations and limits

The connection screen accepts an HTTPS origin for a DABERIA-compatible service, whether it is hosted on a personal computer, a private/cloud host, or an organization's server. The host must be running, reachable from the phone, and serve the DABERIA web workspace at `/`. Its `GET /healthz` endpoint must return HTTP 200 JSON with `ok: true` and `service: "daberia"`; the optional `mode` field is no longer restricted to `central`.

The app still does not start or install the backend. In particular, `localhost` on Android points to the phone itself, and this build does not provide a local server there. To use a PC as the host, install and run the DABERIA backend on that PC, enable HTTPS, and connect the phone to a network/VPN that can reach it. Do not expose the database port or use direct public port forwarding as a shortcut. For an organization server, follow that server owner's approved network and certificate instructions.

## Before Cafe Bazaar publication

The current APK is only for internal testing. Before a public store release, complete real-device QA, test authentication and all workflows against a live company server, review the two security warnings and CA trust model, complete and publicly host the privacy policy, provide publisher support details and screenshots, and create a production Release signed with a durable owner-controlled keystore. Keep that keystore and its passwords out of GitHub. Verify the current required package format and submission fields in the publisher panel at the time of submission.

See `README_FA.md`, `docs/BAZAAR_RELEASE_FA.md`, and `docs/PRIVACY_POLICY_FA.md` before preparing a public release.
