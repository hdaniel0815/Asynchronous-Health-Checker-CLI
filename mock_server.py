import asyncio
from fastapi import FastAPI, Response

app = FastAPI()


@app.get("/healthy")
async def healthy() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/unhealthy", status_code=503)
async def unhealthy() -> dict[str, str]:
    return {"detail": "unhealthy"}


@app.get("/slow")
async def slow() -> dict[str, str]:
    await asyncio.sleep(5)
    return {"status": "healthy"}


@app.get("/delayed")
async def delayed() -> dict[str, str]:
    await asyncio.sleep(1)
    return {"status": "healthy"}


@app.get("/unauthorized", status_code=401)
async def unauthorized() -> dict[str, str]:
    return {"detail": "unauthorized"}


@app.get("/malformed")
async def malformed() -> Response:
    return Response(
        content='{"status": broken}',
        media_type="application/json",
    )


