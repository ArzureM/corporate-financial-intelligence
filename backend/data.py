from hashlib import sha256
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import count
from threading import BoundedSemaphore, Lock
from time import monotonic, time

import pandas as pd
import requests
from fastapi import HTTPException

from backend.company_directory import DEMO_NAMES, ROOT, TICKER, cache_dir, directory, read_json, seconds, write_facts_cache
from src.benchmark_engine import BenchmarkEngine
from src.financial_processor import UnsupportedFinancials
from src.sec_client import SECClient
from src.issuer import canonical_cik
from src.period_statements import PeriodStatements

COMPANIES = DEMO_NAMES  # Names for the curated offline snapshots.
_locks = [Lock() for _ in range(64)]
_fetch_slots = BoundedSemaphore(seconds("CFI_SEC_CONCURRENCY", 4, maximum=4))
_cache_lock = Lock()
_cache = {}
_revisions = count(1)
logger = logging.getLogger(__name__)
MAX_CACHE_AGE = 86400


def timestamp(instant):
    return datetime.fromtimestamp(instant, timezone.utc).isoformat(timespec="seconds")


def refresh_failure(error):
    if isinstance(error, requests.Timeout):
        return "timeout"
    if getattr(getattr(error, "response", None), "status_code", None) == 429:
        return "rate_limited"
    if isinstance(error, requests.RequestException):
        return "upstream_unavailable"
    return "invalid_data"


def source_revision(frame):
    """Hash normalized annual values and the evidence for other periods once per load."""
    attrs = frame.attrs
    mode = attrs.get("source_mode")
    periods = attrs.get("period_statements")
    evidence = {
        "version": 1, "cik": attrs.get("cik"), "profile": attrs.get("industry_profile"),
        "mode": "sec" if mode in ("live", "cached") else mode,
        "fetched_at": attrs.get("fetched_at"), "failure": attrs.get("refresh_failure"),
        "predecessor": attrs.get("predecessor"), "provenance": attrs.get("provenance"),
        "revenue": attrs.get("revenue_observations"), "contexts": periods.payload if periods else None,
    }
    digest = sha256(json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode())
    annual = pd.DataFrame(frame, copy=False).drop(columns=["Ticker"], errors="ignore")
    digest.update(annual.to_csv(lineterminator="\n").encode())
    return digest.hexdigest()


def freshness(frame):
    attrs = frame.attrs
    mode = attrs.get("source_mode")
    state = "offline" if mode in ("snapshot", "captured") else mode
    if attrs.get("refresh_failure") and state != "stale":
        state = "fallback"
    return {"state": state, "source_mode": mode, "last_success": attrs.get("fetched_at"),
            "latest_filing": attrs.get("latest_filing"), "cache_created_at": attrs.get("cache_created_at"),
            "refresh_attempt_at": attrs.get("refresh_attempt_at"), "refresh_failure": attrs.get("refresh_failure"),
            "expires_at": attrs.get("expires_at")}


def freshness_columns(frame):
    info = freshness(frame)
    return {"Source Revision": frame.attrs.get("source_revision"), "Freshness": info["state"], "Last Filing Date": info["latest_filing"],
            "Cache Created At": info["cache_created_at"], "Refresh Attempt At": info["refresh_attempt_at"],
            "Refresh Failure": info["refresh_failure"], "Cache Expires At": info["expires_at"]}

# The successor's 10-Q and the predecessor's 8-K document the continuity.
SUCCESSIONS = {
    "0002115436": ("0000034088", "2026-07-01",
                   "https://www.sec.gov/Archives/edgar/data/34088/000119312526291986/d70995d8k.htm"),
}


def resolve(ticker):
    if not ticker.isascii() or not TICKER.fullmatch(ticker.upper()):
        raise HTTPException(404, "Unknown company.")
    company = directory.get().get(ticker.upper())
    if company is None:
        raise HTTPException(404, "Unknown company.")
    return company


def normalize(ticker):
    return resolve(ticker).ticker


