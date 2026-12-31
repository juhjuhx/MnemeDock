#!/usr/bin/env python3
"""Exercise the Hub + DHC Bridge UI with disposable SQLite and loopback doubles.

Requires Playwright and a Chromium browser. Never contacts a real DHC, model,
executor, or external network service. The synthetic owner token is temporary.
"""

from __future__ import annotations

import argparse
import atexit
import http.server
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


SYNTHETIC_TOKEN = "synthetic-dhc-owner-token-for-browser-test"


class DHCState:
    def __init__(self):
        self.calls = []
        self.operations = {}
        self.dispatches = set()
        self.lock = threading.Lock()


class DHCHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, value):
        raw = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path != "/api/v1/health":
            return self._send(404, {"error": "not found"})
        return self._send(200, {"status": "ok", "version": "synthetic-dhc-1", "schema_version": 1})

    def do_POST(self):
        if (self.headers.get("Host") != "127.0.0.1:%d" % self.server.server_port
                or self.headers.get("Origin") != "http://127.0.0.1:%d" % self.server.server_port
                or self.headers.get("Authorization") != "Bearer " + SYNTHETIC_TOKEN):
            return self._send(403, {"error": {"code": "AUTH_REQUIRED"}})
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "bad json"})
        method = self.path.rsplit("/", 1)[-1]
        with self.server.state.lock:
            self.server.state.calls.append(method)
            if method == "capabilities":
                return self._send(200, {"version": 1, "methods": ["draft", "dispatch", "status", "receipt", "cancel"]})
            operation_id = payload.get("operation_id")
            correlation_id = payload.get("correlation_id")
            if not isinstance(operation_id, str) or not isinstance(correlation_id, str):
                return self._send(400, {"error": {"code": "INVALID_ID"}})
            job_id = self.server.state.operations.get(operation_id)
            if method == "draft":
                if job_id is None:
                    job_id = "synthetic-dhc-job-" + str(len(self.server.state.operations) + 1)
                    self.server.state.operations[operation_id] = job_id
                return self._send(200, {"dhc_job_id": job_id, "state": "DRAFT"})
            job_id = payload.get("dhc_job_id") or job_id
            if not job_id or self.server.state.operations.get(operation_id) != job_id:
                return self._send(409, {"error": {"code": "JOB_MISMATCH"}})
            if method == "dispatch":
                if not isinstance(payload.get("approval_ref"), str) or not payload["approval_ref"].startswith("mnemedock:"):
                    return self._send(403, {"error": {"code": "APPROVAL_REQUIRED"}})
                self.server.state.dispatches.add(operation_id)
                return self._send(200, {"dhc_job_id": job_id, "state": "ACCEPTED"})
            if method == "status":
                state = "COMPLETED" if operation_id in self.server.state.dispatches else "DRAFT"
                return self._send(200, {"dhc_job_id": job_id, "state": state})
            if method == "receipt":
                return self._send(200, {"dhc_job_id": job_id, "state": "COMPLETED",
                                        "result": {"summary": "Synthetic read-only receipt"},
                                        "evidence": ["fixture://README.md"]})
            if method == "cancel":
                return self._send(200, {"dhc_job_id": job_id, "state": "CANCELLED"})
            return self._send(404, {"error": "not found"})


