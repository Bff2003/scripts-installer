"""Runner preparation and command resolution for supported script types."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import venv
from pathlib import Path

from .manifest import ScriptManifest


class RunnerError(RuntimeError):
    """Raised when a script's runtime requirements cannot be satisfied."""


def _venv_python(venv_dir: Path, os_name: str) -> Path:
    if os_name == "windows":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _find_powershell() -> str:
    for candidate in ("pwsh", "powershell"):
        found = shutil.which(candidate)
        if found:
            return found
    raise RunnerError("PowerShell ('pwsh' or 'powershell') was not found in PATH.")


def prepare_runner(manifest: ScriptManifest, install_dir: Path, os_name: str) -> list[str]:
    """Prepare the runtime environment for an installed script and return its launch command."""
    for binary in manifest.requires_bin:
        if not shutil.which(binary):
            raise RunnerError(f"Required system command '{binary}' not found in PATH.")

    entrypoint = install_dir / manifest.entrypoint
    runner = manifest.runner

    if runner == "python":
        if manifest.isolated_venv or manifest.dependencies:
            venv_dir = install_dir / ".venv"
            venv.create(venv_dir, with_pip=bool(manifest.dependencies))
            python_bin = _venv_python(venv_dir, os_name)
            if manifest.dependencies:
                subprocess.run(
                    [str(python_bin), "-m", "pip", "install", "--quiet", *manifest.dependencies],
                    check=True,
                )
        else:
            python_bin = Path(sys.executable)
        return [str(python_bin), str(entrypoint), *manifest.args]

    if runner in ("bash", "sh"):
        shell_bin = shutil.which(runner)
        if not shell_bin:
            raise RunnerError(f"Shell '{runner}' was not found in PATH.")
        if os_name != "windows":
            mode = entrypoint.stat().st_mode
            entrypoint.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return [shell_bin, str(entrypoint), *manifest.args]

    if runner in ("powershell", "pwsh"):
        ps_bin = _find_powershell() if runner == "powershell" else (shutil.which("pwsh") or _find_powershell())
        return [ps_bin, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(entrypoint), *manifest.args]

    if runner == "binary":
        if os_name != "windows":
            mode = entrypoint.stat().st_mode
            entrypoint.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return [str(entrypoint), *manifest.args]

    raise RunnerError(f"Unsupported runner '{runner}'. Supported: python, bash, sh, powershell, pwsh, binary.")


def check_runner_available(runner: str) -> tuple[bool, str]:
    """Return (available, detail) for diagnostics."""
    if runner == "python":
        return True, sys.executable
    if runner in ("bash", "sh", "pwsh"):
        path = shutil.which(runner)
        return (True, path) if path else (False, "not found in PATH")
    if runner == "powershell":
        for candidate in ("pwsh", "powershell"):
            path = shutil.which(candidate)
            if path:
                return True, path
        return False, "not found in PATH"
    return False, f"unknown runner '{runner}'"
