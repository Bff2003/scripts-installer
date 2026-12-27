"""Tests for script_installer."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from script_installer.cli import main as cli_main  # noqa: E402
from script_installer.installer import InstallError, install_script, uninstall_script  # noqa: E402
from script_installer.manifest import ManifestError, discover_catalog, load_manifest  # noqa: E402
from script_installer.platform_utils import PlatformPaths  # noqa: E402
from script_installer.shim import create_shim  # noqa: E402


class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.bin_dir = self.tmp_path / "bin"
        self.data_dir = self.tmp_path / "data"
        self.paths = PlatformPaths(
            os_name="linux",
            bin_dir=self.bin_dir,
            data_dir=self.data_dir,
            state_file=self.data_dir / "installed.json",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_discover_catalog_finds_loose_examples(self) -> None:
        catalog = discover_catalog(ROOT / "scripts")
        self.assertIn("py-hello", catalog)
        self.assertIn("sys-check", catalog)
        self.assertTrue(catalog["py-hello"].single_file)
        self.assertEqual(catalog["py-hello"].runner, "python")
        self.assertEqual(catalog["sys-check"].runner, "bash")
        self.assertEqual(catalog["sys-check"].platforms, ("linux",))

    def test_discover_folder_without_manifest_and_executable(self) -> None:
        custom_catalog = self.tmp_path / "catalog"
        custom_catalog.mkdir()

        # Folder without manifest.json
        folder = custom_catalog / "mytool"
        folder.mkdir()
        (folder / "main.py").write_text("print('from folder')\n", encoding="utf-8")
        (folder / "requirements.txt").write_text("requests>=2.0\n", encoding="utf-8")

        # Loose executable without extension
        exe = custom_catalog / "rawbin"
        exe.write_text("#!/usr/bin/env sh\necho raw\n", encoding="utf-8")
        exe.chmod(0o755)

        catalog = discover_catalog(custom_catalog)
        self.assertIn("mytool", catalog)
        self.assertEqual(catalog["mytool"].runner, "python")
        self.assertEqual(catalog["mytool"].dependencies, ("requests>=2.0",))
        self.assertFalse(catalog["mytool"].single_file)

        self.assertIn("rawbin", catalog)
        self.assertEqual(catalog["rawbin"].runner, "sh")
        self.assertTrue(catalog["rawbin"].single_file)

    def test_manifest_rejects_path_traversal(self) -> None:
        bad_dir = self.tmp_path / "bad-script"
        bad_dir.mkdir()
        (bad_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "name": "bad",
                    "runner": "python",
                    "entrypoint": "../outside.py",
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(ManifestError):
            load_manifest(bad_dir)

    def test_install_execute_and_uninstall_loose_python_script(self) -> None:
        catalog = discover_catalog(ROOT / "scripts")
        manifest = catalog["py-hello"]

        record = install_script(manifest, self.paths)
        shim = Path(record.shim_path)
        self.assertTrue(shim.is_file())
        # Single-file install should only copy py-hello.py, not sys-check.sh.
        self.assertTrue((Path(record.install_dir) / "py-hello.py").is_file())
        self.assertFalse((Path(record.install_dir) / "sys-check.sh").exists())

        proc = subprocess.run([str(shim), "Antigravity"], capture_output=True, text=True, check=True)
        self.assertIn("Hello, Antigravity!", proc.stdout)

        with self.assertRaises(InstallError):
            install_script(manifest, self.paths, force=False)

        install_script(manifest, self.paths, force=True)

        self.assertTrue(uninstall_script("py-hello", self.paths))
        self.assertFalse(shim.exists())
        self.assertFalse(Path(record.install_dir).exists())
        self.assertFalse(uninstall_script("py-hello", self.paths))

    def test_incompatible_os_rejected(self) -> None:
        catalog = discover_catalog(ROOT / "scripts")
        sys_check = catalog["sys-check"]
        win_paths = PlatformPaths(
            os_name="windows",
            bin_dir=self.bin_dir,
            data_dir=self.data_dir,
            state_file=self.data_dir / "installed.json",
        )
        with self.assertRaises(InstallError):
            install_script(sys_check, win_paths)

    def test_windows_shim_format(self) -> None:
        shim = create_shim("demo", ["C:\\Python\\python.exe", "C:\\scripts\\a.py"], self.bin_dir, "windows")
        self.assertEqual(shim.name, "demo.cmd")
        content = shim.read_text(encoding="utf-8")
        self.assertIn("@echo off", content)
        self.assertIn("%*", content)

    def test_cli_end_to_end(self) -> None:
        rc = cli_main(
            [
                "--catalog",
                str(ROOT / "scripts"),
                "--bin-dir",
                str(self.bin_dir),
                "--data-dir",
                str(self.data_dir),
                "install",
                "py-hello",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.bin_dir / "py-hello").is_file())

        rc_status = cli_main(
            [
                "--catalog",
                str(ROOT / "scripts"),
                "--bin-dir",
                str(self.bin_dir),
                "--data-dir",
                str(self.data_dir),
                "status",
            ]
        )
        self.assertEqual(rc_status, 0)

        rc_uninstall = cli_main(
            [
                "--catalog",
                str(ROOT / "scripts"),
                "--bin-dir",
                str(self.bin_dir),
                "--data-dir",
                str(self.data_dir),
                "uninstall",
                "--all",
            ]
        )
        self.assertEqual(rc_uninstall, 0)
        self.assertFalse((self.bin_dir / "py-hello").exists())


if __name__ == "__main__":
    unittest.main()
