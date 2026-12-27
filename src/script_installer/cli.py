"""Command-line interface for scripts-installer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .installer import InstallError, install_script, uninstall_script
from .manifest import ManifestError, discover_catalog
from .platform_utils import format_path_instructions, get_default_paths, is_in_path
from .runners import RunnerError, check_runner_available
from .state import load_state


def _default_catalog_dir() -> Path:
    """Resolve the default scripts/ directory relative to the repository root."""
    return Path(__file__).resolve().parents[2] / "scripts"


def _cmd_list(args: argparse.Namespace) -> int:
    paths = get_default_paths(bin_dir=args.bin_dir, data_dir=args.data_dir)
    catalog = discover_catalog(args.catalog)
    installed = load_state(paths.state_file)

    if not catalog:
        print(f"No scripts found in {args.catalog}")
        return 0

    for name, manifest in catalog.items():
        status = "installed" if name in installed else "available"
        compat = "ok" if manifest.supports_os(paths.os_name) else f"unsupported ({','.join(manifest.platforms)})"
        print(f"{name:18} v{manifest.version:8} [{manifest.runner:10}] ({status}, {compat}) - {manifest.description}")
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    paths = get_default_paths(bin_dir=args.bin_dir, data_dir=args.data_dir)
    catalog = discover_catalog(args.catalog)

    if args.all:
        targets = [name for name, m in catalog.items() if m.supports_os(paths.os_name)]
    else:
        targets = args.names

    if not targets:
        print("Specify script name(s) or --all.", file=sys.stderr)
        return 1

    exit_code = 0
    for name in targets:
        manifest = catalog.get(name)
        if manifest is None:
            print(f"Error: script '{name}' not found in catalog ({args.catalog}).", file=sys.stderr)
            exit_code = 1
            continue
        try:
            record = install_script(manifest, paths, force=args.force)
            print(f"Installed '{record.name}' v{record.version} -> {record.shim_path}")
        except (InstallError, RunnerError) as exc:
            print(f"Error installing '{name}': {exc}", file=sys.stderr)
            exit_code = 1

    if not is_in_path(paths.bin_dir):
        print()
        print(f"Note: {paths.bin_dir} is not in your PATH.")
        print(format_path_instructions(paths.bin_dir, paths.os_name))

    return exit_code


def _cmd_uninstall(args: argparse.Namespace) -> int:
    paths = get_default_paths(bin_dir=args.bin_dir, data_dir=args.data_dir)
    if args.all:
        targets = list(load_state(paths.state_file).keys())
        if not targets:
            print("No scripts installed.")
            return 0
    else:
        targets = args.names

    if not targets:
        print("Specify script name(s) or --all.", file=sys.stderr)
        return 1

    exit_code = 0
    for name in targets:
        if uninstall_script(name, paths):
            print(f"Uninstalled '{name}'.")
        else:
            print(f"Script '{name}' is not installed.", file=sys.stderr)
            exit_code = 1
    return exit_code


def _cmd_status(args: argparse.Namespace) -> int:
    paths = get_default_paths(bin_dir=args.bin_dir, data_dir=args.data_dir)
    installed = load_state(paths.state_file)
    print(f"OS:       {paths.os_name}")
    print(f"Bin dir:  {paths.bin_dir} ({'in PATH' if is_in_path(paths.bin_dir) else 'NOT in PATH'})")
    print(f"Data dir: {paths.data_dir}")
    print()
    if not installed:
        print("No scripts installed.")
        return 0
    for name, rec in installed.items():
        print(f"{name:18} v{rec.version:8} [{rec.runner:10}] -> {rec.shim_path}")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    paths = get_default_paths(bin_dir=args.bin_dir, data_dir=args.data_dir)
    print(f"OS:       {paths.os_name}")
    print(f"Bin dir:  {paths.bin_dir} ({'in PATH' if is_in_path(paths.bin_dir) else 'NOT in PATH'})")
    print(f"Data dir: {paths.data_dir}")
    print("Runners:")
    for runner in ("python", "bash", "sh", "powershell"):
        ok, detail = check_runner_available(runner)
        mark = "OK" if ok else "MISSING"
        print(f"  {runner:12} [{mark:7}] {detail}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="scripts-installer",
        description="Cross-platform installer for Python, Bash, and other scripts.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=_default_catalog_dir(),
        help="Path to the scripts catalog directory (default: ./scripts).",
    )
    parser.add_argument("--bin-dir", type=Path, default=None, help="Override target bin directory.")
    parser.add_argument("--data-dir", type=Path, default=None, help="Override data storage directory.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List available scripts in the catalog.")

    install_p = subparsers.add_parser("install", help="Install one or more scripts.")
    install_p.add_argument("names", nargs="*", help="Script name(s) to install.")
    install_p.add_argument("--all", action="store_true", help="Install all compatible scripts.")
    install_p.add_argument("--force", action="store_true", help="Reinstall if already installed.")

    uninstall_p = subparsers.add_parser("uninstall", help="Uninstall one or more scripts.")
    uninstall_p.add_argument("names", nargs="*", help="Script name(s) to uninstall.")
    uninstall_p.add_argument("--all", action="store_true", help="Uninstall all installed scripts.")

    subparsers.add_parser("status", help="Show installed scripts and paths.")
    subparsers.add_parser("doctor", help="Check OS, PATH, and available script runners.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "list": _cmd_list,
        "install": _cmd_install,
        "uninstall": _cmd_uninstall,
        "status": _cmd_status,
        "doctor": _cmd_doctor,
    }
    try:
        return handlers[args.command](args)
    except ManifestError as exc:
        print(f"Manifest error: {exc}", file=sys.stderr)
        return 1
