#!/usr/bin/env python3
"""Compatibility shim — use `cdpcrawler-graph` entry point after `pip install .`"""

import sys

from cdpcrawler.graph import main

if __name__ == "__main__":
    sys.exit(main())
