from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import AppConfig


class ConfigError(Exception):
    """For application configuration issues"""


def load_config(path: Path) -> AppConfig:
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = yaml.safe_load(file)
    except OSError as e:
        raise ConfigError("Failed to load application config") from e
    except yaml.YAMLError as e:
        raise ConfigError("Bad YAML File") from e

    try:
        config = AppConfig.model_validate(data)
    except ValidationError as e:
        raise ConfigError(f"YAML data could not be validated: {e}") from e

    return config
