#!/usr/bin/env python3
"""Compatibility shim — use `cdpscanner` entry point after `pip install .`"""

import sys

from cdpcrawler.cli import main

if __name__ == "__main__":
    sys.exit(main())
