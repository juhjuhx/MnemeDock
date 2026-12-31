"""Isolated Library tools/call on macOS, no access to the user's network or files."""

import http.client
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path


def request(port, method, params):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=12)
    try:
        c.request(
            "POST",
            "/mcp/magpie/hub",
            json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)),
            {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        response = c.getresponse()
        assert response.status == 200, response.status
        raw = response.read(200000)
        if raw.startswith(b"event:") or raw.startswith(b"data:"):
            raw = next(x[5:] for x in raw.splitlines() if x.startswith(b"data:"))
        reply = json.loads(raw)
        assert "result" in reply, reply.get("error", {}).get("code")
        return reply["result"]
    finally:
        c.close()


def exercise(cli, plugin, activate):
    assert sys.platform == "darwin"
    home = Path(os.environ["HOME"])
    assert home.resolve().is_relative_to("/private/tmp")
    hub = int(os.environ["DOCK_BRIDGE_TEST_PORT"])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    profile = f"""(version 1)(allow default)(deny network*)
    (deny file-read* file-write* (subpath "/Users"))
    (allow network-bind network-inbound (local ip "localhost:{port}"))
    (allow network-outbound (remote ip "localhost:{hub}") (remote ip "localhost:{port}"))"""
    cmd = ["sandbox-exec", "-p", profile, cli]
    env = dict(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        PATH="/usr/bin:/bin",
        MAGPIE_ADDR=f"127.0.0.1:{port}",
        TMPDIR=str(home),
    )

    def library(*args):
        subprocess.run(
            [*cmd, "library", "mcp", *args],
            env=env,
            cwd=home,
            check=True,
            timeout=10,
            stdout=subprocess.DEVNULL,
        )

    library(
        "add",
        "mnemedock",
        sys.executable,
        "-I",
        str(plugin / "dock_bridge.py"),
        "agents=none",
        "env=DOCK_HOME=" + str(home),
        "env=DOCK_BRIDGE_TEST_PORT=" + str(hub),
        "--local",
    )
    library("router", "on")
    with subprocess.Popen(
        [*cmd, "serve"],
        cwd=home,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as p:
        try:
            for _ in range(50):
                assert p.poll() is None
                try:
                    result = request(port, "tools/list", {})
                    break
                except ConnectionRefusedError:
                    time.sleep(0.15)
            else:
                raise TimeoutError
            activate(int(port))
            names = [x["name"] for x in result["tools"]]
            print(
                "discovered", len(names), [n for n in names if "dock" in n], flush=True
            )

            def call(suffix, **kwargs):
                (name,) = [n for n in names if n.endswith("dock_" + suffix)]
                result = request(port, "tools/call", dict(name=name, arguments=kwargs))
                assert not result.get("isError")
                return json.loads(result["content"][0]["text"])

            assert call("capabilities")["version"] == 1
            job = call("submit_draft", goal="fixture", operation=secrets.token_hex(16))
            assert call("get_receipt", id=job["id"])["phase"] == "DRAFT"
            print("Library tools/call PASS")
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
            library("rm", "mnemedock")
