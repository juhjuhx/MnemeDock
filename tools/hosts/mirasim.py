import hashlib
import json
import os
import signal
import socket
import subprocess as sp
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

archive, plugin = map(Path, sys.argv[1:])
pin = json.loads(
    (Path(__file__).resolve().parents[2] / "integrations/mirasim/pin.json").read_text()
)
if hashlib.file_digest(archive.open("rb"), "sha256").hexdigest() != pin["darwin-arm64"]:
    raise ValueError("archive mismatch")
with tempfile.TemporaryDirectory(dir="/private/tmp") as td:
    root = Path(td)
    with tarfile.open(archive) as a:
        a.extract("mirasim", root, filter="data")
    with zipfile.ZipFile(plugin) as z:
        z.extractall(root / "plugin")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    profile = f'(version 1)(allow default)(deny network*)(allow network-bind network-inbound (local ip "localhost:{port}"))(allow network-outbound (remote ip "localhost:{port}"))(deny file-read* file-write* (subpath "/Users"))'
    args = ["sandbox-exec", "-p", profile, str(root / "mirasim")]
    env = dict(HOME=td, MIRASIM_HOME=td + "/state", PATH="/usr/bin:/bin", TMPDIR=td)

    def cli(name, *data):
        r = sp.run(
            [*args, "ui-cli", "--port", port, *data],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=18,
        )
        print(name, r.returncode, flush=True)
        r.check_returncode()
        if name == "health":
            result = json.loads(r.stdout)
            assert result["status"] == "ready" and all(
                "dock_" + n in result["detail"]
                for n in (
                    "capabilities",
                    "submit_draft",
                    "list_jobs",
                    "inspect_job",
                    "get_receipt",
                )
            )
        return r

    with sp.Popen(
        [*args, "serve", "--port", port],
        env=env,
        cwd=root,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
        start_new_session=True,
    ) as p:
        try:
            for i in range(45):
                if p.poll() != None:
                    raise ValueError("serve exit " + str(p.returncode))
                try:
                    socket.create_connection(("127.0.0.1", int(port)), 0.2).close()
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError
            opts = ["--name", "mnemedock", "--scope", "workspace", "--cwd", td]
            cli(
                "add",
                "mcp",
                "add",
                *opts,
                "--command",
                sys.executable,
                "--arg=-I",
                "--arg",
                td + "/plugin/dock_bridge.py",
            )
            cli("health", "mcp", "health", *opts)
            cli("remove", "mcp", "remove", *opts)
        finally:
            if p.poll() == None:
                os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(5)
            except sp.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
