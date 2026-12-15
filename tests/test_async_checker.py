import asyncio
from collections.abc import Iterator

import httpx
import pytest

from healthcheck_cli.async_checker import check_service_async, check_services_async
from healthcheck_cli.models import HealthStatus, ServiceConfig


def make_service(name: str = "api", expected_status: int = 200) -> ServiceConfig:
    return ServiceConfig.model_validate(
        {"name": name, "url": f"https://example.com/{name}", "expected_status": expected_status}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response_code", "expected_code", "status"),
    [(200, 200, HealthStatus.HEALTHY), (503, 503, HealthStatus.HEALTHY),
     (503, 200, HealthStatus.UNHEALTHY)],
)
async def test_response_matching(
    response_code: int, expected_code: int, status: HealthStatus
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://example.com/api"
        assert request.extensions["timeout"]["read"] == 2.5
        return httpx.Response(response_code)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await check_service_async(make_service(expected_status=expected_code), client, 2.5)

    assert result.service_name == "api"
    assert result.status == status
    assert result.status_code == response_code
    assert result.error is None
    assert result.latency_ms >= 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("exception_type", "status"),
    [(httpx.ReadTimeout, HealthStatus.TIMEOUT),
     (httpx.ConnectError, HealthStatus.CONNECTION_ERROR),
     (httpx.RemoteProtocolError, HealthStatus.REQUEST_ERROR)],
)
async def test_request_errors(
    exception_type: type[httpx.RequestError], status: HealthStatus
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise exception_type("", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await check_service_async(make_service(), client, 1.0)

    assert result.status == status
    assert result.status_code is None
    assert result.error
    assert result.latency_ms >= 0


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [False, True], ids=["response", "timeout"])
async def test_latency_in_milliseconds(monkeypatch: pytest.MonkeyPatch, fails: bool) -> None:
    times: Iterator[float] = iter([10.0, 10.25])
    monkeypatch.setattr("healthcheck_cli.async_checker.perf_counter", lambda: next(times))

    async def handler(request: httpx.Request) -> httpx.Response:
        if fails:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await check_service_async(make_service(), client, 1.0)

    assert result.latency_ms == pytest.approx(250.0)


@pytest.mark.asyncio
async def test_overlap_limit_and_input_order() -> None:
    two_entered = asyncio.Event()
    release = asyncio.Event()
    second_finished = asyncio.Event()
    active = 0
    maximum = 0
    entered: list[str] = []
    completed: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, maximum
        active += 1
        maximum = max(maximum, active)
        entered.append(request.url.path)
        try:
            if len(entered) == 2:
                two_entered.set()
            await release.wait()
            if request.url.path == "/first":
                await second_finished.wait()
            completed.append(request.url.path)
            if request.url.path == "/second":
                second_finished.set()
            return httpx.Response(200)
        finally:
            active -= 1

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        task = asyncio.create_task(check_services_async(
            [make_service("first"), make_service("second"), make_service("third")],
            client, timeout=1.0, concurrency=2,
        ))
        try:
            await asyncio.wait_for(two_entered.wait(), timeout=2)
            assert len(entered) == 2
        finally:
            release.set()
        results = await asyncio.wait_for(task, timeout=2)
        assert not client.is_closed

    assert maximum == 2
    assert completed.index("/second") < completed.index("/first")
    assert [result.service_name for result in results] == ["first", "second", "third"]


@pytest.mark.asyncio
async def test_batch_continues_after_timeout() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/first":
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await check_services_async(
            [make_service("first"), make_service("second")], client, 1.0, 1
        )

    assert [result.status for result in results] == [HealthStatus.TIMEOUT, HealthStatus.HEALTHY]


@pytest.mark.asyncio
async def test_cancellation_propagates() -> None:
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        task = asyncio.create_task(check_services_async([make_service()], client, 1.0, 1))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
        finally:
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert stopped.is_set()


@pytest.mark.asyncio
@pytest.mark.parametrize("concurrency", [0, -1])
async def test_invalid_concurrency(concurrency: int) -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(ValueError, match="concurrency"):
            await check_services_async([], client, 1.0, concurrency)


@pytest.mark.asyncio
async def test_empty_services() -> None:
    async with httpx.AsyncClient() as client:
        assert await check_services_async([], client, 1.0, 1) == []
