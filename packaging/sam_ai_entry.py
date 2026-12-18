"""Frozen entry point: double-click opens overlay, args go to CLI."""
import sys
from sam_ai.cli import main

if __name__ == "__main__":
    sys.argv = [sys.argv[0]] + (sys.argv[1:] or ["overlay"])
    raise SystemExit(main())
