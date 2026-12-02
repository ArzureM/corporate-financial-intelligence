"""Single-process admission controls for the public workstation API."""
import logging
import os
from time import monotonic
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

from backend.company_directory import seconds

LOCAL_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def cors_origins(public):
    origins = list(dict.fromkeys(
        value.strip() for value in os.getenv("CFI_CORS_ORIGINS", "" if public else LOCAL_ORIGINS).split(",")
        if value.strip()
    ))
    if public:
        for origin in origins:
            url = urlsplit(origin)
            if (url.scheme != "https" or not url.hostname or "*" in origin
                    or origin != f"https://{url.hostname}" + (f":{url.port}" if url.port else "")):
                raise ValueError("CFI_CORS_ORIGINS must contain exact HTTPS origins in public mode.")
    return origins


class PublicAdmission:
    def __init__(self):
        self.capacity = seconds("CFI_PUBLIC_BURST", 60, maximum=600)
        self.refill = seconds("CFI_PUBLIC_RATE", 240, maximum=3600) / 60
        self.concurrent = seconds("CFI_PUBLIC_CONCURRENCY", 8, maximum=24)
        self.tokens = self.capacity
        self.updated = monotonic()
        self.active = 0

    async def __call__(self, request, call_next):
        path = request.url.path
        if ((request.method == "GET" and path in ("/", "/api/health"))
                or not path.startswith("/api/")):
            return await call_next(request)
        if request.method != "GET":
            return JSONResponse({"detail": "Only GET requests are supported."}, 405, {"Allow": "GET"})
        if (len(request.scope["query_string"]) > 2048 or len(request.scope.get("raw_path", b"")) > 256
                or request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers):
            return JSONResponse({"detail": "Request exceeds API input limits."}, 400)
        now = monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.refill)
        self.updated = now
        weight = min(self.capacity, 4 if path.rstrip("/") == "/api/benchmark" else 1)
        if self.tokens < weight:
            return JSONResponse({"detail": "API request limit reached. Try again shortly."},
                                429, {"Retry-After": "2"})
        if self.active >= self.concurrent:
            return JSONResponse({"detail": "The API is busy. Try again shortly."}, 503, {"Retry-After": "2"})
        # There is no await between checking and reserving capacity on the ASGI event loop.
        self.tokens -= weight
        self.active += 1
        try:
            return await call_next(request)
        except Exception as error:
            logging.getLogger("uvicorn.error").error("Public API request failed (%s)", type(error).__name__)
            return JSONResponse({"detail": "The API could not complete this request."}, 500)
        finally:
            self.active -= 1