def _api(base, token, op, **payload):
    request = urllib.request.Request(
        base + "/api",
        json.dumps({"op": op, **payload}).encode("utf-8"),
        {"Origin": base, "Authorization": token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.load(response)


def _wait_hub(proc):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        ready, _, _ = select.select([proc.stdout], [], [], 0.25)
        if ready:
            line = proc.stdout.readline()
            parts = line.strip().split()
            if len(parts) == 3 and parts[0].startswith("http://") and parts[1] == "Login:":
                return parts[0].rstrip("/"), parts[2]
            if not line and proc.poll() is not None:
                break
    raise RuntimeError("isolated Hub did not start")


def _browser_path():
    configured = os.getenv("CHROMIUM")
    if configured and Path(configured).is_file():
        return configured
    candidate = Path.home() / "Library/Caches/ms-playwright/chromium-1248/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
    return str(candidate) if candidate.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="optional directory for synthetic screenshots")
    args = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
        import continuity
        import hub
    except ImportError as exc:
        raise SystemExit("Playwright is required for this browser acceptance.") from exc

    state = DHCState()
    dhc = http.server.ThreadingHTTPServer(("127.0.0.1", 0), DHCHandler)
    dhc.state = state
    dhc_thread = threading.Thread(target=dhc.serve_forever, daemon=True)
    dhc_thread.start()

    def close_dhc():
        if dhc_thread.is_alive():
            dhc.shutdown()
        dhc.server_close()
        dhc_thread.join(timeout=4)

    atexit.register(close_dhc)
    process = None
    with tempfile.TemporaryDirectory(prefix="mnemedock-dhc-ui-") as scratch:
        temp = Path(scratch)
        home = temp / "home"
        hub_home = temp / "hub-data"
        dhc_home = temp / "dhc-data"
        for path in (home, hub_home, dhc_home):
            path.mkdir(mode=0o700, parents=True)
        token_path = dhc_home / "owner.token"
        token_path.write_text(SYNTHETIC_TOKEN)
        token_path.chmod(0o600)
        env = dict(os.environ)
        env.update(
            HOME=str(home),
            DOCK_HOME=str(hub_home),
            DOCK_TEST_PORT="0",
            DOCK_DHC_PORT=str(dhc.server_port),
            DOCK_DHC_DATA_DIR=str(dhc_home),
            DOCK_OPERATOR_ADMIN="yes",
            PYTHONUNBUFFERED="1",
        )
        process = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "hub.py")],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            base, login = _wait_hub(process)
            with patch_environment(env):
                with hub.ledger() as db:
                    cid = "a" * 32
                    continuity.create(db, "DHC synthetic acceptance", cid)
                    item = {
                        "repo": "synthetic/demo",
                        "base": "c" * 40,
                        "goal": "Read README.md and list three todos with their source headings.",
                        "worker": "opencode",
                        "mode": "local patch only",
                        "revision": 1,
                        "conversation": cid,
                        "operation": "b" * 32,
                    }
                    job = hub._insert_draft(db, item)
            identity = _api(base, login, "identity")
            host = identity["host"]
            job_id = job["id"]

            with sync_playwright() as playwright:
                launch = {"headless": True}
                browser_path = _browser_path()
                if browser_path:
                    launch["executable_path"] = browser_path
                browser = playwright.chromium.launch(**launch)
                context = browser.new_context(viewport={"width": 1280, "height": 900})
                page = context.new_page()
                page.on("dialog", lambda dialog: dialog.accept())
                page.goto(base, wait_until="load")
                page.evaluate("([host,cid]) => sessionStorage.setItem('dock:'+host,cid)", [host, cid])
                page.get_by_label("登入碼").fill(login)
                page.get_by_role("button", name="載入對話").click()
                page.locator("#state.live").wait_for(state="attached", timeout=8000)
                if "已連線" not in page.locator("#state").text_content():
                    raise AssertionError("isolated Hub login did not connect")
                page.evaluate("window.openOperator('connections')")
                page.get_by_role("button", name="DHC Bridge", exact=True).click()
                page.get_by_text("僅健康檢查，Bridge 尚未連通", exact=False).wait_for(timeout=8000)
                if state.dispatches:
                    raise AssertionError("DHC dispatch occurred before approval")
                page.get_by_role("button", name="啟用 DHC Bridge", exact=True).click()
                page.get_by_text("Bridge v1 已連通", exact=False).wait_for(timeout=8000)
                page.get_by_label("選擇要建立 DHC 草稿的 MnemeDock 工單").select_option(job_id)
                page.get_by_role("button", name="建立 DHC 草稿", exact=True).click()
                page.get_by_text("DHC 工單 · synthetic-dhc-job-1", exact=False).wait_for(timeout=8000)
                if state.dispatches:
                    raise AssertionError("DHC dispatch occurred during draft creation")
                if args.output:
                    args.output.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(args.output / "dhc-bridge-draft.png"), full_page=True)

                request_work = _api(base, login, "request_work", job_id=job_id)
                if request_work.get("state") != "REQUESTED":
                    raise AssertionError("synthetic job did not enter REQUESTED")

                # The administrator's explicit browser confirmation creates a
                # DHC-specific approval in the existing MnemeDock gate.
                page.get_by_role("button", name="重新查詢 DHC 狀態", exact=True).click()
                page.get_by_role("button", name="Hub 管理員批准並送交 DHC", exact=True).wait_for(timeout=8000)
                if args.output:
                    page.screenshot(path=str(args.output / "dhc-bridge-awaiting-admin-confirmation.png"), full_page=True)
                page.get_by_role("button", name="Hub 管理員批准並送交 DHC", exact=True).click()
                page.get_by_text("狀態 · 已接收", exact=False).wait_for(timeout=8000)
                if state.calls.count("draft") != 1 or state.calls.count("dispatch") != 1:
                    raise AssertionError("expected one synthetic DHC draft and one dispatch call")
                page.get_by_role("button", name="查詢工單狀態", exact=True).click()
                page.get_by_role("button", name="讀取執行回執", exact=True).wait_for(timeout=8000)
                page.get_by_role("button", name="讀取執行回執", exact=True).click()
                page.get_by_text("Synthetic read-only receipt", exact=False).wait_for(timeout=8000)
                if state.calls.count("receipt") != 1:
                    raise AssertionError("synthetic receipt was not read exactly once")
                if args.output:
                    args.output.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(args.output / "dhc-bridge-desktop.png"), full_page=True)
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)
                dimensions = page.evaluate("({width:innerWidth,scroll:document.documentElement.scrollWidth})")
                if dimensions["scroll"] > dimensions["width"] + 2:
                    raise AssertionError("narrow viewport horizontal overflow")
                if args.output:
                    page.screenshot(path=str(args.output / "dhc-bridge-narrow.png"), full_page=True)

                # Refresh and re-open the same job. The UI only reads the stored
                # receipt and must not dispatch a second time.
                page.reload(wait_until="load")
                page.get_by_label("登入碼").fill(login)
                page.get_by_role("button", name="載入對話").click()
                page.locator("#state.live").wait_for(state="attached", timeout=8000)
                if "已連線" not in page.locator("#state").text_content():
                    raise AssertionError("Hub login did not restore after reload")
                page.evaluate("window.openOperator('connections')")
                page.get_by_role("button", name="DHC Bridge", exact=True).click()
                page.get_by_text("Synthetic read-only receipt", exact=False).wait_for(timeout=8000)
                if state.calls.count("dispatch") != 1:
                    raise AssertionError("reload repeated synthetic DHC dispatch")
                browser.close()
        finally:
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=4)
            if process and process.stderr:
                process.stderr.close()
        close_dhc()
        atexit.unregister(close_dhc)
    print("DHC browser acceptance PASS · synthetic draft=%d dispatch=%d receipt=%d · reload extra dispatch=0" %
          (state.calls.count("draft"), state.calls.count("dispatch"), state.calls.count("receipt")))


class patch_environment:
    """Small context manager to set only this synthetic Hub's environment."""
    def __init__(self, values):
        self.values = values
        self.previous = {}

    def __enter__(self):
        for key in ("HOME", "DOCK_HOME", "DOCK_TEST_PORT", "DOCK_DHC_PORT", "DOCK_DHC_DATA_DIR", "DOCK_OPERATOR_ADMIN"):
            self.previous[key] = os.environ.get(key)
            os.environ[key] = self.values[key]
        return self

    def __exit__(self, exc_type, exc, tb):
        for key, value in self.previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


if __name__ == "__main__":
    main()
