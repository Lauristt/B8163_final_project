"""Module entry point; guard spawning on macOS, Windows and Linux."""

from .cli import main


if __name__ == '__main__':
    raise SystemExit(main())
