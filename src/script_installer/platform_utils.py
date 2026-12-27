"""OS detection, standard user paths, and PATH inspection helpers."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlatformPaths:
    """Resolved installation and data directories for the current OS."""

    os_name: str
    bin_dir: Path
    data_dir: Path
    state_file: Path


def get_os_name() -> str:
    """Return normalized OS identifier: 'linux' or 'windows'."""
    system = platform.system().lower()
    if system.startswith("win"):
        return "windows"
    if system == "linux":
        return "linux"
    raise RuntimeError(f"Unsupported OS '{platform.system()}'. Only Linux and Windows are supported.")


def get_default_paths(
    bin_dir: Path | None = None,
    data_dir: Path | None = None,
) -> PlatformPaths:
    """Resolve OS-appropriate user bin and data directories without requiring root."""
    os_name = get_os_name()
    home = Path.home()

    if bin_dir is None:
        if os_name == "windows":
            local_app_data = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
            resolved_bin = local_app_data / "Programs" / "scripts-installer" / "bin"
        else:
            xdg_bin = os.environ.get("XDG_BIN_HOME")
            resolved_bin = Path(xdg_bin) if xdg_bin else home / ".local" / "bin"
    else:
        resolved_bin = bin_dir.expanduser().resolve()

    if data_dir is None:
        if os_name == "windows":
            local_app_data = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
            resolved_data = local_app_data / "scripts-installer"
        else:
            xdg_data = os.environ.get("XDG_DATA_HOME")
            base_data = Path(xdg_data) if xdg_data else home / ".local" / "share"
            resolved_data = base_data / "scripts-installer"
    else:
        resolved_data = data_dir.expanduser().resolve()

    return PlatformPaths(
        os_name=os_name,
        bin_dir=resolved_bin,
        data_dir=resolved_data,
        state_file=resolved_data / "installed.json",
    )


def is_in_path(directory: Path) -> bool:
    """Check whether the given directory is present in the current PATH."""
    target = os.path.normcase(os.path.normpath(str(directory.expanduser().resolve())))
    path_env = os.environ.get("PATH", "")
    for entry in path_env.split(os.pathsep):
        if not entry:
            continue
        normalized = os.path.normcase(os.path.normpath(str(Path(entry).expanduser())))
        if normalized == target:
            return True
    return False


def format_path_instructions(bin_dir: Path, os_name: str | None = None) -> str:
    """Return OS-specific instructions to add bin_dir to PATH."""
    current_os = os_name or get_os_name()
    if current_os == "windows":
        return (
            f'Add "{bin_dir}" to your User PATH:\n'
            f'  PowerShell: [Environment]::SetEnvironmentVariable("Path", $env:Path + ";{bin_dir}", "User")'
        )
    shell_rc = "~/.zshrc" if "zsh" in os.environ.get("SHELL", "") else "~/.bashrc"
    return (
        f'Add "{bin_dir}" to your PATH in {shell_rc}:\n'
        f'  export PATH="{bin_dir}:$PATH"'
    )
