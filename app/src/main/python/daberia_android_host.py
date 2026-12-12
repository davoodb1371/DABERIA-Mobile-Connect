"""Android bridge for the DABERIA Personal loopback service (Chaquopy)."""
from __future__ import annotations

import importlib
import os
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

_BUNDLE_VERSION = "daberia-personal-2.2.8-android-1"
_lock = threading.RLock()
_server = None
_thread = None
_server_module = None


def _install_bundle(bundle_zip: str, server_root: Path) -> Path:
    web_root = server_root / "web"
    marker = web_root / ".daberia-asset-version"
    if marker.is_file() and marker.read_text(encoding="ascii").strip() == _BUNDLE_VERSION:
        return web_root

    temp_root = server_root / ("web.tmp." + str(os.getpid()))
    if temp_root.exists():
        shutil.rmtree(temp_root, ignore_errors=True)
    temp_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(bundle_zip, "r") as archive:
        for entry in archive.infolist():
            name = PurePosixPath(entry.filename)
            if name.is_absolute() or ".." in name.parts:
                raise RuntimeError("The bundled server archive contains an unsafe path.")
        archive.extractall(temp_root)

    required = (
        "asteria_server.py", "ASTERIA_initial_data.json", "dashboard.html",
        "manager.html", "launch.html", "splash.html", "static/daberia-exit.js",
    )
    for relative in required:
        if not (temp_root / relative).is_file():
            shutil.rmtree(temp_root, ignore_errors=True)
            raise RuntimeError("A required DABERIA server asset is missing: " + relative)

    (temp_root / ".daberia-asset-version").write_text(_BUNDLE_VERSION, encoding="ascii")
    previous = server_root / "web.previous"
    if previous.exists():
        shutil.rmtree(previous, ignore_errors=True)
    if web_root.exists():
        os.replace(web_root, previous)
    try:
        os.replace(temp_root, web_root)
    except Exception:
        if previous.exists() and not web_root.exists():
            os.replace(previous, web_root)
        raise
    shutil.rmtree(previous, ignore_errors=True)
    return web_root


def start_local_server(bundle_zip: str, server_root: str, data_root: str, support_root: str) -> int:
    """Start a private, loopback-only DABERIA server and return its ephemeral port."""
    global _server, _thread, _server_module
    with _lock:
        if _server is not None and _thread is not None and _thread.is_alive():
            return int(_server.server_port)

        root = Path(server_root).expanduser().resolve()
        data = Path(data_root).expanduser().resolve()
        support = Path(support_root).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        data.mkdir(parents=True, exist_ok=True)
        support.mkdir(parents=True, exist_ok=True)
        web_root = _install_bundle(bundle_zip, root)

        os.environ["ASTERIA_BASE_DIR"] = str(web_root)
        os.environ["ASTERIA_DATA_DIR"] = str(data)
        os.environ["ASTERIA_SUPPORT_DIR"] = str(support)
        if str(web_root) not in sys.path:
            sys.path.insert(0, str(web_root))

        if "asteria_server" in sys.modules:
            _server_module = importlib.reload(sys.modules["asteria_server"])
        else:
            _server_module = importlib.import_module("asteria_server")

        _server = _server_module.create_http_server("127.0.0.1", 0)
        _thread = threading.Thread(
            target=_server.serve_forever,
            kwargs={"poll_interval": 0.5},
            name="DABERIA-Android-Personal-Server",
            daemon=True,
        )
        _thread.start()
        port = int(_server.server_port)

    deadline = time.monotonic() + 8.0
    health_url = f"http://127.0.0.1:{port}/healthz"
    last_error = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as response:
                if response.status != 200:
                    raise RuntimeError("The personal server health response is invalid.")
                return port
        except Exception as exc:
            last_error = exc
            time.sleep(0.15)

    stop_local_server()
    raise RuntimeError("The personal server did not start: " + str(last_error or "startup timed out"))


def stop_local_server() -> bool:
    """Stop the local server cleanly. The SQLite database remains in app-private storage."""
    global _server, _thread
    with _lock:
        server, thread = _server, _thread
        _server = None
        _thread = None
    if server is None:
        return True
    try:
        if thread is not None and thread.is_alive():
            server.shutdown()
        server.server_close()
        if thread is not None:
            thread.join(timeout=8.0)
        return thread is None or not thread.is_alive()
    except Exception:
        return False


def is_local_server_running() -> bool:
    with _lock:
        return _server is not None and _thread is not None and _thread.is_alive()
