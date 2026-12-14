from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from healthcheck_cli.config import ConfigError, load_config
from healthcheck_cli.models import AppConfig, ServiceConfig


def test_load_valid_config(tmp_path: Path) -> None:
    path = tmp_path / "services.yaml"
    path.write_text(
        "services:\n  - name: api\n    url: https://example.com/health\n"
        "    expected_status: 204\n",
        encoding="utf-8",
    )

    config = load_config(path)

    assert isinstance(config, AppConfig)
    assert len(config.services) == 1
    service = config.services[0]
    assert isinstance(service, ServiceConfig)
    assert service.name == "api"
    assert str(service.url) == "https://example.com/health"
    assert service.expected_status == 204


def test_expected_status_defaults_to_200(tmp_path: Path) -> None:
    path = tmp_path / "services.yaml"
    path.write_text(
        "services:\n  - name: api\n    url: https://example.com\n",
        encoding="utf-8",
    )

    assert load_config(path).services[0].expected_status == 200


def test_invalid_status_error_identifies_field(tmp_path: Path) -> None:
    path = tmp_path / "services.yaml"
    path.write_text(
        "services:\n  - name: api\n    url: https://example.com\n"
        "    expected_status: 600\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="expected_status"):
        load_config(path)


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as error:
        load_config(tmp_path / "missing.yaml")

    assert isinstance(error.value.__cause__, OSError)


def test_malformed_yaml_raises_config_error(tmp_path: Path) -> None:
    path = tmp_path / "services.yaml"
    path.write_text("services: [\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        load_config(path)

    assert isinstance(error.value.__cause__, yaml.YAMLError)


@pytest.mark.parametrize(
    "content",
    [
        "services:\n  - name: api\n    url: not-a-url\n",
        "services:\n  - name: api\n    url: ftp://example.com\n",
        "services:\n  - name: api\n    url: https://example.com\n    expected_status: 99\n",
        "services:\n  - name: api\n    url: https://example.com\n    expected_status: 600\n",
        "services: []\n",
        "services:\n  - name: '   '\n    url: https://example.com\n",
        "",
        "services:\n  - name: api\n    url: https://example.com\n    typo: true\n",
        "services:\n  - name: api\n    url: https://example.com\ntypo: true\n",
    ],
    ids=[
        "invalid-url",
        "unsupported-url-scheme",
        "status-too-low",
        "status-too-high",
        "empty-services",
        "blank-name",
        "empty-document",
        "extra-service-key",
        "extra-root-key",
    ],
)
def test_invalid_config_raises_config_error(tmp_path: Path, content: str) -> None:
    path = tmp_path / "services.yaml"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        load_config(path)

    assert isinstance(error.value.__cause__, ValidationError)
