"""Issuer identifiers shared by ingestion, archived sources and the API."""
import re

DEMO_CIKS = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "GOOGL": "0001652044",
    "AMZN": "0001018724",
    "META": "0001326801",
}


def canonical_cik(value):
    if type(value) not in (str, int) or not re.fullmatch(r"[0-9]{1,10}", str(value)) or int(value) == 0:
        raise ValueError("Invalid SEC CIK.")
    return str(value).zfill(10)


def verify_facts(payload, expected):
    if not isinstance(payload, dict) or canonical_cik(payload.get("cik")) != canonical_cik(expected):
        raise ValueError("SEC returned unexpected company facts.")
    capture = payload.get("_cfie_capture", {})
    if not isinstance(capture, dict) or ("cik" in capture and canonical_cik(capture["cik"]) != canonical_cik(expected)):
        raise ValueError("Inconsistent capture metadata.")
    facts = payload.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get("us-gaap", {}), dict):
        raise ValueError("Malformed financial facts.")
    if facts.get("us-gaap"):
        name = payload.get("entityName")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Missing issuer name.")
