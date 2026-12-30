"""Run an upstream loader inside a disposable HOME, never a production Hub."""

import os
import secrets
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import continuity
import dock_registry
import hub


def exercise(command):
    magpie = command[0] == "magpie"
    key = command[0] if command[0] in ("magpie", "orca") else "paseo"
    with (
        tempfile.TemporaryDirectory(dir="/private/tmp" if magpie else None) as tmp,
        hub.ThreadingHTTPServer(("127.0.0.1", 0), hub.UI) as server,
    ):
        home = Path(tmp)
        server.authority = "127.0.0.1:" + str(server.server_port)
        server.key = secrets.token_bytes(32)
        os.environ.update(
            HOME=tmp,
            XDG_CONFIG_HOME=tmp,
            XDG_DATA_HOME=tmp,
            XDG_CACHE_HOME=tmp,
            DOCK_HOME=tmp,
            DOCK_OPERATOR_ADMIN="yes",
            DOCK_REPO="demo/fixture",
            DOCK_BRIDGE_TEST_PORT=str(server.server_port),
            DOCK_AGENT="offline",
        )
        with hub.ledger() as db:
            cid = continuity.create(db, "fixture", "a" * 32)
            dock_registry.bind(db, key, "demo/fixture", "c" * 40, cid)
            peer = dock_registry.registry(db)

        def activate(port=None):
            if port:
                os.environ["DOCK_API_BASE"] = f"http://127.0.0.1:{port}/v1"
            for i, action in enumerate(["probe", "apply"]):
                with hub.ledger() as db:
                    result = dock_registry.manage(
                        db,
                        dict(
                            action=action,
                            id=key,
                            peer=peer,
                            revision=i,
                            workspace="demo/fixture",
                            port=port,
                        ),
                    )
                    assert result["status"].startswith(("本機授權有效", "已套用")), (
                        result["status"]
                    )

        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            if magpie:
                import shutil

                import magpie as driver

                plugin = home / "plugin"
                shutil.copytree(command[2], plugin)
                driver.exercise(command[1], plugin, activate)
            else:
                activate()
                subprocess.run(
                    command[1:] if key == "orca" else command, timeout=100, check=True
                )
            with hub.ledger() as db:
                assert [
                    tuple(row) for row in db.execute("SELECT state,receipt FROM jobs")
                ] == [("DRAFT", None)]
        finally:
            server.shutdown()


if __name__ == "__main__":
    exercise(sys.argv[1:])
