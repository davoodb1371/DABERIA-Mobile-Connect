# -*- coding: utf-8 -*-
"""DABERIA Personal HTML Edition. Python standard library only; loopback-only."""
from __future__ import annotations

import argparse
try:
    import ctypes
except ImportError:  # ctypes is not required on Android.
    ctypes = None
import hashlib
import hmac
import base64
import json
import logging
import mimetypes
import os
import queue
import re
import shutil
import sqlite3
import ssl
import sys
import threading
import time
import uuid
import zipfile
from collections import defaultdict
from datetime import datetime
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = r"D:\سرور مرکزی داشبورد"
if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
    # New DABERIA settings path, with a compatibility read for the previous AVDEN build.
    DATA_LOCATION_CONFIG = Path(os.environ["LOCALAPPDATA"]) / "DABERIA" / "data_location.json"
    LEGACY_DATA_LOCATION_CONFIG = Path(os.environ["LOCALAPPDATA"]) / "AVDEN" / "avden_data_location.json"
else:
    DATA_LOCATION_CONFIG = BASE_DIR / "daberia_data_location.json"
    LEGACY_DATA_LOCATION_CONFIG = BASE_DIR / "avden_data_location.json"

def resolve_data_dir() -> Path:
    override = os.environ.get("ASTERIA_DATA_DIR")
    if override and override.strip():
        return Path(override.strip()).expanduser()
    # Prefer the current DABERIA preference; retain the previous AVDEN preference
    # so an existing personal installation keeps using its original database folder.
    for config_path in (DATA_LOCATION_CONFIG, LEGACY_DATA_LOCATION_CONFIG):
        if config_path.exists():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                configured = str(config.get("data_dir", "")).strip()
                if not configured:
                    raise ValueError("data_dir is empty")
                return Path(configured).expanduser()
            except Exception as exc:
                raise RuntimeError(
                    f"DABERIA data location settings cannot be read: {config_path}. "
                    "Do not delete or recreate the database; repair this settings file first."
                ) from exc
    return Path(DEFAULT_DATA_DIR).expanduser()

DATA_DIR = resolve_data_dir()
DB_PATH = DATA_DIR / "asteria.sqlite3"
ACCESS_PATH = DATA_DIR / "access_control.json"
BACKUP_DIR = DATA_DIR / "backups"
UPLOAD_BACKUP_DIR = DATA_DIR / "excel_originals"
PORT = int(os.environ.get("ASTERIA_PORT", "8765"))
APPSTATE_CAPS = {
    "ASTERIA_ACTIONS_V1": "editActions",
    "ASTERIA_EXPOSURE_TARGETS_V1": "editGoals",
    "ASTERIA_MANAGEMENT_GOALS_V1": "editGoals",
    "ASTERIA_MONTHLY_REPORT_TARGETS_V1": "editGoals",
}
SESSIONS: dict[str, dict] = {}
SESSIONS_LOCK = threading.Lock()
AUTH_CHALLENGES: dict[str, dict] = {}
AUTH_CHALLENGES_LOCK = threading.Lock()

# Keep runtime logs and WebView profile-related support files outside Program Files.
if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
    APP_SUPPORT_DIR = Path(os.environ["LOCALAPPDATA"]) / "DABERIA"
elif os.environ.get("DABERIA_ANDROID_DATA_DIR"):
    # The mobile build stores logs, preferences and reports in Android app-private storage.
    APP_SUPPORT_DIR = Path(os.environ["DABERIA_ANDROID_DATA_DIR"]) / "support"
else:
    APP_SUPPORT_DIR = BASE_DIR / "daberia_support"
APP_SUPPORT_DIR.mkdir(parents=True, exist_ok=True)
# A same-origin, loopback-only exit signal is consumed by the desktop-window watcher.
EXIT_REQUEST_FILE = APP_SUPPORT_DIR / "exit.request"
EXIT_SHUTDOWN_LOCK = threading.Lock()
EXIT_SHUTDOWN_REQUESTED = False
_ACTIVE_HANDLER_COUNT = 0
_ACTIVE_HANDLER_LOCK = threading.Lock()
LOG_DIR = APP_SUPPORT_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_TARGET_CONFIG = APP_SUPPORT_DIR / "excel_export_target.json"
EXPORT_BACKUP_DIR = APP_SUPPORT_DIR / "excel_export_backups"

