"""Exercise the built workstation against isolated, loopback-only annual snapshots."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from threading import Thread
from time import monotonic, sleep

import uvicorn


ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="cfie-browser-") as cache, socket.socket() as listener:
        for key in ("SEC_USER_AGENT", "CFI_BROWSER_DYNAMIC_DATA", "CFI_BROWSER_PUBLIC", "CFI_BROWSER_LOCAL_TLS"):
            os.environ.pop(key, None)
        os.environ.update(CFI_CACHE_DIR=cache, CFI_PUBLIC="0", CFI_ALLOW_SNAPSHOTS="1", CFI_PREFER_SNAPSHOTS="0",
                          CFI_ALLOW_CAPTURES="0", CFI_MAX_PEERS="8", VITE_API_BASE_URL="")
        listener.bind(("127.0.0.1", 0))
        os.environ["CFI_API_ORIGIN"] = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config("backend.workstation:app", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 60
            while not server.started:
                if not thread.is_alive() or monotonic() >= deadline:
                    raise RuntimeError("Offline API did not start")
                sleep(0.05)
            subprocess.run(["node", "check-browser.mjs"], cwd=ROOT / "frontend", check=True)
        finally:
            server.should_exit = True
            thread.join(timeout=15)


if __name__ == "__main__":
    main()
