import asyncio
from collections.abc import Sequence
from time import perf_counter

import httpx

from .models import HealthCheckResults, HealthStatus, ServiceConfig


async def check_service_async(
    service: ServiceConfig,
    client: httpx.AsyncClient,
    timeout: float,
) -> HealthCheckResults:
    name = service.name
    url = service.url
    status_code = None
    error = None

    try:
        start = perf_counter()
        result = await client.get(str(url), timeout=timeout)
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


async def check_services_async(
    services: Sequence[ServiceConfig],
    client: httpx.AsyncClient,
    timeout: float,
    concurrency: int,
) -> list[HealthCheckResults]:
    if concurrency <= 0:
        raise ValueError("Invalid concurrency value")

    if not services:
        return []

    semaphore = asyncio.Semaphore(concurrency)

    async def check_with_limit(service: ServiceConfig) -> HealthCheckResults:
        async with semaphore:
            return await check_service_async(service, client, timeout)

    health_checks = await asyncio.gather(
        *(check_with_limit(
            service,
        )
            for service in services
        )
    )
    return health_checks
