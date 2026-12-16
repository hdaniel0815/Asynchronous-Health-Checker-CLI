import asyncio
import json

import httpx
import pytest

import mock_server


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "status_code", "body"),
    [
        ("/healthy", 200, {"status": "healthy"}),
        ("/unhealthy", 503, {"detail": "unhealthy"}),
        ("/unauthorized", 401, {"detail": "unauthorized"}),
    ],
)
async def test_immediate_endpoints(path: str, status_code: int, body: dict[str, str]) -> None:
    transport = httpx.ASGITransport(app=mock_server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(path)

    assert response.status_code == status_code
    assert response.json() == body


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "seconds"), [("/slow", 5), ("/delayed", 1)])
async def test_delayed_endpoints(
    path: str, seconds: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(mock_server.asyncio, "sleep", fake_sleep)
    transport = httpx.ASGITransport(app=mock_server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(path)

    assert delays == [seconds]
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


@pytest.mark.asyncio
async def test_malformed_endpoint() -> None:
    transport = httpx.ASGITransport(app=mock_server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/malformed")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    with pytest.raises(json.JSONDecodeError):
        response.json()


@pytest.mark.asyncio
async def test_healthy_responds_while_slow_is_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    entered = asyncio.Event()
    release = asyncio.Event()

    async def controlled_sleep(delay: float) -> None:
        entered.set()
        await release.wait()

    monkeypatch.setattr(mock_server.asyncio, "sleep", controlled_sleep)
    transport = httpx.ASGITransport(app=mock_server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        task = asyncio.create_task(client.get("/slow"))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            response = await asyncio.wait_for(client.get("/healthy"), timeout=2)
            assert response.status_code == 200
            assert not task.done()
        finally:
            release.set()
            await asyncio.wait_for(task, timeout=2)
