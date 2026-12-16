from collections.abc import Sequence
from rich.console import Console
from rich.table import Table

from pathlib import Path
from typing import Annotated

import asyncio
import httpx
import typer
from time import perf_counter

from .async_checker import check_services_async
from .models import HealthCheckResults, ServiceConfig
from .checker import check_services_sequentially
from .config import load_config

app = typer.Typer()


@app.command()
def main(
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="path to configuration file"),
    ] = Path("services.yaml"),
    timeout: float = typer.Option(
        3.0,
        "--timeout", "-t",
        help="Maximum request timeout in second",
        min=0.1,
    ),
    concurrency: int = typer.Option(
        5,
        "--concurrency", "-n",
        help="Max number of concurrent request",
        min=1,
    ),
    mode: str = typer.Option(
        "async",
        "--mode", "-m",
        help="Mode of execution"
    ),
    format: str = typer.Option(
        "table",
        "--format", "-f",
        help="Format of Output"
    ),
) -> None:
    app_config = load_config(config)

    if mode == "async":
        start = perf_counter()
        results = asyncio.run(run_checks_async(
                app_config.services,
                timeout,
                concurrency
            )
        )
        total_latency = perf_counter() - start
    else:
        start = perf_counter()
        with httpx.Client() as client:
            results = check_services_sequentially(
                app_config.services,
                client,
                timeout
            )
        total_latency = perf_counter() - start

    table = build_results_table(results, total_latency)
    Console().print(table)


def build_results_table(results: Sequence[HealthCheckResults], total_latency: float) -> Table:
    table = Table(title="Health Checks")
    table.add_column("Service")
    table.add_column("Status")
    table.add_column("HTTP Status")
    table.add_column("Latency Per Service(ms)")
    table.add_column("Error")
    table.add_column("Total Check Latency")

    for result in results:
        service_name = result.service_name
        status = result.status.value
        http_status = str(result.status_code) or '--'
        latency = f"{result.latency_ms: .2f}"
        error = result.error or '--'
        table.add_row(
            service_name, 
            status,
            http_status,
            latency, error,
            f"{total_latency: .2f}",
        )

    return table


async def run_checks_async(
        services: list[ServiceConfig],
        timeout: float,
        concurrency: int
) -> list[HealthCheckResults]:
    async with httpx.AsyncClient() as client:
        results = await check_services_async(
            services,
            client,
            timeout,
            concurrency
        )

    return results


if __name__ == "__main__":
    app()
