import asyncio

import httpx
import pytest

from backend.providers import Providers, ServiceError


def test_provider_429_event_detail_is_safe_and_actionable(monkeypatch):
    response = httpx.Response(
        429,
        headers={
            "retry-after": "9",
            "x-request-id": "moonshot-request-123",
            "authorization": "must-not-appear",
        },
        json={
            "error": {
                "code": "rate_limit_exceeded",
                "type": "requests_per_minute",
                "message": "private provider response must not be saved",
            }
        },
    )

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            return response

    monkeypatch.setattr("backend.providers.httpx.AsyncClient", Client)

    async def run():
        provider = Providers()
        provider.session["kimi"] = "test-key-never-displayed"
        with pytest.raises(ServiceError) as raised:
            await provider.turn("kimi", "kimi-k3.1-pro", {"messages": []}, None)
        detail = str(raised.value)
        assert "HTTP 429" in detail
        assert "请求频率或服务容量限制" in detail
        assert "error_code=rate_limit_exceeded" in detail
        assert "error_type=requests_per_minute" in detail
        assert "retry_after=9" in detail
        assert "request_id=moonshot-request-123" in detail
        assert "private provider response" not in detail
        assert "test-key-never-displayed" not in detail
        assert "must-not-appear" not in detail

    asyncio.run(run())


def test_provider_429_reports_quota_category_without_raw_message(monkeypatch):
    response = httpx.Response(
        429,
        json={
            "error": {
                "code": "insufficient_quota",
                "message": "account quota detail not persisted",
            }
        },
    )

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            return response

    monkeypatch.setattr("backend.providers.httpx.AsyncClient", Client)

    async def run():
        provider = Providers()
        provider.session["kimi"] = "test-key-never-displayed"
        with pytest.raises(ServiceError) as raised:
            await provider.turn("kimi", "kimi-k3.1-pro", {"messages": []}, None)
        detail = str(raised.value)
        assert "账户额度或计费限制" in detail
        assert "account quota detail not persisted" not in detail

    asyncio.run(run())
