# -*- coding: utf-8 -*-
"""Android launcher for the original DABERIA Personal backend."""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer

_server = None
_server_lock = threading.Lock()
_server_thread = None


def start_server(site_dir: str, data_dir: str, port: int = 8765) -> dict:
    """Start the original DABERIA HTTP/SQLite engine on loopback only."""
    global _server, _server_thread
    site = Path(site_dir).resolve()
    data = Path(data_dir).resolve()
    site.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)

    os.environ["DABERIA_ANDROID"] = "1"
    os.environ["DABERIA_ANDROID_DATA_DIR"] = str(data)
    os.environ["ASTERIA_DATA_DIR"] = str(data)
    os.environ["ASTERIA_PORT"] = str(int(port))

    with _server_lock:
        if _server is not None:
            return {"ok": True, "url": f"http://127.0.0.1:{port}/dashboard", "records": _server.record_count()}

        import asteria_server as app
        app.BASE_DIR = site
        app.DATA_DIR = data
        app.DB_PATH = data / "asteria.sqlite3"
        app.ACCESS_PATH = data / "access_control.json"
        app.BACKUP_DIR = data / "backups"
        app.UPLOAD_BACKUP_DIR = data / "excel_originals"
        app.PORT = int(port)
        app.APP_SUPPORT_DIR = data / "support"
        app.APP_SUPPORT_DIR.mkdir(parents=True, exist_ok=True)
        app.LOG_DIR = app.APP_SUPPORT_DIR / "logs"
        app.LOG_DIR.mkdir(parents=True, exist_ok=True)
        app.EXPORT_TARGET_CONFIG = app.APP_SUPPORT_DIR / "excel_export_target.json"
        app.EXPORT_BACKUP_DIR = app.APP_SUPPORT_DIR / "excel_export_backups"

        app.ensure_dirs()
        app.init_db()
        app.cleanup_interrupted_backup_temps()
        _migrate_previous_native_records(app, data)
        app.schedule_backup("android_startup")

        # Never bind 0.0.0.0: the original backend is only reachable inside this app.
        _server = ThreadingHTTPServer(("127.0.0.1", int(port)), app.Handler)
        _server.daemon_threads = True
        _server_thread = threading.Thread(
            target=_server.serve_forever,
            kwargs={"poll_interval": 0.5},
            name="DABERIA-Android-Local-Engine",
            daemon=True,
        )
        _server_thread.start()
        logging.info("DABERIA Android local engine started on loopback port %s", port)
        return {
            "ok": True,
            "url": f"http://127.0.0.1:{port}/dashboard",
            "records": app.record_count(),
            "database": str(app.DB_PATH),
        }


def _migrate_previous_native_records(app, data_dir: Path) -> None:
    """Import the simple v1.2 native requests once, keeping a copy of the migration file."""
    migration_file = data_dir / "legacy_migration.json"
    if not migration_file.is_file() or app.record_count() > 0:
        return
    try:
        payload = json.loads(migration_file.read_text(encoding="utf-8"))
        rows = payload.get("rows") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or not rows:
            migration_file.replace(data_dir / "legacy_migration.empty.json")
            return
        result = app.import_matrix(app.get_headers(), rows, source="android_v1_2_migration", backup=False, mode="merge")
        if result.get("ok"):
            migration_file.replace(data_dir / "legacy_migration.imported.json")
            logging.info("Migrated %s records from the earlier Android edition", len(rows))
    except Exception:
        logging.exception("Legacy Android data migration did not complete; source file was retained")


def stop_server() -> None:
    """Best-effort local shutdown hook for future lifecycle integration."""
    global _server
    with _server_lock:
        current = _server
        _server = None
    if current is not None:
        try:
            current.shutdown()
            current.server_close()
        except Exception:
            logging.exception("Could not stop DABERIA Android local engine")
