"""Run the local server: ``python -m supertutor`` (or the ``super-tutor`` command)."""

from __future__ import annotations

import argparse


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="super-tutor", description="Super Tutor local server")
    parser.add_argument("--port", type=int, default=18801)
    args = parser.parse_args()
    # Bound to this computer only. Never 0.0.0.0: the app has no sign-in, so it must not be reachable from the network.
    from supertutor.server import create_app
    from supertutor.shellpath import add_user_bin_dirs

    add_user_bin_dirs()  # opened from Finder, PATH lacks the folders where `claude` and friends are installed
    # Passed as an object (not an import string) so the frozen, double-clickable build does not need to import by name.
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
