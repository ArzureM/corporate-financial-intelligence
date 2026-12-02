import asyncio

import httpx
import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from backend.company_directory import write_facts_cache
from backend.public_api import PublicAdmission, cors_origins


def test_public_rate_cors_and_input_limits(monkeypatch):
    monkeypatch.setenv("CFI_CORS_ORIGINS", "https://cfie.example.com")
    monkeypatch.setenv("CFI_PUBLIC_BURST", "2")
    monkeypatch.setenv("CFI_PUBLIC_RATE", "1")
    app = FastAPI()
    app.middleware("http")(PublicAdmission())
    app.add_middleware(CORSMiddleware, allow_origins=cors_origins(True), allow_methods=["GET"])

    @app.get("/api/data")
    @app.get("/api/health")
    async def read():
        return {"ok": True}

    with TestClient(app) as client:
        origin = {"Origin": "https://cfie.example.com"}
        assert client.options("/api/data", headers={**origin, "Access-Control-Request-Method": "GET"}).status_code == 200
        assert client.get("/api/data", params={"q": "x" * 2049}).status_code == 400
        assert client.post("/api/data").status_code == 405
        assert client.get("/api/data", headers={**origin, "Content-Length": "1"}).status_code == 400
        assert client.get("/api/data", headers=origin).headers["access-control-allow-origin"] == origin["Origin"]
        assert "access-control-allow-origin" not in client.get("/api/data", headers={"Origin": "https://other.example"}).headers
        limited = client.get("/api/data", headers={**origin, "X-Forwarded-For": "192.0.2.9"})
        assert limited.status_code == 429 and "retry-after" in limited.headers
        assert limited.headers["access-control-allow-origin"] == origin["Origin"]
        assert client.get("/api/health").status_code == 200

    monkeypatch.setenv("CFI_CORS_ORIGINS", "https://*.example.com")
    with pytest.raises(ValueError, match="exact HTTPS origins"):
        cors_origins(True)


def test_public_concurrency_and_internal_error(monkeypatch):
    monkeypatch.setenv("CFI_PUBLIC_CONCURRENCY", "1")

    async def run():
        entered = asyncio.Event()
        release = asyncio.Event()
        app = FastAPI()
        app.middleware("http")(PublicAdmission())

        @app.get("/api/slow")
        async def slow():
            entered.set()
            await release.wait()
            return {}

        @app.get("/api/failure")
        async def failure():
            raise RuntimeError("private diagnostic")

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            pending = asyncio.create_task(client.get("/api/slow"))
            await asyncio.wait_for(entered.wait(), timeout=2)
            try:
                assert (await client.get("/api/failure")).status_code == 503
            finally:
                release.set()
                assert (await pending).status_code == 200
            response = await client.get("/api/failure")
            assert response.status_code == 500 and "private diagnostic" not in response.text
            release.clear()
            entered.clear()
            disconnected = asyncio.create_task(client.get("/api/slow"))
            await asyncio.wait_for(entered.wait(), timeout=2)
            disconnected.cancel()
            with pytest.raises(asyncio.CancelledError):
                await disconnected
            release.set()
            assert (await client.get("/api/slow")).status_code == 200

    asyncio.run(run())


def test_public_facts_cache_evicts_only_cache_entries(monkeypatch, tmp_path):
    monkeypatch.setenv("CFI_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("CFI_PUBLIC", "1")
    monkeypatch.setenv("CFI_FACTS_CACHE_MIB", "1")
    write_facts_cache("0000000001", {"payload": "a" * 600_000})
    unrelated = tmp_path / "facts" / "unrelated.json"
    unrelated.write_text("{}")
    write_facts_cache("0000000002", {"payload": "a" * 600_000})
    assert not (tmp_path / "facts" / "0000000001.json").exists()
    assert (tmp_path / "facts" / "0000000002.json").is_file() and unrelated.is_file()
