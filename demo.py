# /// script
# requires-python = ">=3.10"
# dependencies = ["python-healthcheck[flask]"]
# [tool.uv.sources]
# python-healthcheck = { path = "." }
# ///
"""Run with uv run demo.py. All three dependencies are simulated."""

import sys

from healthcheck.cli import main

if __name__ == "__main__":
    main(["demo", *sys.argv[1:]])
