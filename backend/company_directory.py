"""Official SEC ticker directory with a bundled offline seed."""
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import Lock, Thread
from time import monotonic, time

import requests

from src.sec_client import SECClient
from src.issuer import DEMO_CIKS

ROOT = Path(__file__).resolve().parents[1]
DEMO_NAMES = {
    "AAPL": "Apple Inc.", "MSFT": "Microsoft Corporation",
    "GOOGL": "Alphabet Inc.", "AMZN": "Amazon.com, Inc.", "META": "Meta Platforms, Inc.",
}
DEFAULTS = tuple(DEMO_NAMES)
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.-]{0,19}", re.ASCII)
logger = logging.getLogger(__name__)
_facts_cache_lock = Lock()


def seconds(name, default, maximum=None):
    try:
        value = max(1, int(os.getenv(name, str(default))))
    except ValueError:
        value = default
    return min(maximum, value) if maximum is not None else value


def cache_dir():
    return Path(os.getenv("CFI_CACHE_DIR", ROOT / ".cfi-cache"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    stage = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            stage = Path(stream.name)
            json.dump(data, stream, separators=(",", ":"))
        stage.replace(path)
    except OSError:
        logger.warning("CFIE cache write failed.")
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


def write_facts_cache(cik, data):
    path = cache_dir() / "facts" / f"{cik}.json"
    if os.getenv("CFI_PUBLIC") != "1":
        write_json(path, data)
        return

    limit = seconds("CFI_FACTS_CACHE_MIB", 256, maximum=4096) * 1024**2
    with _facts_cache_lock:
        write_json(path, data)
        try:
            files = [(entry, entry.stat()) for entry in path.parent.glob("*.json")
                     if re.fullmatch(r"[0-9]{10}\.json", entry.name)]
            total = sum(stat.st_size for _, stat in files)
            for entry, stat in sorted(files, key=lambda pair: pair[1].st_mtime):
                if total <= limit:
                    break
                entry.unlink(missing_ok=True)
                total -= stat.st_size
        except OSError:
            logger.warning("CFIE facts cache cleanup failed.")


@dataclass(frozen=True)
class Company:
    ticker: str
    name: str
    cik: str


def parse_directory(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid SEC ticker mapping.")
    directory = {}
    for row in payload.values():
        if not isinstance(row, dict):
            continue
        ticker, cik, title = row.get("ticker"), str(row.get("cik_str", "")), row.get("title")
        if (not isinstance(ticker, str) or not TICKER.fullmatch(ticker)
                or not re.fullmatch(r"[0-9]{1,10}", cik) or int(cik) == 0
                or not isinstance(title, str) or not title.strip()):
            continue
        name = DEMO_NAMES[ticker] if DEMO_CIKS.get(ticker) == cik.zfill(10) else title.strip()
        entry = Company(ticker, name, cik.zfill(10))
        if ticker in directory and directory[ticker].cik != entry.cik:
            raise ValueError("Ambiguous SEC ticker mapping.")
        directory[ticker] = entry
    if not directory:
        raise ValueError("The SEC ticker mapping is empty.")
    return directory


class CompanyDirectory:
    def __init__(self):
        self.lock = Lock()
        self.entries = {}
        self.expires = 0.0
        self.refreshing = False

    def get(self):
        with self.lock:
            if self.refreshing or monotonic() < self.expires:
                return self.entries
            path = cache_dir() / "company-directory.json"
            ttl = seconds("CFI_DIRECTORY_TTL", 86400)
            if not self.entries:
                self.entries = parse_directory(read_json(ROOT / "data" / "sec-tickers.json"))
            try:
                saved = read_json(path)
                entries = parse_directory(saved["payload"])
                age = time() - saved["saved_at"]
                if 0 <= age < ttl:
                    self.entries = entries
                    self.expires = monotonic() + ttl - age
                    return self.entries
                if age >= ttl:
                    # Never let an expired disk record reassign a known listing.
                    self.entries = {symbol: self.entries.get(symbol, entry)
                                    for symbol, entry in entries.items()}
            except (OSError, ValueError, KeyError, TypeError):
                pass

            configured = bool(os.getenv("SEC_USER_AGENT"))
            self.refreshing = configured
            self.expires = monotonic() + ttl
        if configured:
            self.start_refresh(path, ttl)
        return self.entries

    def start_refresh(self, path, ttl):
        Thread(target=self.refresh, args=(path, ttl), daemon=True).start()

    def refresh(self, path, ttl):
        try:
            payload = SECClient().get_company_directory()
            entries = parse_directory(payload)
            write_json(path, {"saved_at": time(), "payload": payload})
        except (requests.RequestException, ValueError):
            with self.lock:
                self.expires = monotonic() + min(ttl, 60)
                self.refreshing = False
        else:
            with self.lock:
                self.entries = entries
                self.expires = monotonic() + ttl
                self.refreshing = False

    def search(self, query, limit):
        query = query.strip().casefold()
        entries = self.get()
        if not query:
            return [entries[ticker] for ticker in DEFAULTS if ticker in entries][:limit]

        def rank(company):
            ticker, name = company.ticker.casefold(), company.name.casefold()
            if ticker == query:
                return 0
            if ticker.startswith(query):
                return 1
            if name.startswith(query):
                return 2
            return 3

        results = (company for company in entries.values()
                   if query in company.ticker.casefold() or query in company.name.casefold())
        return sorted(results, key=lambda company: (rank(company), company.ticker))[:limit]


directory = CompanyDirectory()
