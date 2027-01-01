import asyncio

import httpx

from app.main import app


def test_local_frontend_cors_preflight():
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
            headers = {"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "PATCH",
                       "Access-Control-Request-Headers": "content-type,x-csrf-token"}
            allowed = await client.options("/api/v1/settings/profile", headers=headers)
            assert allowed.status_code == 200
            assert allowed.headers["access-control-allow-origin"] == headers["Origin"]
            assert allowed.headers["access-control-allow-credentials"] == "true"
            denied = await client.options("/api/v1/settings/profile", headers={**headers, "Origin": "https://untrusted.example"})
            assert denied.status_code == 400
            assert "access-control-allow-origin" not in denied.headers

    asyncio.run(check())
