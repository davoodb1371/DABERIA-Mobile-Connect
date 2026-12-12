# DABERIA Connect — Android companion

**GitHub repository:** [davoodb1371/DABERIA-Mobile-Connect](https://github.com/davoodb1371/DABERIA-Mobile-Connect)  
**Application name:** DABERIA Connect  
**Android application ID:** `com.daberia.connect`

A secure Android companion for an existing DABERIA Enterprise Central server. It validates the configured HTTPS server before connecting, supports the organization's public root CA installation flow, spreadsheet uploads, and authenticated downloads through Android WebView.

> This is a mobile client for an existing DABERIA Central installation. It does not replace the Windows server, host the SQLite database on the phone, or provide offline operation.

## Repository contents

- `app/` — Java Android application and unit tests.
- `docs/FREE_BUILD_FA.md` — free local Android build route and Appcircle Starter alternative.
- `docs/` — Persian technical audit, Bazaar release checklist, privacy-policy draft, and repository notes.
- `README_FA.md` — Persian project guide.

## Build configuration

- Android Gradle Plugin: 8.10.1
- Gradle: 8.11.1 (CI)
- Compile SDK / Target SDK: Android 16, API 36
- Minimum SDK: API 26 (Android 8.0)
- Java: 17

A successful CI run is expected to upload a `DABERIA-Connect-debug-apk` artifact. The debug APK is for internal testing only; it is not a signed production release for Cafe Bazaar.

## Security model

The app accepts HTTPS only and disables cleartext traffic. Android system and user-installed CA certificates are trusted to support the per-installation Caddy root CA used by the enterprise server. The app displays the selected CA's SHA-256 fingerprint and requires the user to verify it with company IT before installation. TLS errors are rejected, and WebView navigation is restricted to the configured HTTPS origin. No signing key, CA private key, credentials, or API tokens belong in this repository.

## Company prerequisites

1. DABERIA Central must be installed and running on the organization's Windows server.
2. The Android device must be on the company LAN/Wi-Fi or an approved private network with access to the server.
3. The user needs the server HTTPS address and the public `root.crt` from company IT.
4. The Windows server remains responsible for authentication, business logic, and SQLite data.

## Status

The Android source and documentation are committed to this private repository. GitHub-hosted Actions was removed after GitHub reported that payment/spending controls were preventing runner startup; no cloud build or APK artifact was produced. Use the accompanying free Windows local-build package or the free Appcircle Starter option described in `docs/FREE_BUILD_FA.md`. A real-device QA pass, signed release build, publisher details, public privacy-policy URL, and Cafe Bazaar review are still required before store submission.

See `README_FA.md`, `docs/BAZAAR_RELEASE_FA.md`, and `docs/PRIVACY_POLICY_FA.md` before preparing a public release.
