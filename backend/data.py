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
from src.period_statements import PeriodStatements

COMPANIES = DEMO_NAMES  # Names for the curated offline snapshots.
_locks = [Lock() for _ in range(64)]
_fetch_slots = BoundedSemaphore(seconds("CFI_SEC_CONCURRENCY", 4, maximum=4))
_cache_lock = Lock()
_cache = {}
_revisions = count(1)
logger = logging.getLogger(__name__)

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
    source_cik = str(facts.get("cik", "")).zfill(10)
    succession = SUCCESSIONS.get(company.cik)
    if source_cik == company.cik:
        return with_period_statements(BenchmarkEngine.process_company(company.ticker, facts), facts)
    if not succession or source_cik != succession[0]:
        raise ValueError("Unexpected company facts for this issuer.")

    predecessor, effective, filing_url = succession
    frame = BenchmarkEngine.process_company(company.ticker, facts)
    frame = frame.loc[frame.index < pd.Timestamp(effective)].copy()
    if frame.empty:
        raise UnsupportedFinancials("No eligible predecessor annual statements were found.")
    frame.attrs["provenance"] = {
        end: values for end, values in frame.attrs["provenance"].items() if end < effective
    }
    frame.attrs["revenue_observations"] = [
        item for item in frame.attrs["revenue_observations"] if item["end"] < effective
    ]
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
        if not 0 <= age < (max(86400, ttl) if allow_stale else ttl):
            return None, age
        facts = record["payload"]
        frame = process_facts(company, facts)
        mode = "stale" if age >= ttl else "cached"
        fetched_at = datetime.fromtimestamp(record["saved_at"], timezone.utc).isoformat(timespec="seconds")
        source = "Cached SEC Company Facts" if mode == "cached" else "Stale SEC Company Facts"
        return with_source(frame, source_for(frame, source), mode, fetched_at), age
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return None, 0


def label_company(frame, company):
    if ("Ticker" in frame and frame["Ticker"].iloc[-1] == company.ticker
            and frame.attrs.get("cik") == company.cik):
        return frame
    result = frame.assign(Ticker=company.ticker)
    result.attrs["cik"] = company.cik
    return result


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
        frame = BenchmarkEngine.process_company(ticker, facts)
        with_period_statements(frame, facts)
        frame["Company"] = COMPANIES[ticker]
        metadata = facts.get("_cfie_capture")
        captured_at = None
        if isinstance(metadata, dict) and isinstance(metadata.get("retrieved_at"), str):
            try:
                timestamp = datetime.fromisoformat(metadata["retrieved_at"])
            except ValueError:
                timestamp = None
            if timestamp is not None and timestamp.tzinfo is not None:
                captured_at = timestamp.astimezone(timezone.utc).isoformat(timespec="seconds")
        return with_source(frame, "Captured SEC Company Facts", "captured", captured_at)
    return None


def local_data(ticker):
    from src.annual_snapshot import load_statement_snapshot
    from src.ratio_engine import RatioEngine

    reference = ROOT / "research" / "filing_reference.csv"
    if reference.exists():
        return load_statement_snapshot(ticker, COMPANIES[ticker])

    apple_csv = ROOT / "data" / "apple_financials.csv"
    if ticker == "AAPL" and apple_csv.exists():
        frame = pd.read_csv(apple_csv, index_col="Fiscal Period End", parse_dates=True)
        frame = frame.join(RatioEngine(frame).calculate_ratios())
        frame["Ticker"], frame["Company"] = ticker, COMPANIES[ticker]
        frame.attrs["source"] = "Local statement CSV snapshot"
        return frame

    frame = pd.read_csv(ROOT / "reports" / "company_benchmark.csv")
    frame = frame.loc[frame["Ticker"].eq(ticker)].copy()
    frame.index = pd.to_datetime(frame.pop("Fiscal Period End"))
    frame.attrs["source"] = "Local benchmark CSV snapshot"
    return frame


