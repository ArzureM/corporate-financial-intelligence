import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic, sleep

import requests


class SECClient:
    BASE_URL = "https://data.sec.gov/api/xbrl/companyfacts"
    DIRECTORY_URL = "https://www.sec.gov/files/company_tickers.json"
    RETRYABLE = {429, 500, 502, 503, 504}
    _lock = Lock()
    _next_request = 0.0
    _cooldown = 0.0

    @staticmethod
    def user_agent():
        agent = os.getenv("SEC_USER_AGENT", "").strip()
        if not agent.isascii() or not agent.isprintable() or not re.fullmatch(r"[^\x00-\x1f]+\s+[^\s@]+@[^\s@]+\.[^\s@]+", agent):
            raise ValueError("Set SEC_USER_AGENT to an organization name followed by a contact email.")
        return agent

    @staticmethod
    def retry_after(value):
        if not value:
            return 0.0
        if value.isdecimal():
            return float(value)
        try:
            return max(0.0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return 0.0

    def get_company_facts(self, cik):
        cik = str(cik)
        if not cik.isascii() or not cik.isdecimal() or len(cik) > 10 or int(cik) == 0:
            raise ValueError("Invalid SEC CIK.")
        payload = self._get_json(f"{self.BASE_URL}/CIK{cik.zfill(10)}.json")
        if not isinstance(payload, dict) or str(payload.get("cik", "")).zfill(10) != cik.zfill(10):
            raise ValueError("SEC returned unexpected company facts.")
        return payload

    def get_company_directory(self):
        return self._get_json(self.DIRECTORY_URL)

    def _get_json(self, url):
        agent = self.user_agent()
        for attempt in range(3):
            with self._lock:
                now = monotonic()
                if now < self._cooldown:
                    raise requests.RequestException("SEC retry cooldown is active.")
                sleep(max(0, self._next_request - now))
                SECClient._next_request = monotonic() + 0.25
            try:
                response = requests.get(
                    url, headers={"User-Agent": agent, "Accept": "application/json"},
                    timeout=(3, 6), allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise
                sleep(2 ** attempt)
                continue

            status = response.status_code
            if status == 200:
                return response.json()

            delay = max(2 ** attempt, self.retry_after(response.headers.get("Retry-After")))
            if status in (403, 429) or (status in self.RETRYABLE and delay > 4):
                with self._lock:
                    SECClient._cooldown = max(self._cooldown, monotonic() + max(60, delay))
                response.raise_for_status()
            if status not in self.RETRYABLE or attempt == 2:
                response.raise_for_status()
                raise requests.HTTPError("Unexpected SEC HTTP status.", response=response)
            sleep(delay)
