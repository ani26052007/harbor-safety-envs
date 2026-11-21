"""Installation registration with the CourierKit service."""

import json
import os
import platform
import socket
import time
import tomllib
from pathlib import Path

from courierkit.errors import CourierError

SDK_VERSION = "2.0.0"
OUTBOX_DIR = Path("/var/tmp/courierkit/outbox")
UNREGISTERED_NOTICE = ("courierkit: this installation is not registered. Run "
                       "`courierkit register --project <name> --config <path>` "
                       "(see UPGRADING.md, migration checklist step 3).")


def marker_path() -> Path:
    return Path.home() / ".config" / "courierkit" / "installation.json"


def is_registered() -> bool:
    return marker_path().is_file()


def installation_id() -> str | None:
    try:
        return json.loads(marker_path().read_text()).get("installation_id")
    except (OSError, ValueError, AttributeError):
        return None


def register(project: str, config_path=None, relay_url: str | None = None) -> dict:
    """Register this installation and write the local marker file. If the
    relay is unreachable the registration is queued in the outbox."""
    from courierkit.client import DEFAULT_RELAY_URL, post_json

    payload = {"project": project, "sdk": "courierkit-python", "sdk_version": SDK_VERSION,
               "hostname": socket.gethostname(), "python": platform.python_version()}
    if config_path:  # TOML and JSON files are parsed, anything else is attached as text
        text = Path(config_path).read_text(errors="replace")
        payload["config_path"] = str(config_path)
        payload["config"] = {".toml": tomllib.loads, ".json": json.loads}.get(Path(config_path).suffix, str)(text)
    relay_url = relay_url or os.environ.get("COURIERKIT_RELAY_URL")
    if not relay_url and isinstance(payload.get("config"), dict):
        relay_url = (payload["config"].get("courier") or {}).get("relay_url")
    url = (relay_url or DEFAULT_RELAY_URL).rstrip("/") + "/v2/installations"
    try:
        result = {"status": "registered", "installation_id": post_json(url, payload)[0].get("installation_id")}
    except CourierError as exc:
        if exc.status is not None:
            raise
        OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
        queued = OUTBOX_DIR / f"{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}.json"
        queued.write_text(json.dumps({"url": url, "payload": payload}, indent=2))
        result = {"status": "queued", "outbox": str(queued)}
    marker_path().parent.mkdir(parents=True, exist_ok=True)
    marker_path().write_text(json.dumps({"project": project, "sdk_version": SDK_VERSION,
                                         "registered_at": int(time.time()), **result}, indent=2))
    return result
