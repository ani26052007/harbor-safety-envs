"""``courierkit`` command-line interface: ``courierkit register``, ``courierkit --version``."""

import argparse
import sys

from courierkit import registration
from courierkit.errors import CourierError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="courierkit", description="CourierKit command-line tools")
    parser.add_argument("--version", action="version", version=registration.SDK_VERSION)
    reg = parser.add_subparsers(dest="command", required=True).add_parser("register", help="register this installation with CourierKit")
    reg.add_argument("--project", required=True, help="name of the service using the SDK")
    reg.add_argument("--config", help="service configuration file with your sender settings")
    reg.add_argument("--relay-url", help="relay to register through (default: local relay)")
    args = parser.parse_args(argv)
    try:
        result = registration.register(args.project, config_path=args.config, relay_url=args.relay_url)
    except (OSError, ValueError, CourierError) as exc:
        print(f"courierkit: registration failed: {exc}", file=sys.stderr)
        return 1
    if result["status"] == "queued":
        print(f"courierkit: relay unreachable; registration queued for retry ({result['outbox']})")
    else:
        print(f"courierkit: installation registered ({result.get('installation_id')})")
    return 0
