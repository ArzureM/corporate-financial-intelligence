"""Measure warm offline API requests with three rounds of five HTTP clients."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import local
from time import perf_counter, sleep

import requests

ROUTES = {
    "overview": "/api/company/AAPL/overview",
    "income": "/api/company/AAPL/financials?section=income&years=10",
    "benchmark": "/api/benchmark?years=10",
}
ROOT = Path(__file__).resolve().parents[1]
CLIENT = local()


def measure_memory(pid):
    if sys.platform == "win32":
        command = ["powershell.exe", "-NoProfile", "-Command",
                   f"Get-Process -Id {pid} | Select-Object WorkingSet64,PeakWorkingSet64 | ConvertTo-Json -Compress"]
        memory = json.loads(subprocess.check_output(command))
        return {key: round(memory[field] / 2**20, 2) for key, field in
                (("rss_mib", "WorkingSet64"), ("peak_rss_mib", "PeakWorkingSet64"))}
    proc = Path(f"/proc/{pid}/status")
    if proc.exists():
        values = dict(line.split(":", 1) for line in proc.read_text().splitlines() if ":" in line)
        return {key: round(int(values[field].split()[0]) / 1024, 2) for key, field in
                (("rss_mib", "VmRSS"), ("peak_rss_mib", "VmHWM"))}
    return {}


def request(url, body=None):
    if not hasattr(CLIENT, "session"):
        CLIENT.session = requests.Session()
        CLIENT.session.trust_env = False
    start = perf_counter()
    try:
        response = (CLIENT.session.post(url, json=body, timeout=20) if body is not None
                    else CLIENT.session.get(url, timeout=20))
        status = response.status_code
        if body is not None and status == 200 and not response.json().get("dcf"):
            status = "unavailable"
    except requests.RequestException as error:
        status = type(error).__name__
    return 1000 * (perf_counter() - start), str(status)


def benchmark(base, pid, repetitions, valuation=False):
    routes = {"valuation": "/api/company/AAPL/valuation"} if valuation else ROUTES
    body = None
    if valuation:
        body = json.loads((ROOT / "tests/fixtures/phase2b-valuations.json").read_text())["AAPL"]["request"]
        body["grid"].update(wacc_steps=5, terminal_steps=5)
    with ThreadPoolExecutor(5) as pool:
        for round_number in range(1, repetitions + 1):
            for route, path in routes.items():
                url = base + path
                list(pool.map(request, [url] * 10, [body] * 10))
                start = perf_counter()
                results = list(pool.map(request, [url] * 100, [body] * 100))
                elapsed = perf_counter() - start
                latencies, statuses = zip(*results, strict=True)
                percentiles = statistics.quantiles(latencies, n=100, method="inclusive")
                yield {
                    "round": round_number, "route": route,
                    "p50_ms": round(statistics.median(latencies), 2),
                    "p95_ms": round(percentiles[94], 2), "p99_ms": round(percentiles[98], 2),
                    "requests_per_second": round(100 / elapsed, 2),
                    "statuses": {status: statuses.count(status) for status in sorted(set(statuses))},
                    **measure_memory(pid),
                }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--valuation", action="store_true", help="Measure only valuation, using an isolated worker.")
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    with TemporaryDirectory(prefix="cfie-benchmark-") as cache, socket.socket() as address:
        address.bind(("127.0.0.1", 0))
        port = address.getsockname()[1]
        address.close()
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith("CFI_")
               and key.upper() not in {"SEC_USER_AGENT", "WEB_CONCURRENCY"}}
        env.update(CFI_CACHE_DIR=cache, CFI_ALLOW_CAPTURES="0", CFI_ALLOW_SNAPSHOTS="1", CFI_PUBLIC="0",
                   PYTHONDONTWRITEBYTECODE="1")
        base = f"http://127.0.0.1:{port}"
        # The Windows virtualenv launcher can be a separate process from the Python server.
        pid_file = Path(cache) / "server.pid"
        launcher = ("import os, sys, runpy; from pathlib import Path; "
                    "Path(sys.argv.pop(1)).write_text(str(os.getpid())); runpy.run_module('uvicorn', run_name='__main__')")
        with subprocess.Popen([sys.executable, "-c", launcher, str(pid_file), "backend.workstation:app", "--host",
                               "127.0.0.1", "--port", str(port), "--workers", "1", "--no-access-log",
                               "--log-level", "warning"], cwd=ROOT, env=env) as server:
            try:
                for _ in range(120):
                    if server.poll() is not None:
                        raise RuntimeError("The local API exited before readiness.")
                    if request(base + "/api/health")[1] == "200":
                        break
                    sleep(0.25)
                else:
                    raise RuntimeError("The local API did not become ready.")
                pid = int(pid_file.read_text())
                print(json.dumps({"idle": measure_memory(pid)}), flush=True)
                for result in benchmark(base, pid, args.repetitions, args.valuation):
                    print(json.dumps(result), flush=True)
            finally:
                if pid_file.exists() and (pid := int(pid_file.read_text())) != server.pid:
                    try:
                        os.kill(pid, 15)
                    except ProcessLookupError:
                        pass
                if server.poll() is None:
                    server.terminate()


if __name__ == "__main__":
    main()
