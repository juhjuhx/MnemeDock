"""Exercise the integration management UI against disposable local endpoints."""

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """
import hub,continuity
with hub.ledger() as db:
    continuity.create(db, 'integration fixture', 'f'*32)
hub.serve()
"""


class MCP(BaseHTTPRequestHandler):
    calls = []

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append((request["method"], self.headers.get("Mcp-Session-Id")))
        if "id" not in request:
            self.send_response(202)
            self.end_headers()
            return
        result = (
            {"protocolVersion": "2025-03-26"}
            if request["method"] == "initialize"
            else {"tools": [{"name": "dock_capabilities"}]}
        )
        data = json.dumps(
            {"jsonrpc": "2.0", "id": request["id"], "result": result}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Mcp-Session-Id", "browser-session")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
with (
    tempfile.TemporaryDirectory(dir="/private/tmp") as tmp,
    ThreadingHTTPServer(("127.0.0.1", 0), MCP) as mcp,
    sync_playwright() as pw,
):
    MCP.calls = []
    mcp_thread = threading.Thread(target=mcp.serve_forever, daemon=True)
    mcp_thread.start()
    env = dict(
        os.environ,
        HOME=tmp,
        DOCK_HOME=tmp,
        DOCK_TEST_PORT="0",
        DOCK_OPERATOR_ADMIN="yes",
        DOCK_REPO="example/demo",
        DOCK_API_BASE="http://127.0.0.1:1/v1",
    )
    hub = subprocess.Popen(
        [sys.executable, "-B", "-c", PROGRAM],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url, _, token = hub.stdout.readline().split()
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        for width in [1440, 390]:
            page = browser.new_page(
                viewport={"width": width, "height": 850}, has_touch=width == 390
            )
            page.set_default_timeout(5000)
            page.on("dialog", lambda d: d.accept())
            page.goto(url)
            page.fill("#key", token)
            page.click("#resume")
            page.wait_for_function("() => !busy && !!host")
            page.locator("#connections" if width > 500 else "#mobileLink").click()
            page.get_by_role("button", name="擴充介面").press("Enter")
            expect(page.get_by_text("尚無自訂介面。")).to_be_visible()
            page.get_by_label("介面名稱", exact=True).fill("fixture")
            page.get_by_label("本機 MCP 埠", exact=True).fill(str(mcp.server_port))

            def activate(button):
                if width == 390:
                    button.tap()
                else:
                    button.press("Enter")

            activate(page.get_by_role("button", name="新增介面"))
            card = page.locator(".plugin-grid article").filter(has_text="fixture")
            expect(card).to_contain_text("尚未探測")
            page.screenshot(
                path=str(out / f"ports-before-{width}.png"), mask=[page.locator("#key")]
            )
            before = len(MCP.calls)
            activate(page.get_by_role("button", name="探測工具清單"))
            expect(card).to_contain_text("dock_capabilities")
            assert [x[0] for x in MCP.calls[before:]] == [
                "initialize",
                "notifications/initialized",
                "tools/list",
            ]
            activate(page.get_by_role("button", name="停用"))
            expect(card).to_contain_text("停用")
            assert len(MCP.calls) == before + 3
            activate(page.get_by_role("button", name="啟用"))
            page.reload()
            page.fill("#key", token)
            page.click("#resume")
            page.wait_for_function("() => !busy && !!host")
            page.locator("#connections" if width > 500 else "#mobileLink").click()
            page.get_by_role("button", name="擴充介面").press("Enter")
            card = page.locator(".plugin-grid article").filter(has_text="fixture")
            expect(card).to_contain_text("啟用")
            page.screenshot(
                path=str(out / f"ports-after-{width}.png"), mask=[page.locator("#key")]
            )
            activate(page.get_by_role("button", name="移除"))
            expect(page.get_by_text("尚無自訂介面。")).to_be_visible()
            assert len(MCP.calls) == before + 3
            page.close()
            print(width, "PASS")
        browser.close()
    finally:
        mcp.shutdown()
        mcp_thread.join(timeout=3)
        hub.terminate()
        hub.wait(timeout=6)