class RecordingSECClient(SECClient):
    facts = None

    def get_company_facts(self, cik):
        with _fetch_slots:
            facts = super().get_company_facts(cik)
        self.facts = facts
        return facts


def with_period_statements(frame, facts):
    frame.attrs["period_statements"] = PeriodStatements(facts, frame.attrs["industry_profile"])
    return frame


def process_facts(company, facts):
    if not isinstance(facts, dict):
        raise ValueError("Malformed company facts.")
    source_cik = canonical_cik(facts.get("cik"))
    succession = SUCCESSIONS.get(company.cik)
    if source_cik == company.cik:
        frame = BenchmarkEngine.process_company(company.ticker, facts, expected_cik=company.cik)
        return with_period_statements(frame, facts)
    if not succession or source_cik != succession[0]:
        raise ValueError("Unexpected company facts for this issuer.")

    predecessor, effective, filing_url = succession
    frame = BenchmarkEngine.process_company(company.ticker, facts, expected_cik=predecessor)
    frame = frame.loc[frame.index < pd.Timestamp(effective)].copy()
    if frame.empty:
        raise UnsupportedFinancials("No eligible predecessor annual statements were found.")
    frame.attrs["provenance"] = {
        end: values for end, values in frame.attrs["provenance"].items() if end < effective
    }
    frame.attrs["filing_conflicts"] = {
        end: names for end, names in frame.attrs.get("filing_conflicts", {}).items() if end < effective
    }
    frame.attrs["revenue_observations"] = [
        item for item in frame.attrs["revenue_observations"] if item["end"] < effective
    ]
    frame.attrs["cik"] = company.cik
    frame.attrs["predecessor"] = {
        "cik": predecessor, "effective": effective, "filing_url": filing_url,
        "name": facts["entityName"],
    }
    return frame


def source_for(frame, base):
    return base + " (predecessor annual filings)" if frame.attrs.get("predecessor") else base


def read_cached_facts(company, ttl, allow_stale=False):
    try:
        record = read_json(cache_dir() / "facts" / f"{company.cik}.json")
        age = time() - record["saved_at"]
        if not 0 <= age < (MAX_CACHE_AGE if allow_stale else ttl):
            return None, age
        facts = record["payload"]
        frame = process_facts(company, facts)
        mode = "stale" if age >= ttl else "cached"
        fetched_at = timestamp(record["saved_at"])
        frame.attrs.update(cache_created_at=fetched_at, expires_at=timestamp(record["saved_at"] + MAX_CACHE_AGE))
        attempted = record.get("attempted_at")
        if isinstance(attempted, (int, float)) and 0 <= attempted <= record["saved_at"]:
            frame.attrs["refresh_attempt_at"] = timestamp(attempted)
        source = "Cached SEC Company Facts" if mode == "cached" else "Stale SEC Company Facts"
        return with_source(frame, source_for(frame, source), mode, fetched_at), age
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return None, 0


def label_company(frame, company):
    if frame.attrs.get("cik") != company.cik:
        raise HTTPException(503, "Issuer identity could not be verified.")
    # A Series selection from the original frame deep-copies all attached filing evidence.
    if "Ticker" in frame and pd.DataFrame(frame, copy=False)["Ticker"].iat[-1] == company.ticker:
        return frame
    return frame.assign(Ticker=company.ticker)


def remember(cik, entry):
    with _cache_lock:
        _cache.pop(cik, None)
        _cache[cik] = entry
        if len(_cache) > seconds("CFI_MEMORY_CACHE_ENTRIES", 128, maximum=128):
            _cache.pop(next(iter(_cache)))


