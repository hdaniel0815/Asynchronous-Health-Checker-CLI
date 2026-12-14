from time import perf_counter

import httpx

from .models import HealthCheckResults, HealthStatus, ServiceConfig


# function takes in a serviceconfig(name, url, expected_status), http session, and a timeout value
def check_service(
    service: ServiceConfig,
    client: httpx.Client,
    timeout: float,
) -> HealthCheckResults:
    name = service.name
    url = service.url

    # client.get() might cause an exception so set status_code to None as default
    # no error might get caught so do the same
    status_code = None
    error = None
    # there might be network or HTTP errors so this block need a timeout, e.g. timeout errors, DNS fails, 4xx/5xx responses
    # wrap in try/except to catch
    try:
        start = perf_counter()
        result = client.get(str(url), timeout=timeout)
    except httpx.TimeoutException as te:
        error = f"Timeout occurred ({type(te).__name__}): {te!r}"
        srv_status = HealthStatus.TIMEOUT
    except httpx.ConnectError as ce:
        error = f"Connection Error ({type(ce).__name__}): {ce!r}"
        srv_status = HealthStatus.CONNECTION_ERROR
    except httpx.RequestError as re:
        error = f"Request Error ({type(re).__name__}): {re!r}"
        srv_status = HealthStatus.REQUEST_ERROR
    else:
        status_code = result.status_code
        if status_code == service.expected_status:
            srv_status = HealthStatus.HEALTHY
        else:
            srv_status = HealthStatus.UNHEALTHY

    latency_ms = (perf_counter() - start) * 1000

    return HealthCheckResults(
        service_name=name,
        status=srv_status,
        status_code=status_code,
        latency_ms=latency_ms,
        error=error
    )


def check_services_sequentially(
    services: list[ServiceConfig],
    client: httpx.Client,
    timeout: float,
) -> list[HealthCheckResults]:
    health_checks = []
    for service in services:
        health_checks.append(check_service(service, client, timeout))

    return health_checks
