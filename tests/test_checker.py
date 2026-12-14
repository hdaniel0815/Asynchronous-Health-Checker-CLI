from collections.abc import Iterator

import httpx
import pytest

from healthcheck_cli.checker import check_service, check_services_sequentially
from healthcheck_cli.models import HealthStatus, ServiceConfig


def service(name: str = "api", expected_status: int = 200) -> ServiceConfig:
    return ServiceConfig.model_validate(
        {"name": name, "url": f"https://example.com/{name}", "expected_status": expected_status}
    )


@pytest.mark.parametrize(
    ("response_code", "expected_code", "status"),
    [
        (200, 200, HealthStatus.HEALTHY),
        (503, 503, HealthStatus.HEALTHY),
        (503, 200, HealthStatus.UNHEALTHY),
    ],
)
def test_response_status_matching(
    response_code: int, expected_code: int, status: HealthStatus
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://example.com/api"
        assert request.extensions["timeout"]["read"] == 2.5
        return httpx.Response(response_code)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = check_service(service(expected_status=expected_code), client, timeout=2.5)

    assert result.service_name == "api"
    assert result.status == status
    assert result.status_code == response_code
    assert result.error is None
    assert result.latency_ms >= 0


@pytest.mark.parametrize(
    ("exception_type", "status"),
    [
        (httpx.ReadTimeout, HealthStatus.TIMEOUT),
        (httpx.ConnectError, HealthStatus.CONNECTION_ERROR),
        (httpx.RemoteProtocolError, HealthStatus.REQUEST_ERROR),
    ],
)
def test_request_failures(
    exception_type: type[httpx.RequestError], status: HealthStatus
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exception_type("", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = check_service(service(), client, timeout=1.0)

    assert result.status == status
    assert result.status_code is None
    assert result.error
    assert result.latency_ms >= 0


@pytest.mark.parametrize("fails", [False, True], ids=["response", "timeout"])
def test_latency_is_measured_in_milliseconds(
    monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    times: Iterator[float] = iter([10.0, 10.25])
    monkeypatch.setattr("healthcheck_cli.checker.perf_counter", lambda: next(times))

    def handler(request: httpx.Request) -> httpx.Response:
        if fails:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = check_service(service(), client, timeout=1.0)

    assert result.latency_ms == pytest.approx(250.0)


def test_sequential_checks_continue_after_failure() -> None:
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(request.url.path)
        if request.url.path == "/first":
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = check_services_sequentially(
            [service("first"), service("second")], client, timeout=1.0
        )

    assert visited == ["/first", "/second"]
    assert [result.service_name for result in results] == ["first", "second"]
    assert [result.status for result in results] == [HealthStatus.TIMEOUT, HealthStatus.HEALTHY]
