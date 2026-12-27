"""Cross-platform executable wrapper (shim) generation."""

from __future__ import annotations

import shlex
import stat
from pathlib import Path


def create_shim(name: str, command: list[str], bin_dir: Path, os_name: str) -> Path:
    """Create an executable wrapper in bin_dir that forwards arguments to command."""
    bin_dir.mkdir(parents=True, exist_ok=True)

    if os_name == "windows":
        shim_path = bin_dir / f"{name}.cmd"
        quoted = " ".join(f'"{part}"' for part in command)
        content = f"@echo off\r\n{quoted} %*\r\n"
        shim_path.write_text(content, encoding="utf-8")
        return shim_path

    shim_path = bin_dir / name
    quoted = " ".join(shlex.quote(part) for part in command)
    content = f"#!/usr/bin/env sh\nexec {quoted} \"$@\"\n"
    shim_path.write_text(content, encoding="utf-8")
    shim_path.chmod(0o755)
    return shim_path


def remove_shim(shim_path: Path) -> None:
    """Delete a wrapper script if it exists."""
    if shim_path.is_file() or shim_path.is_symlink():
        shim_path.unlink()
