from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    url: HttpUrl
    expected_status: int = Field(
        default=200, ge=100, le=599
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    services: list[ServiceConfig] = Field(min_length=1)


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    TIMEOUT = "timeout"
    CONNECTION_ERROR = "connection_error"
    REQUEST_ERROR = "request_error"


class HealthCheckResults(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_name: str
    status: HealthStatus
    status_code: int | None
    latency_ms: float
    error: str | None
