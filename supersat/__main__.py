"""Run the local server: ``python -m supersat`` (or the ``super-sat`` command)."""

from __future__ import annotations

import argparse


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="super-sat", description="Super SAT local server")
    parser.add_argument("--port", type=int, default=18801)
    args = parser.parse_args()
    # Bound to this computer only. Never 0.0.0.0: the app has no sign-in, so it must not be reachable from the network.
    uvicorn.run("supersat.server:create_app", factory=True, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
