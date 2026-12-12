from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "app/src/main/assets/daberia_site"
DASHBOARD = (SITE / "dashboard.html").read_text(encoding="utf-8")
MANAGER = (SITE / "manager.html").read_text(encoding="utf-8")
SERVER = (ROOT / "app/src/main/python/asteria_server.py").read_text(encoding="utf-8")
MOBILE = (ROOT / "app/src/main/python/daberia_mobile.py").read_text(encoding="utf-8")
SEED = json.loads((SITE / "ASTERIA_initial_data.json").read_text(encoding="utf-8"))

# The mobile dashboard must retain the Windows edition's full page registry.
match = re.search(r"const\s+PAGE_TARGETS\s*=\s*\{(.*?)\};", DASHBOARD, re.S)
assert match, "Windows management page registry is missing"
page_targets = re.findall(r"\b([A-Za-z][A-Za-z0-9_]*)\s*:\s*'([^']+)'", match.group(1))
assert len(page_targets) >= 20, len(page_targets)
missing = [target for _, target in page_targets if not re.search(rf"\bid=[\"']{re.escape(target)}[\"']", DASHBOARD)]
assert not missing, f"Dashboard sections missing: {missing}"

# Confirm both main Windows surfaces and local chart assets are included.
assert 'href="/manage"' in DASHBOARD
assert 'id="excelFile"' in MANAGER
assert (SITE / "plotly.min.js").is_file() and (SITE / "static/daberia-exit.js").is_file()
assert 'local.src = "/plotly.min.js"' in DASHBOARD

# Confirm the offline backend retains the import, edit, export, and management API routes.
for route in ('/api/import', '/api/records', '/api/dashboard-data', '/api/export-matrix.xlsx', '/api/export-master.xlsx', '/api/access'):
    assert route in SERVER, f"Missing backend feature route: {route}"
assert 'ThreadingHTTPServer(("127.0.0.1", int(port)), app.Handler)' in MOBILE
assert 'ThreadingHTTPServer(("0.0.0.0"' not in MOBILE

# A clean mobile install must not contain fabricated demo events.
assert 'مهندس داود باقری' in DASHBOARD
assert any(key == "developer" and target == "developer-credit-section" for key, target in page_targets)
assert not re.search(r"آستریا|آستريا|استریا", DASHBOARD), "Old Asteria attribution remains visible"
assert len(SEED.get("headers", [])) == 39
assert SEED.get("rows") == [], "A clean mobile install must start without sample maintenance records"

print({"windows_dashboard_sections": len(page_targets), "master_columns": len(SEED["headers"]), "manager_page": True, "offline_plotly": True})
