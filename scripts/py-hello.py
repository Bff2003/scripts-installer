#!/usr/bin/env python3
"""Simple cross-platform example script."""

import platform
import sys


def main() -> None:
    name = " ".join(sys.argv[1:]) or "world"
    print(f"Hello, {name}!")
    print(f"OS: {platform.system()} {platform.release()} | Python: {platform.python_version()}")


if __name__ == "__main__":
    main()
