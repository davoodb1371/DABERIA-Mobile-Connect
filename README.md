# DABERIA Android — Standalone Offline Edition

DABERIA 1.2.0 is a native Android application for essential maintenance-management workflows. It runs without a remote server or an Internet connection and stores records in an app-private SQLite database. The application does not request the Android INTERNET permission.

## Current features

- Create, search, edit, and delete maintenance requests.
- Link requests to equipment and set priority and workflow status.
- Create, edit, and delete equipment records (code, name, location, criticality).
- Dashboard counts and recent requests.
- Basic operational reporting by request status and priority, plus average time to close completed requests.
- Export requests as CSV.
- Export and restore a complete JSON backup of equipment and maintenance records.

## First use

Install and open the app, add equipment from the Equipment tab, then create requests from Requests. Tap a request or equipment row to edit it; long-press a row to delete it. Use More to export a JSON backup regularly and keep a copy outside the phone.

## Privacy and storage

All records remain in the application's private SQLite database. The application does not send records to a server or cloud service. The database is not encrypted at the SQLite-file level; Android's app sandbox is the baseline protection. Deleting the app or clearing its storage removes local records. The JSON restore operation replaces current app data, so export a backup first.

## Scope and limitations

This is an initial standalone Android edition for core equipment and maintenance-request workflows, not a feature-complete port of the desktop DABERIA system. Advanced reliability analysis (Weibull, Pareto, repeat-failure analysis, ABC, SLA and compliance), multi-level approvals, user/role administration, advanced monthly reporting, and direct Excel import are not yet implemented. The current app supports CSV request export and JSON backup/restore. There is no multi-device sync or cloud service.

## Verification

GitHub Actions builds Debug and Release, runs Android Lint, and executes SQLite integration tests on an Android emulator. The integration test covers CRUD, duplicate equipment codes, close timestamps, foreign-key cleanup, backup validation/restore, and persistence after reopening the database.

## Build

- Android Gradle Plugin 8.10.1
- Gradle 8.11.1
- Java 17
- Compile SDK 36, Target SDK 35, Minimum SDK 26

The release APK must be signed with the owner's private signing key. Never commit the keystore or its password. The application ID remains `com.daberia.connect` for update compatibility.
