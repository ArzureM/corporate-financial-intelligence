"""Launch one Uvicorn process for local development or Render."""
import os

import uvicorn


if __name__ == "__main__":
    public = os.getenv("CFI_PUBLIC", "0") == "1"
    uvicorn.run(
        "backend.workstation:app",
        host="0.0.0.0" if public else "127.0.0.1",
        port=int(os.getenv("PORT", "10000" if public else "8010")),
        workers=1,
        proxy_headers=False,
        access_log=not public,
        limit_concurrency=48 if public else None,
        timeout_keep_alive=5,
    )