def captured_data(ticker):
    facts_path = ROOT / "data" / f"{ticker.lower()}_companyfacts.json"
    if ticker == "AAPL" and not facts_path.exists():
        facts_path = ROOT / "data" / "apple_financials.json"
    if facts_path.exists():
        facts = json.loads(facts_path.read_text(encoding="utf-8"))
        company = resolve(ticker)
        if company.cik != BenchmarkEngine.COMPANIES[ticker]:
            raise ValueError("Capture ticker has been reassigned.")
        frame = process_facts(company, facts)
        frame["Company"] = COMPANIES[ticker]
        metadata = facts.get("_cfie_capture", {})
        captured_at = None
        if "retrieved_at" in metadata:
            timestamp = datetime.fromisoformat(metadata["retrieved_at"])
            if timestamp.tzinfo is None or timestamp.timestamp() > time():
                raise ValueError("Unverified capture timestamp.")
            captured_at = timestamp.astimezone(timezone.utc).isoformat(timespec="seconds")
        return with_source(frame, "Captured SEC Company Facts", "captured", captured_at)
    return None


def local_data(ticker):
    from src.annual_snapshot import load_statement_snapshot
    # The older extraction CSVs contain no CIK. Keep them for historical
    # reconciliation only. The curated rows carry SEC filing URLs.
    return load_statement_snapshot(ticker, COMPANIES[ticker])


@dataclass
class CacheEntry:
    frame: pd.DataFrame | None
    expires: float
    live_at: float | None = None
    error: tuple[int, str] = (503, "Financial data temporarily unavailable.")
    period_refresh_attempted: bool = False
    error_headers: dict | None = None


def with_source(frame, source, mode, fetched_at=None):
    result = frame.copy(deep=False)
    origin = "Archived annual filings" if mode == "snapshot" else "SEC EDGAR Company Facts"
    result.attrs.update(source=source, source_origin=source_for(frame, origin),
                        source_mode=mode, fetched_at=fetched_at)
    return result


def bundled_snapshot(ticker):
    try:
        frame = local_data(ticker)
        return with_source(frame, frame.attrs["source"], "snapshot") if not frame.empty else None
    except (OSError, ValueError, KeyError, TypeError):
        logger.warning("Snapshot unavailable for %s", ticker)
        return None


