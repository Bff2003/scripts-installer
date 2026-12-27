"""Manifest loading and auto-discovery for loose scripts, executables, and folders."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

VALID_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
SUPPORTED_PLATFORMS = {"all", "linux", "windows"}
IGNORED_FILES = {"readme.md", "requirements.txt", "manifest.json", ".ds_store", ".gitkeep"}

EXT_TO_RUNNER = {
    ".py": ("python", ("all",)),
    ".sh": ("bash", ("linux",)),
    ".bash": ("bash", ("linux",)),
    ".ps1": ("powershell", ("all",)),
    ".exe": ("binary", ("windows",)),
}


class ManifestError(ValueError):
    """Raised when a script manifest or auto-detected script is invalid."""


@dataclass(frozen=True)
class ScriptManifest:
    """Metadata describing an installable script in the catalog."""

    name: str
    description: str
    version: str
    runner: str
    entrypoint: str
    source_dir: Path
    platforms: tuple[str, ...] = ("all",)
    dependencies: tuple[str, ...] = ()
    requires_bin: tuple[str, ...] = ()
    isolated_venv: bool = False
    single_file: bool = False
    args: tuple[str, ...] = field(default_factory=tuple)

    @property
    def entrypoint_path(self) -> Path:
        """Return the resolved path to the script entrypoint."""
        return (self.source_dir / self.entrypoint).resolve()

    def supports_os(self, os_name: str) -> bool:
        """Return True if this script supports the given OS."""
        return "all" in self.platforms or os_name in self.platforms


def _read_shebang(file_path: Path) -> str:
    try:
        with file_path.open("rb") as fh:
            first_line = fh.readline(256)
        if first_line.startswith(b"#!"):
            return first_line[2:].decode("utf-8", errors="ignore").strip().lower()
    except OSError:
        pass
    return ""


def _infer_runner(file_path: Path) -> tuple[str, tuple[str, ...]] | None:
    """Infer (runner, platforms) from extension, shebang, or executable bit."""
    suffix = file_path.suffix.lower()
    shebang = _read_shebang(file_path)

    if suffix in EXT_TO_RUNNER:
        runner, platforms = EXT_TO_RUNNER[suffix]
        if suffix == ".sh" and shebang.endswith("/sh"):
            return "sh", ("linux",)
        return runner, platforms

    if shebang:
        if "python" in shebang:
            return "python", ("all",)
        if "bash" in shebang:
            return "bash", ("linux",)
        if "sh" in shebang.replace("/", " ").split():
            return "sh", ("linux",)
        if "pwsh" in shebang or "powershell" in shebang:
            return "powershell", ("all",)

    if not suffix and os.access(file_path, os.X_OK):
        return "binary", ("all",)

    return None


def _read_requirements(folder: Path) -> tuple[str, ...]:
    req_file = folder / "requirements.txt"
    if not req_file.is_file():
        return ()
    deps: list[str] = []
    for line in req_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            deps.append(line)
    return tuple(deps)


def _infer_folder_entrypoint(folder: Path) -> Path | None:
    """Find the main script/executable inside a folder without manifest.json."""
    name = folder.name
    candidates = [
        f"main{ext}" for ext in (".py", ".sh", ".ps1")
    ] + [
        f"run{ext}" for ext in (".py", ".sh", ".ps1")
    ] + [
        f"{name}{ext}" for ext in (".py", ".sh", ".ps1", ".exe", "")
    ]

    for rel in candidates:
        candidate = folder / rel
        if candidate.is_file() and _infer_runner(candidate) is not None:
            return candidate

    detected = [
        p for p in sorted(folder.iterdir())
        if p.is_file() and p.name.lower() not in IGNORED_FILES and _infer_runner(p) is not None
    ]
    if len(detected) == 1:
        return detected[0]
    return None


def _manifest_from_file(file_path: Path, name: str, single_file: bool, deps: tuple[str, ...] = ()) -> ScriptManifest | None:
    inferred = _infer_runner(file_path)
    if inferred is None:
        return None
    runner, platforms = inferred
    return ScriptManifest(
        name=name,
        description=f"{runner} script ({file_path.name})",
        version="0.1.0",
        runner=runner,
        entrypoint=file_path.name,
        source_dir=file_path.parent.resolve(),
        platforms=platforms,
        dependencies=deps,
        isolated_venv=bool(deps),
        single_file=single_file,
    )


def load_manifest(script_dir: Path) -> ScriptManifest:
    """Load and validate manifest.json from a script directory."""
    manifest_path = script_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ManifestError(f"Missing manifest.json in {script_dir}")

    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Invalid JSON in {manifest_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ManifestError(f"Manifest must be a JSON object: {manifest_path}")

    for required in ("name", "runner", "entrypoint"):
        if not raw.get(required) or not isinstance(raw[required], str):
            raise ManifestError(f"Manifest {manifest_path} missing valid '{required}' field")

    name = raw["name"].strip()
    if not VALID_NAME_RE.match(name):
        raise ManifestError(f"Invalid script name '{name}' in {manifest_path}")

    platforms_raw = raw.get("platforms", ["all"])
    if not isinstance(platforms_raw, list) or not all(isinstance(p, str) for p in platforms_raw):
        raise ManifestError(f"'platforms' must be a list of strings in {manifest_path}")
    platforms = tuple(p.lower() for p in platforms_raw) or ("all",)
    unknown_platforms = set(platforms) - SUPPORTED_PLATFORMS
    if unknown_platforms:
        raise ManifestError(f"Unknown platforms {sorted(unknown_platforms)} in {manifest_path}")

    entrypoint_path = (script_dir / raw["entrypoint"]).resolve()
    try:
        entrypoint_path.relative_to(script_dir.resolve())
    except ValueError as exc:
        raise ManifestError(f"Entrypoint escapes script directory in {manifest_path}") from exc
    if not entrypoint_path.is_file():
        raise ManifestError(f"Entrypoint '{raw['entrypoint']}' not found in {script_dir}")

    dependencies = tuple(str(d) for d in raw.get("dependencies", []))
    requires_bin = tuple(str(b) for b in raw.get("requires_bin", []))
    args = tuple(str(a) for a in raw.get("args", []))

    return ScriptManifest(
        name=name,
        description=str(raw.get("description", "")),
        version=str(raw.get("version", "0.1.0")),
        runner=raw["runner"].strip().lower(),
        entrypoint=raw["entrypoint"].strip(),
        source_dir=script_dir.resolve(),
        platforms=platforms,
        dependencies=dependencies,
        requires_bin=requires_bin,
        isolated_venv=bool(raw.get("isolated_venv", bool(dependencies))),
        single_file=False,
        args=args,
    )


def discover_catalog(catalog_dir: Path) -> dict[str, ScriptManifest]:
    """Scan catalog_dir for loose scripts, executables, and script folders."""
    if not catalog_dir.is_dir():
        return {}

    manifests: dict[str, ScriptManifest] = {}
    for entry in sorted(catalog_dir.iterdir()):
        if entry.name.startswith(".") or entry.name == "__pycache__":
            continue

        if entry.is_file():
            if entry.name.lower() in IGNORED_FILES:
                continue
            name = entry.stem if entry.suffix else entry.name
            if not VALID_NAME_RE.match(name):
                continue
            manifest = _manifest_from_file(entry, name=name, single_file=True)
            if manifest is not None:
                manifests[manifest.name] = manifest
            continue

        if entry.is_dir():
            if (entry / "manifest.json").is_file():
                manifest = load_manifest(entry)
                manifests[manifest.name] = manifest
                continue

            entrypoint = _infer_folder_entrypoint(entry)
            if entrypoint is not None and VALID_NAME_RE.match(entry.name):
                deps = _read_requirements(entry)
                manifest = _manifest_from_file(entrypoint, name=entry.name, single_file=False, deps=deps)
                if manifest is not None:
                    manifests[manifest.name] = manifest

    return manifests
