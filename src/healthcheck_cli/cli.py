from pathlib import Path
from typing import Annotated

import typer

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
    print(config, timeout, concurrency, mode, format)


if __name__ == "__main__":
    app()