def get_company(ticker, *, require_period_contexts=False):
    company = resolve(ticker)
    cik = company.cik
    with _locks[int(cik) % len(_locks)]:
        now = monotonic()
        cached = _cache.get(cik)
        if cached and cached.frame is not None and cached.frame.attrs.get("cik") != cik:
            cached = None
        identity = os.getenv("SEC_USER_AGENT")
        refresh_snapshot = (require_period_contexts and identity and cached and cached.frame is not None
                            and cached.frame.attrs["source_mode"] == "snapshot"
                            and not cached.period_refresh_attempted)
        if cached and now < cached.expires and not refresh_snapshot:
            if cached.frame is None:
                raise HTTPException(*cached.error, headers=cached.error_headers)
            if cached.frame.attrs["source_mode"] == "live":
                return label_company(with_source(cached.frame, source_for(cached.frame, "Cached SEC Company Facts"), "cached",
                                                 cached.frame.attrs["fetched_at"]), company)
            return label_company(cached.frame, company)

        ttl = seconds("CFI_CACHE_TTL", 3600, maximum=MAX_CACHE_AGE)
        frame, age = read_cached_facts(company, ttl, allow_stale=not identity)
        snapshot = next((symbol for symbol in COMPANIES if BenchmarkEngine.COMPANIES[symbol] == cik), None)
        snapshots_allowed = os.getenv("CFI_ALLOW_SNAPSHOTS", "1") == "1"
        prefer_snapshot = os.getenv("CFI_PREFER_SNAPSHOTS", "0") == "1"
        expiry = ttl
        live_at = attempted_at = failure_code = None
        error = (503, "Financial data temporarily unavailable. Try again shortly.") if (
            identity or os.getenv("CFI_PUBLIC") == "1"
        ) else (503, "No local financial data for this issuer. Set SEC_USER_AGENT to retrieve SEC filings.")
        if frame is not None:
            expiry = min(60, MAX_CACHE_AGE - age) if frame.attrs["source_mode"] == "stale" else ttl - age
        if frame is None and snapshot and snapshots_allowed and prefer_snapshot and not require_period_contexts:
            frame = bundled_snapshot(snapshot)
        if frame is None and identity:
            attempted_at = time()
            try:
                engine = BenchmarkEngine()
                client = RecordingSECClient()
                engine.client = client
                try:
                    frame = engine.analyze_company(company.ticker, cik)
                except UnsupportedFinancials:
                    if cik not in SUCCESSIONS:
                        raise
                    frame = process_facts(company, client.get_company_facts(SUCCESSIONS[cik][0]))
                if frame.attrs.get("cik") != cik:
                    raise ValueError("Unexpected issuer in processed facts.")
                if frame.empty:
                    raise UnsupportedFinancials("No eligible annual statements in USD were found.")
                saved_at = time()
                if client.facts is not None:
                    if not frame.attrs.get("predecessor"):
                        with_period_statements(frame, client.facts)
                    write_facts_cache(cik, {"saved_at": saved_at, "attempted_at": attempted_at, "payload": client.facts})
                live_at = monotonic()
                frame = with_source(frame, source_for(frame, "Live SEC EDGAR Company Facts"), "live",
                                    timestamp(saved_at))
                frame.attrs.update(cache_created_at=timestamp(saved_at), expires_at=timestamp(saved_at + MAX_CACHE_AGE))
                logging.getLogger("uvicorn.error").info("SEC Company Facts fetched for %s at %s",
                                                       company.ticker, frame.attrs["fetched_at"])
            except UnsupportedFinancials as unsupported:
                frame = None
                failure_code = "unsupported"
                error = (422, str(unsupported))
                expiry = 60
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as failure:
                failure_code = refresh_failure(failure)
                logger.warning("SEC refresh failed for %s (%s)", company.ticker, type(failure).__name__)
                expiry = 60
                if (cached and cached.live_at is not None
                        and 0 <= monotonic() - cached.live_at < MAX_CACHE_AGE):
                    live_at = cached.live_at
                    expiry = min(expiry, live_at + MAX_CACHE_AGE - monotonic())
                    frame = with_source(cached.frame, source_for(cached.frame, "Cached SEC data after refresh failure"), "stale",
                                        cached.frame.attrs["fetched_at"])
                else:
                    frame, age = read_cached_facts(company, ttl, allow_stale=True)
                    if frame is not None:
                        expiry = min(expiry, MAX_CACHE_AGE - age)

        if frame is None and snapshot and os.getenv("CFI_ALLOW_CAPTURES", "1" if snapshots_allowed else "0") == "1":
            try:
                frame = captured_data(snapshot)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
                logger.warning("Capture unavailable for %s", snapshot)
        if (frame is None or frame.empty) and snapshot and snapshots_allowed:
            frame = bundled_snapshot(snapshot)
        if frame is None or frame.empty:
            headers = {"X-CFIE-Refresh": failure_code or "unavailable"}
            if attempted_at is not None:
                headers["X-CFIE-Refresh-Attempt"] = timestamp(attempted_at)
            remember(cik, CacheEntry(None, monotonic() + 60, error=error, error_headers=headers))
            raise HTTPException(*error, headers=headers)
        frame.index = pd.DatetimeIndex(frame.index)
        frame = frame.sort_index()
        frame = label_company(frame, company)
        # A revision identifies one normalized load, even when filing dates and
        # retrieval labels are unchanged. The derived cache holds no frames.
        frame.attrs["revision"] = next(_revisions)
        frame.attrs.setdefault("cache_created_at", timestamp(time()))
        if attempted_at is not None:
            frame.attrs["refresh_attempt_at"] = timestamp(attempted_at)
        frame.attrs["refresh_failure"] = failure_code
        frame.attrs["latest_filing"] = max(
            (item["filed"] for values in frame.attrs.get("provenance", {}).values()
             for item in values.values() if item.get("filed") and item.get("status") != "conflict"),
            default=None,
        )
        frame.attrs["source_revision"] = source_revision(frame)
        remember(cik, CacheEntry(frame, monotonic() + expiry, live_at,
                                 period_refresh_attempted=attempted_at is not None))
        return frame