logging.basicConfig(
    filename=str(LOG_DIR / "daberia_server.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def default_master_export_path() -> Path:
    return DATA_DIR / "DABERIA_Master.xlsx"


def load_master_export_settings() -> dict:
    default_path = default_master_export_path()
    settings = {"target_path": str(default_path), "last_export_at": None, "last_export_count": None, "last_backup_path": None}
    if EXPORT_TARGET_CONFIG.is_file():
        try:
            saved = json.loads(EXPORT_TARGET_CONFIG.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for key in settings:
                    if key in saved:
                        settings[key] = saved[key]
        except Exception:
            logging.exception("Could not read master Excel export settings")
    return settings


def validate_master_export_path(raw_path: str) -> Path:
    raw_path = str(raw_path or "").strip().strip('"')
    if not raw_path:
        raise ValueError("مسیر فایل اکسل مرجع را وارد کنید.")
    target = Path(raw_path).expanduser()
    if not target.is_absolute():
        raise ValueError("مسیر باید کامل باشد؛ مانند D:\\Reports\\DABERIA_Master.xlsx")
    if target.suffix.lower() != ".xlsx":
        raise ValueError("نام فایل باید با پسوند .xlsx تمام شود.")
    if target.exists() and not target.is_file():
        raise ValueError("مسیر انتخاب‌شده یک فایل نیست.")
    try:
        resolved = target.resolve(strict=False)
        protected = {DB_PATH.resolve(strict=False), ACCESS_PATH.resolve(strict=False)}
        if resolved in protected:
            raise ValueError("نمی‌توان فایل پایگاه داده یا دسترسی کاربران را به‌عنوان خروجی اکسل انتخاب کرد.")
    except OSError:
        pass
    if not target.parent.exists() or not target.parent.is_dir():
        raise ValueError("پوشه مقصد وجود ندارد. ابتدا پوشه را در ویندوز ایجاد کنید.")
    if not os.access(target.parent, os.W_OK):
        raise ValueError("اجازه نوشتن در پوشه مقصد وجود ندارد.")
    return target


def save_master_export_settings(target: Path, **extra) -> dict:
    settings = load_master_export_settings()
    settings["target_path"] = str(target)
    settings.update(extra)
    EXPORT_TARGET_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    temporary = EXPORT_TARGET_CONFIG.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, EXPORT_TARGET_CONFIG)
    return settings


def update_master_excel_file() -> dict:
    """Refresh one configured full-data workbook from the live database, with a local backup and atomic replacement."""
    settings = load_master_export_settings()
    target = validate_master_export_path(settings.get("target_path"))
    headers = list(get_headers())
    if not headers:
        raise RuntimeError("سرستون‌های بانک اطلاعاتی پیدا نشدند.")
    # Keep the source schema intact internally, while exposing the agreed display label in Excel.
    export_headers = list(headers)
    if len(export_headers) > 29:
        export_headers[29] = "ورژن برگه"
    records = all_records()
    payload = make_xlsx(export_headers, [record["row"] for record in records])

    # Validate the generated workbook before touching the existing master file.
    with zipfile.ZipFile(BytesIO(payload), "r") as zf:
        bad_member = zf.testzip()
        if bad_member or "xl/workbook.xml" not in zf.namelist() or "xl/worksheets/sheet1.xml" not in zf.namelist():
            raise RuntimeError("فایل اکسل تولیدشده معتبر نیست؛ فایل مرجع قبلی دست‌نخورده باقی ماند.")

    backup_path = None
    if target.exists():
        EXPORT_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_path = EXPORT_BACKUP_DIR / f"{target.stem}_before_refresh_{stamp}.xlsx"
        try:
            shutil.copy2(target, backup_path)
        except PermissionError as exc:
            raise RuntimeError("فایل اکسل مرجع در حال استفاده است یا اجازه خواندن ندارد. آن را در Excel ببندید و دوباره تلاش کنید.") from exc

    tmp_path = target.with_name(f".{target.stem}.daberia-{uuid.uuid4().hex}.tmp.xlsx")
    try:
        with open(tmp_path, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        with zipfile.ZipFile(tmp_path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member:
                raise RuntimeError("بررسی فایل موقت اکسل ناموفق بود.")
        # temp file is beside the target so replace is atomic on the same volume.
        os.replace(tmp_path, target)
    except PermissionError as exc:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise RuntimeError("فایل اکسل مقصد احتمالاً در Excel باز است یا اجازه جایگزینی آن وجود ندارد. فایل را در Excel ببندید و دوباره تلاش کنید.") from exc
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise

    stamp_iso = now_iso()
    save_master_export_settings(target, last_export_at=stamp_iso, last_export_count=len(records),
                                last_backup_path=str(backup_path) if backup_path else None)
    logging.info("Master Excel refreshed path=%s records=%s backup=%s", target, len(records), backup_path)
    return {"ok": True, "path": str(target), "count": len(records),
            "updated_existing": bool(backup_path), "backup_path": str(backup_path) if backup_path else None,
            "last_export_at": stamp_iso}


def db_connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.create_function("daberia_normalize", 1, normalize_cell, deterministic=True)
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    return con


def normalize_cell(v) -> str:
    if v is None:
        return ""
    s = str(v).replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def normalize_request_code(v) -> str:
    """Normalize request-code digits while preserving leading zeros and exact matching."""
    if v is None:
        return ""
    digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return normalize_cell(str(v).translate(digits))


def row_match_key(row: list) -> str:
    """Stable import match key; code alone is deliberately not unique."""
    row = list(row or [])
    while len(row) < 39:
        row.append(None)
    code = normalize_cell(row[3])
    if code:
        # Includes first/request date, request type, equipment and failure description.
        parts = [code, normalize_cell(row[4]), normalize_cell(row[5]), normalize_cell(row[6]),
                 normalize_cell(row[2]), normalize_cell(row[9]), normalize_cell(row[10]),
                 normalize_cell(row[11])]
        payload = "|".join(parts)
    else:
        payload = "|".join(normalize_cell(v) for v in row)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_access(data: dict) -> None:
    tmp = ACCESS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ACCESS_PATH)


def load_access() -> dict:
    if not ACCESS_PATH.exists():
        return {"version": 1, "users": [], "audit": []}
    try:
        value = json.loads(ACCESS_PATH.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("users"), list):
            raise ValueError("invalid access file")
        value.setdefault("audit", [])
        return value
    except Exception:
        logging.exception("Could not read access control file")
        return {"version": 1, "users": [], "audit": []}


def public_access_data(data: dict, include_audit: bool = False) -> dict:
    """Expose account metadata but never password hashes or salts."""
    users = []
    for source in data.get("users", []):
        user = {k: v for k, v in source.items() if k not in ("salt", "passwordHash", "iterations")}
        users.append(user)
    return {"version": 1, "users": users, "audit": (data.get("audit") or [])[-100:] if include_audit else []}


def dashboard_data_rows() -> list[dict]:
    raw = [x["row"] for x in all_records()]
    headers = get_headers()
    objects = []
    for row in raw:
        obj = {}; seen = defaultdict(int)
        for idx, header in enumerate(headers):
            n = seen[header]; seen[header] += 1
            key = header if n == 0 else f"{header}_{n}"
            obj[key] = row[idx] if idx < len(row) else None
        objects.append(obj)
    return objects


def init_db() -> None:
    ensure_dirs()
    with db_connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            row_json TEXT NOT NULL,
            match_key TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            search_text TEXT NOT NULL DEFAULT '',
            request_code_norm TEXT NOT NULL DEFAULT '',
            search_meta_version INTEGER NOT NULL DEFAULT 0
        )""")
        # Backward-compatible, additive migration: existing records and IDs are preserved.
        existing_columns = {row[1] for row in con.execute("PRAGMA table_info(records)")}
        if "search_text" not in existing_columns:
            con.execute("ALTER TABLE records ADD COLUMN search_text TEXT NOT NULL DEFAULT ''")
        if "request_code_norm" not in existing_columns:
            con.execute("ALTER TABLE records ADD COLUMN request_code_norm TEXT NOT NULL DEFAULT ''")
        if "search_meta_version" not in existing_columns:
            con.execute("ALTER TABLE records ADD COLUMN search_meta_version INTEGER NOT NULL DEFAULT 0")
        con.execute("CREATE INDEX IF NOT EXISTS idx_records_match_key ON records(match_key)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_records_request_code_norm ON records(request_code_norm)")
        con.execute("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.execute("INSERT OR IGNORE INTO app_meta(key,value) VALUES('created_at',?)", (now_iso(),))
        con.execute("INSERT OR IGNORE INTO app_meta(key,value) VALUES('schema_version','2')")
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('search_schema_version','1')")
    migrate_record_search_columns()
    seed = BASE_DIR / "ASTERIA_initial_data.json"
    with db_connect() as con:
        count = con.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    if count == 0 and seed.exists():
        payload = json.loads(seed.read_text(encoding="utf-8"))
        # A mobile installation ships the 39-column schema without sample rows.
        # The Windows app's real workbook is imported by the user after first launch.
        if payload.get("rows"):
            import_matrix(payload["headers"], payload["rows"], source="seed", backup=False)
            logging.info("Seeded database from original workbook: %s records", len(payload["rows"]))
        else:
            with db_connect() as con:
                con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('headers',?)",
                            (json.dumps(payload["headers"], ensure_ascii=False),))
            logging.info("Initialized empty DABERIA database with %s source columns", len(payload.get("headers", [])))


def record_search_fields(row: list) -> tuple[str, str]:
    """Return compact normalized fields used by fast search and exact request-code checks."""
    values = list(row or [])[:39]
    search_text = " ".join(normalize_cell(value) for value in values)
    code = values[3] if len(values) > 3 else ""
    return search_text, normalize_request_code(code)


def migrate_record_search_columns() -> None:
    """Populate additive search columns for legacy records without changing their source data."""
    with db_connect() as con:
        last_id = 0
        while True:
            batch = con.execute(
                "SELECT id,row_json FROM records WHERE id>? AND search_meta_version<1 ORDER BY id LIMIT 500",
                (last_id,),
            ).fetchall()
            if not batch:
                break
            last_id = int(batch[-1]["id"])
            updates = []
            for rec in batch:
                try:
                    row = json.loads(rec["row_json"])
                except Exception:
                    logging.exception("Could not migrate search metadata for record id=%s", rec["id"])
                    # Mark malformed legacy rows as migrated; original row_json is left untouched.
                    updates.append(("", "", int(rec["id"])))
                    continue
                search_text, request_code_norm = record_search_fields(row)
                updates.append((search_text, request_code_norm, int(rec["id"])))
            if updates:
                con.executemany(
                    "UPDATE records SET search_text=?,request_code_norm=?,search_meta_version=1 WHERE id=?",
                    updates,
                )


_BACKUP_QUEUE = queue.Queue(maxsize=1)
_BACKUP_WORKER_LOCK = threading.Lock()
_BACKUP_EXECUTION_LOCK = threading.Lock()
_BACKUP_WORKER_STARTED = False


def _backup_worker() -> None:
    while True:
        label = _BACKUP_QUEUE.get()
        try:
            result = make_backup(label)
            if result is None:
                logging.error("Queued database backup did not complete: %s", label)
            else:
                logging.info("Queued database backup completed: %s", result)
        except Exception:
            logging.exception("Queued database backup worker failed")
        finally:
            _BACKUP_QUEUE.task_done()


def schedule_backup(label: str = "after_update") -> None:
    """Queue at most one pending snapshot so routine writes do not wait for file copying."""
    global _BACKUP_WORKER_STARTED
    with _BACKUP_WORKER_LOCK:
        if not _BACKUP_WORKER_STARTED:
            threading.Thread(target=_backup_worker, name="DABERIA-Backup-Worker", daemon=True).start()
            _BACKUP_WORKER_STARTED = True
    try:
        _BACKUP_QUEUE.put_nowait(label)
    except queue.Full:
        # Coalesce bursts of edits into the next consistent full snapshot.
        logging.info("Queued backup coalesced; a snapshot is already pending (latest label=%s)", label)


def stop_server_after_user_exit(http_server) -> None:
    """Drain active requests and give background snapshots a bounded best-effort window."""
    # Let the shutdown HTTP response leave the socket before stopping serve_forever.
    time.sleep(0.25)

    active_deadline = time.monotonic() + 12.0
    while time.monotonic() < active_deadline:
        with _ACTIVE_HANDLER_LOCK:
            active = _ACTIVE_HANDLER_COUNT
        if active == 0:
            break
        time.sleep(0.10)
    else:
        with _ACTIVE_HANDLER_LOCK:
            active = _ACTIVE_HANDLER_COUNT
        logging.warning("Graceful exit active-request drain reached 12s; remaining handlers=%s", active)

    # A background backup is a safety copy, not the live database. Never wait forever
    # for it: writes have already been committed to SQLite before their HTTP response.
    # The copy is published atomically only after integrity_check, so an interrupted
    # copy remains a hidden *.tmp file and cannot masquerade as a valid backup.
    backup_deadline = time.monotonic() + 5.0
    while time.monotonic() < backup_deadline:
        with _BACKUP_QUEUE.mutex:
            pending_backups = _BACKUP_QUEUE.unfinished_tasks
        if pending_backups == 0:
            break
        time.sleep(0.10)
    else:
        with _BACKUP_QUEUE.mutex:
            pending_backups = _BACKUP_QUEUE.unfinished_tasks
        logging.warning(
            "Graceful exit is not waiting further for background backups (%s task(s) pending); "
            "live SQLite data remain committed and incomplete temp snapshots are cleaned at next startup.",
            pending_backups,
        )

    logging.info("DABERIA graceful exit: request drain finished; stopping local HTTP server")
    try:
        http_server.shutdown()
    except Exception:
        logging.exception("Could not stop DABERIA local service cleanly")


def cleanup_interrupted_backup_temps() -> None:
    """Remove only unpublished temp snapshots left by an interrupted background backup."""
    try:
        if not BACKUP_DIR.is_dir():
            return
        removed = 0
        for pattern in (".*.sqlite3.tmp", ".*.access_control.json.tmp"):
            for candidate in BACKUP_DIR.glob(pattern):
                try:
                    candidate.unlink(missing_ok=True)
                    removed += 1
                except OSError:
                    logging.warning("Could not remove interrupted backup temp file: %s", candidate)
        if removed:
            logging.info("Removed %s interrupted temporary backup file(s) from previous run", removed)
    except Exception:
        logging.exception("Interrupted backup temp cleanup failed")


def make_backup(label: str = "database") -> Path | None:
    """Serialize local snapshots so foreground safety copies and queued copies never collide."""
    with _BACKUP_EXECUTION_LOCK:
        return _make_backup_locked(label)


def _make_backup_locked(label: str = "database") -> Path | None:
    """Create and atomically publish a verified SQLite backup on the local data disk."""
    if not DB_PATH.exists():
        return None
    temp_db = None
    temp_access = None
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dest = BACKUP_DIR / f"{label}_{stamp}.sqlite3"
        temp_db = BACKUP_DIR / f".{label}_{stamp}.sqlite3.tmp"
        source_con = db_connect()
        try:
            backup_con = sqlite3.connect(str(temp_db), timeout=30)
            try:
                source_con.backup(backup_con)
                check = backup_con.execute("PRAGMA integrity_check").fetchone()[0]
                if check != "ok":
                    raise RuntimeError("SQLite backup integrity_check failed")
            finally:
                backup_con.close()
        finally:
            source_con.close()
        # An interrupted background copy must never look like a completed .sqlite3 backup.
        os.replace(temp_db, dest)
        if ACCESS_PATH.is_file():
            access_dest = BACKUP_DIR / f"{label}_{stamp}.access_control.json"
            temp_access = BACKUP_DIR / f".{label}_{stamp}.access_control.json.tmp"
            shutil.copy2(ACCESS_PATH, temp_access)
            os.replace(temp_access, access_dest)
        return dest
    except Exception:
        for temporary in (temp_db, temp_access):
            if temporary:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
        logging.exception("Database backup failed")
        return None


def save_data_location_config(target: Path) -> None:
    """Persist the selected data folder atomically for the next server start."""
    DATA_LOCATION_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    temporary = DATA_LOCATION_CONFIG.with_suffix(DATA_LOCATION_CONFIG.suffix + ".tmp")
    temporary.write_text(
        json.dumps({"version": 1, "data_dir": str(target)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary, DATA_LOCATION_CONFIG)


def migrate_data_directory(raw_target: str) -> dict:
    """Copy the live DABERIA data set to a new empty folder and validate it.

    After successful verification, switch the live process to the new folder.
    The previous folder is intentionally preserved as a rollback copy.
    """
    global DATA_DIR, DB_PATH, ACCESS_PATH, BACKUP_DIR, UPLOAD_BACKUP_DIR
    if os.environ.get("ASTERIA_DATA_DIR", "").strip():
        raise ValueError("سرور با متغیر محیطی ASTERIA_DATA_DIR اجرا شده است؛ برای تغییر مسیر، ابتدا این متغیر را در تنظیمات اجرای ویندوز حذف یا اصلاح کنید.")
    raw_target = str(raw_target or "").strip().strip('"')
    if not raw_target:
        raise ValueError("مسیر جدید را وارد کنید.")
    target = Path(raw_target).expanduser()
    if not target.is_absolute():
        raise ValueError("مسیر باید کامل باشد؛ مانند D:\\DABERIA_Data")
    # Live SQLite files must remain on a local fixed disk. A shared SMB folder is
    # appropriate for backups and attachments, not for concurrent direct DB I/O.
    raw_norm = raw_target.replace("/", "\\")
    is_unc = raw_norm.startswith("\\\\")
    is_mapped_network_drive = False
    if os.name == "nt" and target.drive:
        try:
            drive_root = target.drive + "\\"
            is_mapped_network_drive = ctypes.windll.kernel32.GetDriveTypeW(drive_root) == 4  # DRIVE_REMOTE
        except Exception:
            is_mapped_network_drive = False
    if is_unc or is_mapped_network_drive:
        raise ValueError("این مسیر، پوشه شبکه‌ای است. پایگاه زنده SQLite باید روی دیسک محلی کامپیوتر میزبان بماند. پوشه شبکه کارخانه فقط برای نسخه‌های پشتیبان و فایل‌های مشترک استفاده می‌شود.")
    target = target.resolve()
    source = DATA_DIR.resolve()
    app_dir = BASE_DIR.resolve()
    if target == source:
        return {"data_dir": str(source), "same_location": True, "record_count": record_count()}
    if target == Path(target.anchor) or target.parent == target:
        raise ValueError("انتخاب ریشه درایو به‌عنوان پوشه داده مجاز نیست. یک پوشه مشخص انتخاب کنید.")
    if target == app_dir or app_dir in target.parents or target in app_dir.parents:
        raise ValueError("پوشه داده نباید با پوشه نصب برنامه هم‌پوشانی داشته باشد.")
    if target == source or source in target.parents or target in source.parents:
        raise ValueError("مسیر جدید نباید داخل پوشه فعلی داده یا والد آن باشد.")
    if not DB_PATH.is_file():
        raise RuntimeError("فایل پایگاه داده فعلی پیدا نشد؛ انتقال انجام نشد.")

    target_existed = target.exists()
    try:
        target.mkdir(parents=True, exist_ok=True)
        if not target.is_dir():
            raise ValueError("مسیر انتخاب‌شده پوشه نیست.")
        if any(target.iterdir()):
            raise ValueError("پوشه مقصد خالی نیست. برای جلوگیری از بازنویسی فایل‌ها، یک پوشه خالی یا جدید انتخاب کنید.")
        probe = target / (".avden_write_test_" + uuid.uuid4().hex)
        probe.write_text("DABERIA", encoding="ascii")
        probe.unlink()
    except Exception:
        if not target_existed and target.exists():
            shutil.rmtree(target, ignore_errors=True)
        raise

    try:
        # A pre-migration backup stays in the source and is also copied to destination.
        backup = make_backup("before_data_location_change")
        if backup is None:
            raise RuntimeError("تهیه نسخه پشتیبان از پایگاه داده فعلی ناموفق بود؛ مسیر تغییر نکرد.")
        with db_connect() as current:
            current.execute("PRAGMA wal_checkpoint(FULL)")

        target_db = target / "asteria.sqlite3"
        with sqlite3.connect(str(DB_PATH), timeout=30) as src_con:
            with sqlite3.connect(str(target_db), timeout=30) as dst_con:
                src_con.backup(dst_con)
                check = dst_con.execute("PRAGMA integrity_check").fetchone()[0]
                copied_count = int(dst_con.execute("SELECT COUNT(*) FROM records").fetchone()[0])
        if check != "ok":
            raise RuntimeError("بررسی سلامت پایگاه داده کپی‌شده موفق نبود؛ مسیر قبلی حفظ شد.")

        # Copy users, backups, uploaded originals and any other sidecar files.
        excluded = {"asteria.sqlite3", "asteria.sqlite3-wal", "asteria.sqlite3-shm"}
        for item in DATA_DIR.iterdir():
            if item.name in excluded:
                continue
            dest = target / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=False)
            elif item.is_file():
                shutil.copy2(item, dest)

        # Re-check after all files are copied before activating the new location.
        with sqlite3.connect(str(target_db), timeout=30) as verify:
            if verify.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("اعتبارسنجی نهایی دیتابیس مقصد شکست خورد؛ مسیر قبلی حفظ شد.")
            final_count = int(verify.execute("SELECT COUNT(*) FROM records").fetchone()[0])
        if final_count != copied_count:
            raise RuntimeError("تعداد رکوردهای کپی‌شده با منبع یکسان نیست؛ مسیر قبلی حفظ شد.")

        # Persist the destination first; only then switch the active process paths.
        save_data_location_config(target)
        DATA_DIR = target
        DB_PATH = DATA_DIR / "asteria.sqlite3"
        ACCESS_PATH = DATA_DIR / "access_control.json"
        BACKUP_DIR = DATA_DIR / "backups"
        UPLOAD_BACKUP_DIR = DATA_DIR / "excel_originals"
        logging.warning("DABERIA data location changed from %s to %s; %s records copied", source, target, final_count)
        return {"data_dir": str(target), "record_count": final_count, "restart_required": False}
    except Exception:
        # The destination was required to be empty, so remove our partial copy only.
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        raise


def stop_server_after_migration(http_server) -> None:
    """Stop accepting requests after the successful response has had time to reach the browser."""
    time.sleep(1.4)
    try:
        http_server.shutdown()
    except Exception:
        logging.exception("Could not stop DABERIA cleanly after data relocation")


def get_headers() -> list[str]:
    meta = BASE_DIR / "ASTERIA_initial_data.json"
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8"))["headers"]
        except Exception:
            pass
    with db_connect() as con:
        rec = con.execute("SELECT value FROM app_meta WHERE key='headers'").fetchone()
    return json.loads(rec[0]) if rec else []


def set_headers(headers: list[str]) -> None:
    with db_connect() as con:
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('headers',?)", (json.dumps(headers, ensure_ascii=False),))


class ImportSnapshotConflict(Exception):
    """Raised when the live database changes after an import preview."""


def _import_database_snapshot(existing_rows) -> str:
    """Fingerprint full row content as well as IDs/timestamps for a two-step safe import."""
    material = [
        [
            int(row["id"]),
            str(row["match_key"] or ""),
            str(row["updated_at"] or ""),
            hashlib.sha256(str(row["row_json"] or "").encode("utf-8")).hexdigest(),
        ]
        for row in existing_rows
    ]
    payload = json.dumps(material, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _prepare_import_rows(headers: list, matrix: list[list]) -> list[list]:
    expected = get_headers()
    headers = ["" if h is None else str(h) for h in (headers or [])]
    # Accept the operator-facing Excel label while retaining the stable internal schema.
    if expected and len(headers) == len(expected) and len(headers) > 29 and headers[29] == "ورژن برگه":
        headers[29] = expected[29]
    if expected and headers != expected:
        raise ValueError("سرستون‌های فایل با ساختار اصلی اکسل یکسان نیستند. ترتیب و نام ۳۹ ستون باید بدون تغییر باشد.")
    if len(headers) != 39:
        raise ValueError(f"فایل باید دقیقاً ۳۹ ستون داشته باشد؛ تعداد ستون‌های تشخیص‌داده‌شده: {len(headers)}")

    clean_rows = []
    for raw in matrix or []:
        row = list(raw or [])[:39]
        if len(row) < 39:
            row.extend([None] * (39 - len(row)))
        if all(v is None or str(v).strip() == "" for v in row):
            continue
        clean_rows.append(row)
    if not clean_rows:
        raise ValueError("فایل اکسل هیچ رکوردی ندارد؛ برای جلوگیری از پاک‌شدن ناخواسته بانک، همگام‌سازی فایل خالی مجاز نیست.")
    return clean_rows


def _build_import_plan(clean_rows: list[list], existing_rows, mode: str) -> dict:
    existing: dict[str, list[int]] = defaultdict(list)
    existing_ids = set()
    for rec in existing_rows:
        rid = int(rec["id"])
        existing_ids.add(rid)
        existing[str(rec["match_key"])].append(rid)

    occurrence: dict[str, int] = defaultdict(int)
    planned_rows = []
    retained_ids = set()
    updated = 0
    inserted = 0
    for row in clean_rows:
        key = row_match_key(row)
        position = occurrence[key]
        occurrence[key] += 1
        candidates = existing.get(key, [])
        if position < len(candidates):
            record_id = candidates[position]
            retained_ids.add(record_id)
            updated += 1
        else:
            record_id = None
            inserted += 1
        planned_rows.append((row, key, record_id))

    stale_ids = sorted(existing_ids - retained_ids) if mode == "sync" else []
    stale_id_set = set(stale_ids)
    deleted_samples = []
    if stale_id_set:
        for rec in existing_rows:
            rid = int(rec["id"])
            if rid not in stale_id_set:
                continue
            try:
                stale_row = json.loads(rec["row_json"])
            except Exception:
                stale_row = []
            while len(stale_row) < 39:
                stale_row.append(None)
            deleted_samples.append({
                "id": rid,
                "request_code": "" if stale_row[3] is None else str(stale_row[3]),
                "request_type": "" if stale_row[2] is None else str(stale_row[2]),
                "executor_unit": "" if stale_row[17] is None else str(stale_row[17]),
                "device": "" if stale_row[9] is None else str(stale_row[9]),
                "failure": "" if stale_row[11] is None else str(stale_row[11]),
            })
            if len(deleted_samples) >= 12:
                break
    current_count = len(existing_ids)
    final_count = current_count + inserted - len(stale_ids)
    return {
        "planned_rows": planned_rows,
        "current_records": current_count,
        "total_imported": len(clean_rows),
        "updated": updated,
        "inserted": inserted,
        "deleted": len(stale_ids),
        "stale_ids": stale_ids,
        "deleted_samples": deleted_samples,
        "total_records": final_count,
    }


def import_matrix(
    headers: list,
    matrix: list[list],
    source: str = "manual",
    backup: bool = True,
    mode: str = "sync",
    dry_run: bool = False,
    expected_snapshot: str | None = None,
) -> dict:
    """Import a complete workbook snapshot by default; optional merge mode retains absent rows.

    Sync mode makes the records table an exact mirror of the workbook, while preserving
    users, permissions, actions, goals, app settings and all other app_meta records.
    A preview returns a snapshot token; commit rejects if the database changed meanwhile.
    """
    mode = str(mode or "sync").strip().lower()
    if mode not in ("sync", "merge"):
        raise ValueError("حالت ورود نامعتبر است؛ فقط sync یا merge پذیرفته می‌شود.")
    clean_rows = _prepare_import_rows(headers, matrix)
    stamp = now_iso()

    # A preview is read-only: it does not write the upload file, change metadata or touch SQLite.
    if dry_run:
        with db_connect() as con:
            existing_rows = con.execute("SELECT id,match_key,updated_at,row_json FROM records ORDER BY id").fetchall()
            snapshot = _import_database_snapshot(existing_rows)
            plan = _build_import_plan(clean_rows, existing_rows, mode)
        return {
            "ok": True,
            "preview_only": True,
            "mode": mode,
            "snapshot": snapshot,
            "current_records": plan["current_records"],
            "total_imported": plan["total_imported"],
            "updated": plan["updated"],
            "inserted": plan["inserted"],
            "deleted": plan["deleted"],
            "deleted_samples": plan["deleted_samples"],
            "total_records": plan["total_records"],
        }

    # Full, verified database backup is mandatory before any synchronization or merge.
    if backup:
        backup_path = make_backup("before_import")
        if backup_path is None:
            raise RuntimeError("تهیه نسخه پشتیبان کامل پیش از همگام‌سازی ناموفق بود؛ هیچ رکوردی تغییر نکرد.")

    with db_connect() as con:
        con.execute("BEGIN IMMEDIATE")
        existing_rows = con.execute("SELECT id,match_key,updated_at,row_json FROM records ORDER BY id").fetchall()
        snapshot = _import_database_snapshot(existing_rows)
        if expected_snapshot and snapshot != expected_snapshot:
            raise ImportSnapshotConflict(
                "بانک اطلاعاتی بعد از پیش‌نمایش تغییر کرده است؛ برای جلوگیری از حذف داده‌های تازه، هیچ تغییری انجام نشد. فایل را دوباره انتخاب کنید تا پیش‌نمایش تازه ساخته شود."
            )
        plan = _build_import_plan(clean_rows, existing_rows, mode)

        for row, key, record_id in plan["planned_rows"]:
            search_text, request_code_norm = record_search_fields(row)
            payload = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            if record_id is not None:
                con.execute(
                    "UPDATE records SET row_json=?,match_key=?,updated_at=?,search_text=?,request_code_norm=?,search_meta_version=1 WHERE id=?",
                    (payload, key, stamp, search_text, request_code_norm, record_id),
                )
            else:
                con.execute(
                    "INSERT INTO records(row_json,match_key,created_at,updated_at,search_text,request_code_norm,search_meta_version) VALUES(?,?,?,?,?,?,1)",
                    (payload, key, stamp, stamp, search_text, request_code_norm),
                )

        if mode == "sync" and plan["stale_ids"]:
            # Delete only rows absent from the confirmed workbook snapshot; keep the rest of the DB intact.
            con.executemany("DELETE FROM records WHERE id=?", [(rid,) for rid in plan["stale_ids"]])

        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('last_import',?)", (stamp,))
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('last_import_source',?)", (source,))
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('last_import_mode',?)", (mode,))
        final_count = int(con.execute("SELECT COUNT(*) FROM records").fetchone()[0])

    logging.info(
        "Excel %s completed source=%s imported=%s updated=%s inserted=%s deleted=%s total=%s",
        mode, source, plan["total_imported"], plan["updated"], plan["inserted"], plan["deleted"], final_count,
    )
    return {
        "ok": True,
        "preview_only": False,
        "mode": mode,
        "current_records": plan["current_records"],
        "total_imported": plan["total_imported"],
        "updated": plan["updated"],
        "inserted": plan["inserted"],
        "deleted": plan["deleted"],
        "total_records": final_count,
    }


def record_count() -> int:
    with db_connect() as con:
        return int(con.execute("SELECT COUNT(*) FROM records").fetchone()[0])


# Fields with reusable, repeatable choices in the original workbook. Values are
# generated from the live database so options grow automatically as users add data.
DROPDOWN_FIELD_INDICES = (
    0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 16, 17, 18,
    21, 22, 23, 24, 25, 26, 28, 29, 30, 31, 33, 35, 36, 37, 38,
)


def get_field_options() -> dict[str, list[str]]:
    counters: dict[int, dict[str, int]] = {i: defaultdict(int) for i in DROPDOWN_FIELD_INDICES}
    with db_connect() as con:
        rows = con.execute("SELECT row_json FROM records").fetchall()
    for rec in rows:
        try:
            row = json.loads(rec["row_json"])
        except Exception:
            continue
        for index in DROPDOWN_FIELD_INDICES:
            if index >= len(row):
                continue
            value = row[index]
            if value is None:
                continue
            text_value = str(value).strip()
            if text_value:
                counters[index][text_value] += 1
    # Most-used values appear first, making long dropdowns faster to use.
    return {
        str(index): [value for value, _ in sorted(counter.items(), key=lambda item: (-item[1], item[0]))]
        for index, counter in counters.items()
    }


def all_records() -> list[dict]:
    with db_connect() as con:
        rows = con.execute("SELECT id,row_json,created_at,updated_at FROM records ORDER BY id").fetchall()
    return [{"id": r["id"], "row": json.loads(r["row_json"]), "created_at": r["created_at"], "updated_at": r["updated_at"]} for r in rows]


def query_records(q: str = "", filters: dict | None = None, limit: int | None = None,
                  offset: int = 0) -> tuple[list[dict], int]:
    """Filter and page records in SQLite; decode JSON only for the requested result page."""
    qn = normalize_cell(q)
    filters = filters or {}
    clauses: list[str] = []
    params: list = []
    if qn:
        clauses.append("instr(search_text, ?) > 0")
        params.append(qn)
    for idx_s, needle in filters.items():
        try:
            idx = int(idx_s)
        except Exception:
            continue
        needle_norm = normalize_cell(needle)
        if idx < 0 or idx >= 39 or not needle_norm:
            continue
        clauses.append(f"instr(daberia_normalize(json_extract(row_json, '$[{idx}]')), ?) > 0")
        params.append(needle_norm)
    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_connect() as con:
        total = int(con.execute("SELECT COUNT(*) FROM records" + where_sql, params).fetchone()[0])
        sql = "SELECT id,row_json,created_at,updated_at FROM records" + where_sql + " ORDER BY id DESC"
        query_params = list(params)
        if limit is not None:
            safe_limit = max(1, min(1000000, int(limit)))
            safe_offset = max(0, int(offset))
            sql += " LIMIT ? OFFSET ?"
            query_params.extend((safe_limit, safe_offset))
        rows = con.execute(sql, query_params).fetchall()
    result = []
    for rec in rows:
        try:
            values = json.loads(rec["row_json"])
        except Exception:
            logging.exception("Skipping malformed record JSON for id=%s", rec["id"])
            continue
        result.append({"id": rec["id"], "row": values,
                       "created_at": rec["created_at"], "updated_at": rec["updated_at"]})
    return result, total


def filter_records(q: str = "", filters: dict | None = None) -> list[dict]:
    """Compatibility wrapper for exports that need every matching row."""
    return query_records(q, filters)[0]


def user_for_session(cookie_header: str) -> dict | None:
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header or "")
        sid = cookie.get("ASTERIA_SESSION")
        sid = sid.value if sid else ""
    except Exception:
        sid = ""
    if not sid:
        return None
    with SESSIONS_LOCK:
        info = SESSIONS.get(sid)
        if not info or info.get("expires", 0) < time.time():
            SESSIONS.pop(sid, None)
            return None
    access = load_access()
    user = next((u for u in access.get("users", []) if str(u.get("username", "")).lower() == info.get("username", "").lower()), None)
    if not user or not user.get("active", True):
        return None
    return user


def user_has(user: dict | None, capability: str) -> bool:
    if not user:
        return False
    if user.get("root") or user.get("role") == "admin":
        return True
    permissions = user.get("permissions") or {}
    return bool(permissions.get(capability))


def xlsx_col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def xlsx_cell_value(cell: ET.Element, shared: list[str]):
    typ = cell.attrib.get("t")
    if typ == "inlineStr":
        return "".join(t.text or "" for t in cell.findall(".//{*}t"))
    v = cell.find("{*}v")
    if v is None or v.text is None:
        return None
    raw = v.text
    if typ == "s":
        try:
            return shared[int(raw)]
        except Exception:
            return ""
    if typ == "b":
        return raw == "1"
    if typ in ("str", "e"):
        return raw
    try:
        n = float(raw)
        return int(n) if n.is_integer() else n
    except Exception:
        return raw


def read_xlsx(data: bytes) -> tuple[list[str], list[list]]:
    try:
        z = zipfile.ZipFile(BytesIO(data))
    except Exception as exc:
        raise ValueError("فایل ورودی XLSX معتبر نیست. فایل را در Excel با فرمت .xlsx ذخیره کنید.") from exc
    with z:
        names = set(z.namelist())
        if "xl/workbook.xml" not in names:
            raise ValueError("ساختار فایل اکسل شناسایی نشد.")
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("{*}si"):
                shared.append("".join(t.text or "" for t in si.findall(".//{*}t")))
        sheet_path = "xl/worksheets/sheet1.xml"
        try:
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            first_sheet = wb.find(".//{*}sheet")
            if first_sheet is not None:
                rid = first_sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                if rid and "xl/_rels/workbook.xml.rels" in names:
                    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
                    for rel in rels.findall("{*}Relationship"):
                        if rel.attrib.get("Id") == rid:
                            target = rel.attrib.get("Target", "worksheets/sheet1.xml").replace("\\", "/")
                            if target.startswith("/"):
                                sheet_path = target.lstrip("/")
                            elif target.startswith("xl/"):
                                sheet_path = target
                            else:
                                sheet_path = "xl/" + target
                            break
        except Exception:
            pass
        if sheet_path not in names:
            raise ValueError("برگه اول فایل اکسل قابل خواندن نیست.")
        root = ET.fromstring(z.read(sheet_path))
        matrix: list[list] = []
        for row_el in root.findall(".//{*}sheetData/{*}row"):
            rownum = int(row_el.attrib.get("r", len(matrix) + 1))
            vals: dict[int, object] = {}
            max_col = -1
            for cell in row_el.findall("{*}c"):
                ref = cell.attrib.get("r", "A1")
                letters = re.match(r"([A-Z]+)", ref.upper())
                col = 0
                if letters:
                    for ch in letters.group(1):
                        col = col * 26 + ord(ch) - 64
                    col -= 1
                vals[col] = xlsx_cell_value(cell, shared)
                max_col = max(max_col, col)
            row = [None] * (max_col + 1)
            for idx, value in vals.items():
                row[idx] = value
            while len(matrix) < rownum - 1:
                matrix.append([])
            matrix.append(row)
    matrix = [row for row in matrix if any(v is not None and str(v).strip() != "" for v in row)]
    if not matrix:
        raise ValueError("فایل اکسل فاقد داده است.")
    headers = ["" if h is None else str(h) for h in matrix[0]]
    return headers, matrix[1:]


def make_xlsx(headers: list[str], rows: list[list]) -> bytes:
    ncols = len(headers)
    nrows = len(rows) + 1
    last_col = xlsx_col(ncols)
    time_columns = {15, 27, 32, 34}
    def cell_xml(ref: str, value, header=False, col_idx=None) -> str:
        style = ' s="1"' if header else (' s="2"' if col_idx in time_columns and isinstance(value, (int, float)) and not isinstance(value, bool) else "")
        if value is None or value == "":
            return ""
        if isinstance(value, bool):
            return f'<c r="{ref}" t="b"{style}><v>{1 if value else 0}</v></c>'
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<c r="{ref}"{style}><v>{value}</v></c>'
        txt = xml_escape(str(value))
        return f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{txt}</t></is></c>'
    xml_rows = []
    head_cells = "".join(cell_xml(f"{xlsx_col(i+1)}1", h, True, i) for i, h in enumerate(headers))
    xml_rows.append(f'<row r="1" ht="36" customHeight="1">{head_cells}</row>')
    for ridx, row in enumerate(rows, start=2):
        row = list(row or [])[:ncols]
        if len(row) < ncols:
            row.extend([None] * (ncols - len(row)))
        cells = "".join(cell_xml(f"{xlsx_col(c+1)}{ridx}", val, False, c) for c, val in enumerate(row))
        xml_rows.append(f'<row r="{ridx}">{cells}</row>')
    widths = []
    for i, h in enumerate(headers, start=1):
        width = min(36, max(13, int(len(str(h)) * 1.3 + 5)))
        widths.append(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<dimension ref="A1:{last_col}{nrows}"/><sheetViews><sheetView workbookViewId="0" rightToLeft="1">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="19"/><cols>' + "".join(widths) + '</cols><sheetData>'
        + "".join(xml_rows) + f'</sheetData><autoFilter ref="A1:{last_col}{nrows}"/>'
        '<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>'
        '</worksheet>'
    )
    styles = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <numFmts count="1"><numFmt numFmtId="164" formatCode="hh:mm"/></numFmts>
      <fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Arial"/></font></fonts>
      <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF263746"/><bgColor indexed="64"/></patternFill></fill></fills>
      <borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFD7DEE5"/></left><right style="thin"><color rgb="FFD7DEE5"/></right><top style="thin"><color rgb="FFD7DEE5"/></top><bottom style="thin"><color rgb="FFD7DEE5"/></bottom><diagonal/></border></borders>
      <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
      <cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf><xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1"/></cellXfs>
      <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
    </styleSheet>'''
    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
      <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
    </Types>'''
    rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
    </Relationships>'''
    workbook = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <sheets><sheet name="اطلاعات تعمیرات" sheetId="1" r:id="rId1"/></sheets>
    </workbook>'''
    workbook_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
    </Relationships>'''
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/styles.xml", styles)
    return out.getvalue()


def make_xlsx_matrix(matrix: list[list], sheet_name: str = "گزارش", header_row: int = 1) -> bytes:
    """Create a simple RTL .xlsx worksheet from an arbitrary 2D matrix."""
    matrix = [list(row or []) for row in (matrix or [])]
    if not matrix:
        matrix = [["گزارش DABERIA"]]
    ncols = max(1, max((len(row) for row in matrix), default=1))
    nrows = len(matrix)
    header_row = max(1, min(int(header_row or 1), nrows))
    last_col = xlsx_col(ncols)

    def cell_xml(ref: str, value, header=False) -> str:
        style = ' s="1"' if header else ""
        if value is None or value == "":
            return ""
        if isinstance(value, bool):
            return f'<c r="{ref}" t="b"{style}><v>{1 if value else 0}</v></c>'
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<c r="{ref}"{style}><v>{value}</v></c>'
        txt = xml_escape(str(value))
        return f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{txt}</t></is></c>'

    xml_rows = []
    for ridx, values in enumerate(matrix, start=1):
        values = values[:ncols] + [None] * max(0, ncols - len(values))
        cells = "".join(cell_xml(f"{xlsx_col(c+1)}{ridx}", value, header=(ridx == header_row))
                         for c, value in enumerate(values))
        xml_rows.append(f'<row r="{ridx}" ht="{30 if ridx == 1 else 19}" customHeight="1">{cells}</row>')
    widths = []
    for col in range(ncols):
        samples = [str(row[col]) for row in matrix[:250] if col < len(row) and row[col] not in (None, "")]
        width = min(48, max(12, max((len(x) for x in samples), default=10) * 1.15 + 3))
        widths.append(f'<col min="{col+1}" max="{col+1}" width="{width:.1f}" customWidth="1"/>')

    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<dimension ref="A1:{last_col}{nrows}"/><sheetViews><sheetView workbookViewId="0" rightToLeft="1">'
        f'<pane ySplit="{header_row}" topLeftCell="A{header_row+1}" activePane="bottomLeft" state="frozen"/>'
        f'<selection pane="bottomLeft" activeCell="A{header_row+1}" sqref="A{header_row+1}"/></sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="19"/><cols>' + "".join(widths) + '</cols><sheetData>'
        + "".join(xml_rows) + f'</sheetData><autoFilter ref="A{header_row}:{last_col}{nrows}"/>'
        + '<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>'
        + '</worksheet>'
    )
    styles = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Arial"/></font></fonts>
      <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF263746"/><bgColor indexed="64"/></patternFill></fill></fills>
      <borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFD7DEE5"/></left><right style="thin"><color rgb="FFD7DEE5"/></right><top style="thin"><color rgb="FFD7DEE5"/></top><bottom style="thin"><color rgb="FFD7DEE5"/></bottom><diagonal/></border></borders>
      <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
      <cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf></cellXfs>
      <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
    </styleSheet>"""
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
      <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
    </Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
    </Relationships>"""
    safe_sheet = xml_escape((str(sheet_name or "گزارش")[:31]), {'"': '&quot;'})
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{safe_sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
    workbook_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
    </Relationships>"""
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/styles.xml", styles)
    return out.getvalue()


class Handler(BaseHTTPRequestHandler):
    server_version = "DABERIA/Personal-2.2"

    def setup(self):
        global _ACTIVE_HANDLER_COUNT
        super().setup()
        with _ACTIVE_HANDLER_LOCK:
            _ACTIVE_HANDLER_COUNT += 1
        self._daberia_handler_counted = True

    def finish(self):
        global _ACTIVE_HANDLER_COUNT
        try:
            super().finish()
        finally:
            if getattr(self, "_daberia_handler_counted", False):
                with _ACTIVE_HANDLER_LOCK:
                    _ACTIVE_HANDLER_COUNT = max(0, _ACTIVE_HANDLER_COUNT - 1)
                self._daberia_handler_counted = False

    def log_message(self, fmt, *args):
        logging.info("%s - %s", self.address_string(), fmt % args)

    def send_bytes(self, payload: bytes, content_type="application/octet-stream", status=200, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        extra_headers = extra_headers or {}
        self.send_header("Cache-Control", extra_headers.get("Cache-Control", "no-store"))
        for k, v in extra_headers.items():
            if k.lower() != "cache-control":
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def send_cached_file(self, file_path: Path, content_type: str, max_age: int = 86400):
        """Serve version-stable local assets with ETag validation and a short browser cache."""
        try:
            stat = file_path.stat()
            etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
            cache_control = f"public, max-age={int(max_age)}, must-revalidate"
            requested = self.headers.get("If-None-Match", "")
            requested_tags = {tag.strip() for tag in requested.split(",")}
            if "*" in requested_tags or etag in requested_tags:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", cache_control)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                return
            self.send_bytes(file_path.read_bytes(), content_type, 200,
                            {"Cache-Control": cache_control, "ETag": etag})
        except FileNotFoundError:
            self.send_json({"error": "فایل پیدا نشد."}, 404)

    def send_json(self, value, status=200, extra_headers=None):
        self.send_bytes(json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status, extra_headers)

    def read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 100 * 1024 * 1024:
            raise ValueError("حجم درخواست بیش از ۱۰۰ مگابایت است.")
        return self.rfile.read(length) if length else b""

    def require_user(self) -> dict | None:
        return user_for_session(self.headers.get("Cookie", ""))

    def require_capability(self, capability: str | None = None) -> dict | None:
        user = self.require_user()
        if not user:
            self.send_json({"error": "برای ادامه ابتدا وارد سامانه شوید."}, 401)
            return None
        if capability and not user_has(user, capability):
            self.send_json({"error": "حساب شما مجوز انجام این عملیات را ندارد."}, 403)
            return None
        return user

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        with EXIT_SHUTDOWN_LOCK:
            exit_in_progress = EXIT_SHUTDOWN_REQUESTED
        if exit_in_progress:
            self.send_json({"error": "DABERIA در حال خروج امن است؛ درخواست جدید پذیرفته نمی‌شود."}, 503)
            return
        if path == "/_mobile_health":
            self.send_json({"ok": True, "platform": "android", "records": record_count()})
        elif path == "/splash":
            self.serve_splash()
        elif path == "/":
            self.serve_launcher()
        elif path == "/dashboard":
            self.serve_dashboard()
        elif path == "/manage":
            self.serve_manager()
        elif path == "/api/exit-capability":
            # Read-only feature handshake used by the launcher and exit UI.
            # It deliberately reveals no user or database information.
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                self.send_json({"error": "این بررسی فقط از رایانه میزبان مجاز است."}, 403)
                return
            self.send_json({"ok": True, "feature": "graceful-exit", "api_version": 2})
        elif path == "/api/access":
            current = self.require_user()
            self.send_json(public_access_data(load_access(), include_audit=bool(current)))
        elif path == "/api/auth-challenge":
            username = str(qs.get("username", [""])[0]).strip().lower()
            access = load_access()
            account = next((u for u in access.get("users", []) if str(u.get("username", "")).lower() == username and u.get("active", True)), None)
            if not account or not account.get("salt") or not account.get("passwordHash"):
                self.send_json({"error": "نام کاربری پیدا نشد یا غیرفعال است."}, 401); return
            challenge_id = uuid.uuid4().hex
            nonce_bytes = os.urandom(32)
            nonce = base64.b64encode(nonce_bytes).decode("ascii")
            with AUTH_CHALLENGES_LOCK:
                # Expire old, unused challenges while keeping memory bounded.
                for key in list(AUTH_CHALLENGES):
                    if AUTH_CHALLENGES[key].get("expires", 0) < time.time():
                        AUTH_CHALLENGES.pop(key, None)
                AUTH_CHALLENGES[challenge_id] = {"username": username, "nonce": nonce, "expires": time.time() + 120}
            self.send_json({"challengeId": challenge_id, "nonce": nonce, "salt": account["salt"], "iterations": int(account.get("iterations") or 150000)})
        elif path.startswith("/api/appstate/"):
            key = path.rsplit("/", 1)[-1]
            if key not in APPSTATE_CAPS:
                self.send_json({"error": "کلید ذخیره‌سازی ناشناخته است."}, 404); return
            if not self.require_capability():
                return
            with db_connect() as con:
                rec = con.execute("SELECT value FROM app_meta WHERE key=?", ("state:" + key,)).fetchone()
            self.send_json({"value": rec[0] if rec else None})
        elif path == "/api/dashboard-data":
            if not self.require_capability():
                return
            self.send_json({"headers": get_headers(), "rows": dashboard_data_rows()})
        elif path == "/api/whoami":
            user = self.require_capability()
            if user:
                self.send_json({"username": user.get("username"), "name": user.get("name"), "role": user.get("role"),
                                "root": bool(user.get("root")), "permissions": user.get("permissions") or {}})
        elif path == "/api/admin/data-location":
            user = self.require_user()
            if not user:
                self.send_json({"error": "برای دسترسی به تنظیمات پیشرفته ابتدا وارد سامانه شوید."}, 401); return
            if not (user.get("root") or user.get("role") == "admin"):
                self.send_json({"error": "تغییر محل سرور فقط در اختیار مدیر سامانه است."}, 403); return
            if os.environ.get("DABERIA_ANDROID"):
                self.send_json({"data_dir": "حافظه داخلی اختصاصی برنامه دبیریا", "record_count": record_count(),
                                "db_exists": DB_PATH.is_file(), "restart_required": False, "mobile_fixed": True})
            else:
                self.send_json({"data_dir": str(DATA_DIR), "record_count": record_count(),
                                "db_exists": DB_PATH.is_file(), "restart_required": False})
        elif path == "/api/status":
            user = self.require_capability()
            if user:
                with db_connect() as con:
                    last = con.execute("SELECT value FROM app_meta WHERE key='last_import'").fetchone()
                self.send_json({"count": record_count(), "last_import": last[0] if last else None, "data_dir": str(DATA_DIR)})
        elif path == "/api/export-target":
            user = self.require_capability("exportData")
            if not user:
                return
            settings = load_master_export_settings()
            try:
                target = validate_master_export_path(settings.get("target_path"))
                exists = target.is_file()
                size = target.stat().st_size if exists else None
            except Exception:
                exists = False
                size = None
            if os.environ.get("DABERIA_ANDROID"):
                settings["target_path"] = "خروجی با انتخاب محل ذخیره در گوشی انجام می‌شود"
                exists = False
                size = None
            self.send_json({**settings, "exists": exists, "size": size,
                            "can_change": (not os.environ.get("DABERIA_ANDROID")) and bool(user.get("root") or user.get("role") == "admin")})
        elif path == "/api/field-options":
            user = self.require_capability()
            if not user:
                return
            self.send_json({"options": get_field_options()})
        elif path == "/api/check-request-code":
            user = self.require_capability()
            if not user:
                return
            code = normalize_request_code(qs.get("code", [""])[0])
            try:
                exclude_id = int(qs.get("exclude_id", ["0"])[0] or 0)
            except (TypeError, ValueError):
                exclude_id = 0
            if not code:
                self.send_json({"duplicate": False, "count": 0})
                return
            # Check exact equality (not substring matching) and return only a count,
            # never exposing the contents of other request records to the browser.
            with db_connect() as con:
                duplicate_count = int(con.execute(
                    "SELECT COUNT(*) FROM records WHERE request_code_norm=? AND (?=0 OR id<>?)",
                    (code, exclude_id, exclude_id),
                ).fetchone()[0])
            self.send_json({"duplicate": duplicate_count > 0, "count": duplicate_count})
        elif path == "/api/records":
            user = self.require_capability()
            if not user:
                return
            q = qs.get("q", [""])[0]
            filters_raw = qs.get("filters", ["{}"])[0]
            try:
                filters = json.loads(filters_raw)
            except Exception:
                filters = {}
            page = max(1, int(qs.get("page", ["1"])[0]))
            page_size = min(200, max(1, int(qs.get("page_size", ["50"])[0])))
            start = (page - 1) * page_size
            results, total = query_records(q, filters, limit=page_size, offset=start)
            self.send_json({"headers": get_headers(), "total": total, "page": page,
                            "page_size": page_size, "pages": max(1, (total + page_size - 1) // page_size),
                            "items": results})
        elif re.fullmatch(r"/api/records/\d+", path):
            user = self.require_capability()
            if not user:
                return
            record_id = int(path.rsplit("/", 1)[1])
            with db_connect() as con:
                rec = con.execute("SELECT id,row_json,created_at,updated_at FROM records WHERE id=?", (record_id,)).fetchone()
            if not rec:
                self.send_json({"error": "رکورد پیدا نشد."}, 404)
            else:
                self.send_json({"id": rec["id"], "row": json.loads(rec["row_json"]), "created_at": rec["created_at"], "updated_at": rec["updated_at"]})
        elif path == "/api/export.xlsx":
            user = self.require_capability("exportData")
            if not user:
                return
            q = qs.get("q", [""])[0]
            try:
                filters = json.loads(qs.get("filters", ["{}"])[0])
            except Exception:
                filters = {}
            rows = filter_records(q, filters)
            export_headers = list(get_headers())
            if len(export_headers) > 29:
                export_headers[29] = "ورژن برگه"
            payload = make_xlsx(export_headers, [x["row"] for x in rows])
            filename = "DABERIA_filtered.xlsx" if q or filters else "DABERIA_all_records.xlsx"
            self.send_bytes(payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 200,
                            {"Content-Disposition": f'attachment; filename="{filename}"'})
        elif path in ("/plotly.min.js", "/xlsx.full.min.js"):
            # Optional local copies allow the dashboard to operate without a CDN connection.
            asset = BASE_DIR / path.lstrip("/")
            if asset.is_file():
                self.send_cached_file(asset, "application/javascript; charset=utf-8", max_age=86400)
            else:
                self.send_json({"error": "کتابخانه محلی پیدا نشد."}, 404)
        elif path.startswith("/static/"):
            self.serve_static(path)
        elif path == "/favicon.ico":
            self.send_bytes(b"", "image/x-icon", 204)
        else:
            self.send_json({"error": "مسیر موردنظر پیدا نشد."}, 404)

    def do_POST(self):
        global EXIT_SHUTDOWN_REQUESTED
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path != "/api/shutdown":
                with EXIT_SHUTDOWN_LOCK:
                    exit_in_progress = EXIT_SHUTDOWN_REQUESTED
                if exit_in_progress:
                    self.send_json({"error": "DABERIA در حال خروج امن است؛ درخواست جدید پذیرفته نمی‌شود."}, 503)
                    return
            body = self.read_body()
            if path == "/api/shutdown":
                if os.environ.get("DABERIA_ANDROID"):
                    self.send_json({"error": "برای بستن دبیریا از دکمه بازگشت گوشی استفاده کنید."}, 400)
                    return
                expected_origin = f"http://127.0.0.1:{self.server.server_port}"
                origin = self.headers.get("Origin", "")
                content_type = self.headers.get("Content-Type", "").lower()
                if self.client_address[0] not in ("127.0.0.1", "::1") or origin != expected_origin:
                    self.send_json({"error": "درخواست خروج فقط از پنجره محلی DABERIA پذیرفته می‌شود."}, 403)
                    return
                if not content_type.startswith("application/json"):
                    self.send_json({"error": "نوع درخواست خروج معتبر نیست."}, 415)
                    return
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                except Exception:
                    self.send_json({"error": "درخواست خروج قابل خواندن نیست."}, 400)
                    return
                start_shutdown = False
                with EXIT_SHUTDOWN_LOCK:
                    if not EXIT_SHUTDOWN_REQUESTED:
                        EXIT_SHUTDOWN_REQUESTED = True
                        EXIT_REQUEST_FILE.parent.mkdir(parents=True, exist_ok=True)
                        temp_signal = EXIT_REQUEST_FILE.with_suffix(".tmp")
                        temp_signal.write_text(json.dumps({"requested_at": now_iso(), "pid": os.getpid()}, ensure_ascii=False), encoding="utf-8")
                        os.replace(temp_signal, EXIT_REQUEST_FILE)
                        start_shutdown = True
                self.send_json({"ok": True, "message": "درخواست خروج ثبت شد؛ درخواست‌های جاری تخلیه و سرور با مهلت ایمن متوقف می‌شود."})
                if start_shutdown:
                    threading.Thread(target=stop_server_after_user_exit, args=(self.server,),
                                     name="DABERIA-Graceful-Shutdown", daemon=True).start()
            elif path == "/api/admin/data-location":
                if os.environ.get("DABERIA_ANDROID"):
                    self.send_json({"error": "در نسخه موبایل، محل پایگاه داده در حافظه داخلی امن برنامه ثابت است و قابل انتقال به مسیر ویندوز نیست."}, 400)
                    return
                user = self.require_user()
                if not user:
                    self.send_json({"error": "برای تغییر محل سرور ابتدا وارد سامانه شوید."}, 401); return
                if not (user.get("root") or user.get("role") == "admin"):
                    self.send_json({"error": "تغییر محل سرور فقط در اختیار مدیر سامانه است."}, 403); return
                data = json.loads(body.decode("utf-8"))
                result = migrate_data_directory(data.get("data_dir", ""))
                if result.get("same_location"):
                    self.send_json({"ok": True, "same_location": True, **result})
                    return
                if result.get("restart_required", False):
                    self.send_json({"ok": True, **result,
                                    "message": "اطلاعات کپی شد. برای فعال‌شدن مسیر جدید، برنامه را دوباره اجرا کنید."})
                    threading.Thread(target=stop_server_after_migration, args=(self.server,), daemon=True).start()
                else:
                    self.send_json({"ok": True, **result,
                                    "message": "مسیر جدید با موفقیت فعال شد؛ ادامه کار از محل جدید انجام می‌شود."})
            elif path.startswith("/api/appstate/"):
                key = path.rsplit("/", 1)[-1]
                capability = APPSTATE_CAPS.get(key)
                if not capability:
                    self.send_json({"error": "کلید ذخیره‌سازی ناشناخته است."}, 404); return
                user = self.require_capability(capability)
                if not user:
                    return
                data = json.loads(body.decode("utf-8"))
                value = data.get("value")
                if value is None:
                    self.send_json({"error": "مقدار ذخیره‌سازی خالی است."}, 400); return
                with db_connect() as con:
                    con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES(?,?)", ("state:" + key, str(value)))
                schedule_backup("after_appstate_update")
                self.send_json({"ok": True})
            elif path == "/api/access":
                data = json.loads(body.decode("utf-8"))
                if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("users"), list):
                    self.send_json({"error": "ساختار اطلاعات کاربران معتبر نیست."}, 400)
                    return
                existing = load_access()
                user = self.require_user()
                if existing.get("users") and not user:
                    self.send_json({"error": "برای ذخیره تنظیمات کاربران باید وارد سامانه باشید."}, 401)
                    return
                old_users = {str(x.get("id")): x for x in existing.get("users", [])}
                incoming = [x for x in data.get("users", []) if isinstance(x, dict)]
                new_users = {str(x.get("id")): x for x in incoming}
                if existing.get("users") and user and not user.get("root"):
                    if set(old_users) != set(new_users):
                        self.send_json({"error": "فقط مدیر اصلی می‌تواند حساب‌های کاربری را تغییر دهد."}, 403); return
                    for uid, old_u in old_users.items():
                        new_u = new_users[uid]
                        old_cmp = {k:v for k,v in old_u.items() if k not in ("salt", "passwordHash", "iterations")}
                        new_cmp = {k:v for k,v in new_u.items() if k not in ("salt", "passwordHash", "iterations")}
                        if uid == str(user.get("id")):
                            if old_cmp != new_cmp:
                                self.send_json({"error": "کاربر فقط مجاز به تغییر رمز خودش است."}, 403); return
                        elif old_cmp != new_cmp:
                            self.send_json({"error": "فقط مدیر اصلی می‌تواند مجوزها یا حساب دیگران را تغییر دهد."}, 403); return
                merged_users = []
                for item in incoming:
                    uid = str(item.get("id"))
                    old_u = old_users.get(uid)
                    merged = dict(item)
                    if old_u:
                        # A redacted GET must never erase credentials on subsequent saves.
                        allow_secret_update = bool(user and (user.get("root") or uid == str(user.get("id"))))
                        for secret in ("salt", "passwordHash", "iterations"):
                            if not (allow_secret_update and item.get(secret)):
                                if secret in old_u:
                                    merged[secret] = old_u[secret]
                    elif existing.get("users") and not (user and user.get("root")):
                        self.send_json({"error": "فقط مدیر اصلی می‌تواند حساب جدید بسازد."}, 403); return
                    if not merged.get("salt") or not merged.get("passwordHash"):
                        self.send_json({"error": "اطلاعات رمز عبور حساب جدید یا تغییر یافته کامل نیست."}, 400); return
                    merged_users.append(merged)
                if not existing.get("users"):
                    if not merged_users or not any(u.get("root") for u in merged_users):
                        self.send_json({"error": "در راه‌اندازی اولیه باید حساب مدیر اصلی ساخته شود."}, 400); return
                save_access({"version": 1, "users": merged_users, "audit": (data.get("audit") or [])[-100:]})
                schedule_backup("after_access_update")
                self.send_json({"ok": True})
            elif path == "/api/session":
                data = json.loads(body.decode("utf-8"))
                username = str(data.get("username", "")).strip().lower()
                challenge_id = str(data.get("challengeId", ""))
                proof = str(data.get("proof", ""))
                with AUTH_CHALLENGES_LOCK:
                    challenge = AUTH_CHALLENGES.pop(challenge_id, None)
                access = load_access()
                account = next((u for u in access.get("users", []) if str(u.get("username", "")).lower() == username and u.get("active", True)), None)
                if not account or not challenge or challenge.get("username") != username or challenge.get("expires", 0) < time.time():
                    self.send_json({"error": "تأیید نشست کاربری ناموفق بود. دوباره وارد شوید."}, 401)
                    return
                try:
                    nonce = base64.b64decode(challenge["nonce"], validate=True)
                    supplied = base64.b64decode(proof, validate=True)
                    secret = base64.b64decode(account["passwordHash"], validate=True)
                    expected = hmac.new(secret, nonce, hashlib.sha256).digest()
                except Exception:
                    self.send_json({"error": "پاسخ احراز هویت معتبر نیست."}, 401); return
                if not hmac.compare_digest(expected, supplied):
                    self.send_json({"error": "نام کاربری یا رمز عبور صحیح نیست."}, 401); return
                sid = uuid.uuid4().hex + uuid.uuid4().hex
                with SESSIONS_LOCK:
                    SESSIONS[sid] = {"username": username, "expires": time.time() + 12 * 60 * 60}
                secure_cookie = "; Secure" if isinstance(self.connection, ssl.SSLSocket) else ""
                self.send_json({"ok": True, "expires_in": 43200}, 200,
                               {"Set-Cookie": f"ASTERIA_SESSION={sid}; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200{secure_cookie}"})
            elif path == "/api/logout":
                cookie = SimpleCookie(); cookie.load(self.headers.get("Cookie", ""))
                morsel = cookie.get("ASTERIA_SESSION")
                if morsel:
                    with SESSIONS_LOCK:
                        SESSIONS.pop(morsel.value, None)
                self.send_json({"ok": True}, 200, {"Set-Cookie": "ASTERIA_SESSION=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
            elif path == "/api/export-target":
                if os.environ.get("DABERIA_ANDROID"):
                    self.send_json({"error": "در نسخه موبایل خروجی‌ها از طریق پنجره انتخاب محل ذخیره گوشی انجام می‌شوند."}, 400)
                    return
                user = self.require_capability("exportData")
                if not user:
                    return
                if not (user.get("root") or user.get("role") == "admin"):
                    self.send_json({"error": "فقط مدیر اصلی می‌تواند مسیر فایل اکسل مرجع را تغییر دهد."}, 403); return
                data = json.loads(body.decode("utf-8"))
                target = validate_master_export_path(data.get("target_path", ""))
                settings = save_master_export_settings(target)
                self.send_json({"ok": True, "target_path": settings["target_path"], "exists": target.is_file()})
            elif path == "/api/export-master.xlsx":
                user = self.require_capability("exportData")
                if not user:
                    return
                if os.environ.get("DABERIA_ANDROID"):
                    export_headers = list(get_headers())
                    if len(export_headers) > 29:
                        export_headers[29] = "ورژن برگه"
                    rows = all_records()
                    payload = make_xlsx(export_headers, [item["row"] for item in rows])
                    self.send_bytes(payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 200,
                                    {"Content-Disposition": 'attachment; filename="DABERIA_Master.xlsx"'})
                else:
                    result = update_master_excel_file()
                    self.send_json(result)
            elif path == "/api/export-matrix.xlsx":
                user = self.require_capability("exportData")
                if not user:
                    return
                data = json.loads(body.decode("utf-8"))
                matrix = data.get("matrix")
                if not isinstance(matrix, list) or not matrix:
                    raise ValueError("داده‌ای برای ساخت فایل اکسل ارسال نشده است.")
                if len(matrix) > 100000 or sum(len(r) if isinstance(r, list) else 1 for r in matrix) > 500000:
                    raise ValueError("حجم گزارش برای خروجی اکسل بیش از حد مجاز است.")
                normalized = [list(row) if isinstance(row, list) else [row] for row in matrix]
                filename = re.sub(r"[^A-Za-z0-9_.-]", "_", str(data.get("filename") or "DABERIA_Report.xlsx"))[:100]
                if not filename.lower().endswith(".xlsx"):
                    filename += ".xlsx"
                sheet_name = str(data.get("sheet_name") or "گزارش")[:31]
                header_row = int(data.get("header_row") or 1)
                payload = make_xlsx_matrix(normalized, sheet_name, header_row)
                self.send_bytes(payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 200,
                                {"Content-Disposition": f'attachment; filename="{filename}"'})
            elif path == "/api/import":
                user = self.require_capability("importExcel")
                if not user:
                    return
                mode = str(query.get("mode", ["sync"])[0] or "sync").strip().lower()
                preview_only = str(query.get("preview", ["0"])[0]) == "1"
                expected_snapshot = str(query.get("snapshot", [""])[0] or "") or None
                if mode == "sync" and not preview_only and not expected_snapshot:
                    self.send_json({"error": "برای همگام‌سازی کامل، ابتدا باید پیش‌نمایش خوانده و تأیید شود؛ درخواست بدون توکن پیش‌نمایش پذیرفته نشد."}, 428)
                    return
                if self.headers.get("Content-Type", "").startswith("application/json"):
                    data = json.loads(body.decode("utf-8"))
                    headers, matrix = data.get("headers") or [], data.get("rows") or []
                    filename = str(data.get("filename") or "dashboard-upload.xlsx")
                    mode = str(data.get("mode") or mode).strip().lower()
                else:
                    headers, matrix, filename = self.parse_upload(body)
                    if not preview_only:
                        safe_name = re.sub(r"[^\w.\-\u0600-\u06FF]", "_", filename)[:120] or "uploaded.xlsx"
                        original = UPLOAD_BACKUP_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{safe_name}"
                        original.write_bytes(self.upload_bytes)

                result = import_matrix(
                    headers, matrix, source=filename, backup=not preview_only,
                    mode=mode, dry_run=preview_only, expected_snapshot=expected_snapshot,
                )
                if not preview_only:
                    schedule_backup("after_import")
                result["filename"] = filename
                self.send_json(result)
            elif path == "/api/records":
                user = self.require_user()
                if not user:
                    self.send_json({"error": "برای ادامه ابتدا وارد سامانه شوید."}, 401); return
                if not user_has(user, "editRecords"):
                    self.send_json({"error": "حساب شما مجوز ثبت یا ویرایش رکوردهای اصلی را ندارد."}, 403); return
                data = json.loads(body.decode("utf-8"))
                row = list(data.get("row") or [])[:39]
                if len(row) < 39:
                    row.extend([None] * (39 - len(row)))
                stamp = now_iso()
                key = row_match_key(row)
                record_id = data.get("id")
                if record_id and make_backup("before_edit") is None:
                    self.send_json({"error": "تهیه نسخه پشتیبان پیش از ویرایش ناموفق بود؛ رکورد تغییر نکرد."}, 500)
                    return
                search_text, request_code_norm = record_search_fields(row)
                with db_connect() as con:
                    if record_id:
                        cur = con.execute("UPDATE records SET row_json=?,match_key=?,updated_at=?,search_text=?,request_code_norm=?,search_meta_version=1 WHERE id=?",
                                          (json.dumps(row, ensure_ascii=False, separators=(",", ":")), key, stamp,
                                           search_text, request_code_norm, int(record_id)))
                        if cur.rowcount == 0:
                            self.send_json({"error": "رکورد موردنظر پیدا نشد."}, 404); return
                        saved_id = int(record_id)
                    else:
                        cur = con.execute("INSERT INTO records(row_json,match_key,created_at,updated_at,search_text,request_code_norm,search_meta_version) VALUES(?,?,?,?,?,?,1)",
                                          (json.dumps(row, ensure_ascii=False, separators=(",", ":")), key, stamp, stamp,
                                           search_text, request_code_norm))
                        saved_id = cur.lastrowid
                # Create a consistent post-save snapshot on the host's local data disk.
                # The common factory share is intentionally not used for full database backups.
                schedule_backup("after_record_save")
                self.send_json({"ok": True, "id": saved_id})
            else:
                self.send_json({"error": "مسیر موردنظر پیدا نشد."}, 404)
        except ImportSnapshotConflict as exc:
            self.send_json({"error": str(exc), "retry_preview": True}, 409)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            logging.exception("POST error at %s", path)
            self.send_json({"error": "خطای داخلی سرور: " + str(exc)}, 500)

    def do_DELETE(self):
        path = urlparse(self.path).path
        if not re.fullmatch(r"/api/records/\d+", path):
            self.send_json({"error": "مسیر موردنظر پیدا نشد."}, 404); return
        user = self.require_user()
        if not user:
            self.send_json({"error": "برای ادامه ابتدا وارد سامانه شوید."}, 401); return
        if not user_has(user, "editRecords"):
            self.send_json({"error": "حساب شما مجوز حذف رکوردهای اصلی را ندارد."}, 403); return
        record_id = int(path.rsplit("/", 1)[1])
        if make_backup("before_delete") is None:
            self.send_json({"error": "تهیه نسخه پشتیبان پیش از حذف ناموفق بود؛ رکورد حذف نشد."}, 500)
            return
        with db_connect() as con:
            cur = con.execute("DELETE FROM records WHERE id=?", (record_id,))
        if cur.rowcount == 0:
            self.send_json({"error": "رکورد موردنظر پیدا نشد."}, 404)
        else:
            schedule_backup("after_record_delete")
            self.send_json({"ok": True, "id": record_id})

    def parse_upload(self, body: bytes):
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            raise ValueError("فایل اکسل به‌درستی ارسال نشده است.")
        msg = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + ctype.encode("ascii", "replace") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
        )
        file_bytes = None
        filename = "uploaded.xlsx"
        for part in msg.iter_parts():
            if part.get_param("name", header="content-disposition") == "file":
                file_bytes = part.get_payload(decode=True)
                filename = part.get_filename() or filename
                break
        if not file_bytes:
            raise ValueError("فایل اکسل انتخاب نشده است.")
        if not filename.lower().endswith(".xlsx"):
            raise ValueError("نسخه فعلی ورود اکسل، فایل .xlsx را می‌پذیرد. فایل .xls را ابتدا در Excel با فرمت .xlsx ذخیره کنید.")
        self.upload_bytes = file_bytes
        headers, rows = read_xlsx(file_bytes)
        return headers, rows, filename

    def serve_splash(self):
        html_path = BASE_DIR / "splash.html"
        if not html_path.exists():
            self.send_json({"error": "صفحه راه‌اندازی DABERIA پیدا نشد."}, 500); return
        self.send_bytes(html_path.read_bytes(), "text/html; charset=utf-8")

    def serve_launcher(self):
        html_path = BASE_DIR / "launch.html"
        if not html_path.exists():
            self.send_json({"error": "صفحه آغاز DABERIA پیدا نشد."}, 500); return
        self.send_bytes(html_path.read_bytes(), "text/html; charset=utf-8")

    def serve_dashboard(self):
        html_path = BASE_DIR / "dashboard.html"
        if not html_path.exists():
            self.send_json({"error": "فایل داشبورد در بسته برنامه پیدا نشد."}, 500); return
        source = html_path.read_text(encoding="utf-8")
        # Data are fetched only after a server-authenticated session; never embed the database in public HTML.
        self.send_bytes(source.encode("utf-8"), "text/html; charset=utf-8")

    def serve_manager(self):
        p = BASE_DIR / "manager.html"
        if not p.exists():
            self.send_json({"error": "صفحه مدیریت اطلاعات پیدا نشد."}, 500); return
        self.send_bytes(p.read_bytes(), "text/html; charset=utf-8")

    def serve_static(self, path: str):
        rel = path[len("/static/"):]
        target = (BASE_DIR / "static" / rel).resolve()
        static_root = (BASE_DIR / "static").resolve()
        if static_root not in target.parents or not target.is_file():
            self.send_json({"error": "فایل پیدا نشد."}, 404); return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_cached_file(target, ctype, max_age=86400)


def main():
    parser = argparse.ArgumentParser(description="DABERIA Personal HTML Edition - local computer only")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    host = "127.0.0.1"  # Deliberately loopback-only; this edition never accepts LAN clients.
    init_db()
    cleanup_interrupted_backup_temps()
    schedule_backup("server_startup")
    logging.info("Startup database backup queued for background execution")
    httpd = ThreadingHTTPServer((host, args.port), Handler)
    print("=" * 68)
    print("DABERIA — نسخه شخصی سامانه هوشمند نگهداری و قابلیت اطمینان")
    print("حالت اجرا: فقط همین کامپیوتر (بدون اتصال شبکه و بدون کلاینت همکاران)")
    print(f"آدرس: http://127.0.0.1:{args.port}/splash")
    print(f"محل پایگاه داده: {DATA_DIR}")
    print(f"تعداد رکوردهای اولیه/فعلی: {record_count()}")
    print(f"پشتیبان‌های خودکار: {BACKUP_DIR}")
    print("برای توقف برنامه، Ctrl+C را بزنید.")
    print("=" * 68)
    logging.info("DABERIA Personal server starting host=%s port=%s data=%s", host, args.port, DATA_DIR)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nDABERIA متوقف شد.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
