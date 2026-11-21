"""Settings from ``config/app.toml`` (or ``$NOTIFY_CONFIG``).

The environment variables in ``ENV_OVERRIDES`` override single settings.
Relative paths are resolved against the repository root (the parent of the
directory holding the config file).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "app.toml"

ENV_OVERRIDES = {
    "COURIER_RELAY_URL": ("courier", "relay_url"),
    "NOTIFY_SPOOL_DIR": ("spool", "incoming"),
    "NOTIFY_DB_PATH": ("db", "path"),
    "NOTIFY_TEMPLATES_DIR": ("templates", "dir"),
    "NOTIFY_OPTOUT_FILE": ("optout", "path"),
}


class ConfigError(Exception):
    """The configuration file is missing, malformed or incomplete."""


@dataclass(frozen=True)
class Settings:
    relay_url: str
    api_key: str
    timeout: float
    max_attempts: int
    backoff_base: float
    batch_size: int
    spool_dir: Path
    processed_dir: Path
    db_path: Path
    templates_dir: Path
    optout_path: Path
    poll_interval: float


def load_settings(path: str | os.PathLike | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Load settings from ``path`` and apply environment overrides."""
    environ = os.environ if environ is None else environ
    path = Path(path or environ.get("NOTIFY_CONFIG") or DEFAULT_CONFIG)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from None
    for var, (section, key) in ENV_OVERRIDES.items():
        if environ.get(var):
            data.setdefault(section, {})[key] = environ[var]

    base = path.resolve().parent.parent
    resolve = lambda value: Path(value) if Path(value).is_absolute() else base / value  # noqa: E731

    courier = data.get("courier", {})
    try:
        incoming = resolve(data["spool"]["incoming"])
        return Settings(
            relay_url=str(courier["relay_url"]).rstrip("/"),
            api_key=str(courier["api_key"]),
            timeout=float(courier.get("timeout", 10)),
            max_attempts=int(courier.get("max_attempts", 5)),
            backoff_base=float(courier.get("backoff_base", 0.5)),
            batch_size=int(courier.get("batch_size", 50)),
            spool_dir=incoming,
            processed_dir=incoming.parent / "processed",
            db_path=resolve(data["db"]["path"]),
            templates_dir=resolve(data.get("templates", {}).get("dir", "templates")),
            optout_path=resolve(data.get("optout", {}).get("path", "config/optout.txt")),
            poll_interval=float(data.get("worker", {}).get("poll_interval", 5)),
        )
    except KeyError as exc:
        raise ConfigError(f"missing setting {exc} in {path}") from None
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"invalid setting in {path}: {exc}") from None
