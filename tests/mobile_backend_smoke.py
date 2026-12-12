from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import time
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIR = ROOT / "app" / "src" / "main" / "python"
SITE_DIR = ROOT / "app" / "src" / "main" / "assets" / "daberia_site"
sys.path.insert(0, str(PYTHON_DIR))

DATA_DIR = Path(tempfile.mkdtemp(prefix="daberia-android-smoke-"))
PORT = 18976

import daberia_mobile

result = daberia_mobile.start_server(str(SITE_DIR), str(DATA_DIR), PORT)
assert result["ok"] is True


def get(path: str) -> bytes:
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=15) as response:
        assert response.status == 200
        return response.read()


health = json.loads(get("/_mobile_health").decode("utf-8"))
assert health["ok"] is True and health["records"] == 0
assert b"DABERIA" in get("/dashboard")
assert b"DABERIA" in get("/manage")
assert len(get("/plotly.min.js")) > 1_000_000
assert b"DABERIA" in get("/static/daberia-exit.js")

app = importlib.import_module("asteria_server")
headers = app.get_headers()
assert len(headers) == 39, len(headers)
row = [""] * 39
row[0] = "1405/01/01"
row[2] = "EM"
row[3] = "CI-SMOKE-001"
row[4] = "1"
row[5] = "1"
row[6] = "1405"
row[9] = "تجهیز آزمایشی"
row[11] = "توقف آزمایشی"
row[22] = "15"
row[23] = "25"
row[28] = "تعمیر شد"
row[37] = "منطبق"
imported = app.import_matrix(headers, [row], source="android_ci_smoke", backup=False, mode="merge")
assert imported["total_records"] == 1
assert app.record_count() == 1

workbook = app.make_xlsx(headers, [row])
with zipfile.ZipFile(BytesIO(workbook), "r") as archive:
    assert archive.testzip() is None
    assert "xl/workbook.xml" in archive.namelist()

print("DABERIA Android local backend smoke test passed:", {
    "columns": len(headers),
    "records_after_import": app.record_count(),
    "dashboard_bytes": len(get("/dashboard")),
    "plotly_bytes": len(get("/plotly.min.js")),
    "xlsx_bytes": len(workbook),
})

# Stop the smoke-test server cleanly.
daberia_mobile.stop_server()