@dataclass
class CacheEntry:
    frame: pd.DataFrame | None
    expires: float
    live_at: float | None = None
    error: tuple[int, str] = (503, "Financial data temporarily unavailable.")
    period_refresh_attempted: bool = False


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
        identity = os.getenv("SEC_USER_AGENT")
        refresh_snapshot = (require_period_contexts and identity and cached and cached.frame is not None
                            and cached.frame.attrs["source_mode"] == "snapshot"
                            and not cached.period_refresh_attempted)
        if cached and now < cached.expires and not refresh_snapshot:
            if cached.frame is None:
                raise HTTPException(*cached.error)
            if cached.frame.attrs["source_mode"] == "live":
                return label_company(with_source(cached.frame, source_for(cached.frame, "Cached SEC Company Facts"), "cached",
                                                 cached.frame.attrs["fetched_at"]), company)
            return label_company(cached.frame, company)

        ttl = seconds("CFI_CACHE_TTL", 3600)
        frame, age = read_cached_facts(company, ttl, allow_stale=not identity)
        snapshot = next((symbol for symbol in COMPANIES if BenchmarkEngine.COMPANIES[symbol] == cik), None)
        snapshots_allowed = os.getenv("CFI_ALLOW_SNAPSHOTS", "1") == "1"
        prefer_snapshot = os.getenv("CFI_PREFER_SNAPSHOTS", "0") == "1"
        expiry = ttl
        live_at = None
        error = (503, "Financial data temporarily unavailable. Try again shortly.") if (
            identity or os.getenv("CFI_PUBLIC") == "1"
        ) else (503, "No local financial data for this issuer. Set SEC_USER_AGENT to retrieve SEC filings.")
        if frame is not None:
            expiry = 60 if frame.attrs["source_mode"] == "stale" else max(1, ttl - age)
        if frame is None and snapshot and snapshots_allowed and prefer_snapshot and not require_period_contexts:
            frame = bundled_snapshot(snapshot)
        if frame is None and identity:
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
                if frame.empty:
                    raise UnsupportedFinancials("No eligible annual statements in USD were found.")
                saved_at = time()
                if client.facts is not None:
                    if not frame.attrs.get("predecessor"):
                        with_period_statements(frame, client.facts)
                    write_facts_cache(cik, {"saved_at": saved_at, "payload": client.facts})
                live_at = monotonic()
                frame = with_source(frame, source_for(frame, "Live SEC EDGAR Company Facts"), "live",
                                    datetime.fromtimestamp(saved_at, timezone.utc).isoformat(timespec="seconds"))
                logging.getLogger("uvicorn.error").info("SEC Company Facts fetched for %s at %s",
                                                       company.ticker, frame.attrs["fetched_at"])
            except UnsupportedFinancials as unsupported:
                error = (422, str(unsupported))
                expiry = 60
            except (requests.RequestException, ValueError, KeyError, TypeError) as failure:
                logger.warning("SEC refresh failed for %s (%s)", company.ticker, type(failure).__name__)
                expiry = 60
                if cached and cached.live_at is not None and now - cached.live_at < 86400:
                    live_at = cached.live_at
                    frame = with_source(cached.frame, source_for(cached.frame, "Cached SEC data after refresh failure"), "stale",
                                        cached.frame.attrs["fetched_at"])
                else:
                    frame, _ = read_cached_facts(company, ttl, allow_stale=True)

        if frame is None and snapshot and os.getenv("CFI_ALLOW_CAPTURES", "1" if snapshots_allowed else "0") == "1":
            try:
                frame = captured_data(snapshot)
            except (OSError, ValueError, KeyError, TypeError):
                logger.warning("Capture unavailable for %s", snapshot)
        if (frame is None or frame.empty) and snapshot and snapshots_allowed:
            frame = bundled_snapshot(snapshot)
        if frame is None or frame.empty:
            remember(cik, CacheEntry(None, monotonic() + 60, error=error))
            raise HTTPException(*error)
        frame.index = pd.DatetimeIndex(frame.index)
        frame = frame.sort_index()
        frame = label_company(frame, company)
        # A revision identifies one normalized load, even when filing dates and
        # retrieval labels are unchanged. The derived cache holds no frames.
        frame.attrs["revision"] = next(_revisions)
        remember(cik, CacheEntry(frame, monotonic() + expiry, live_at,
                                 period_refresh_attempted=require_period_contexts and bool(identity)))
        return frame
