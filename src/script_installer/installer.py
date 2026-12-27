"""Core install, uninstall, and status operations."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from .manifest import ScriptManifest
from .platform_utils import PlatformPaths
from .runners import prepare_runner
from .shim import create_shim, remove_shim
from .state import InstalledRecord, load_state, save_state


class InstallError(RuntimeError):
    """Raised when installing or uninstalling a script fails."""


def install_script(
    manifest: ScriptManifest,
    paths: PlatformPaths,
    force: bool = False,
) -> InstalledRecord:
    """Install a script from its manifest into paths.data_dir and expose a shim in paths.bin_dir."""
    if not manifest.supports_os(paths.os_name):
        raise InstallError(
            f"Script '{manifest.name}' does not support OS '{paths.os_name}' "
            f"(supported: {', '.join(manifest.platforms)})."
        )

    state = load_state(paths.state_file)
    if manifest.name in state and not force:
        raise InstallError(
            f"Script '{manifest.name}' is already installed (use --force to reinstall)."
        )

    install_dir = paths.data_dir / "scripts" / manifest.name
    if install_dir.exists():
        shutil.rmtree(install_dir)
    if manifest.single_file:
        install_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(manifest.entrypoint_path, install_dir / manifest.entrypoint)
    else:
        install_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(manifest.source_dir, install_dir)

    try:
        command = prepare_runner(manifest, install_dir, paths.os_name)
        shim_path = create_shim(manifest.name, command, paths.bin_dir, paths.os_name)
    except Exception:
        if install_dir.exists():
            shutil.rmtree(install_dir)
        raise

    record = InstalledRecord(
        name=manifest.name,
        version=manifest.version,
        runner=manifest.runner,
        install_dir=str(install_dir),
        shim_path=str(shim_path),
        installed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    state[manifest.name] = record
    save_state(paths.state_file, state)
    return record


def uninstall_script(name: str, paths: PlatformPaths) -> bool:
    """Uninstall a script by name. Returns True if it was installed, False otherwise."""
    state = load_state(paths.state_file)
    record = state.pop(name, None)
    if record is None:
        return False

    remove_shim(Path(record.shim_path))
    install_dir = Path(record.install_dir)
    if install_dir.exists():
        shutil.rmtree(install_dir)

    save_state(paths.state_file, state)
    return True
