import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/package_linux_installer.py"
PACKAGE = "power-dozer-v0.84-linux-x86_64"
INSTALLER = "power-dozer-v0.85-linux-x86_64.run"


@unittest.skipUnless(
    sys.platform == "linux" and platform.machine() == "x86_64" and os.geteuid() != 0,
    "requires unprivileged x86-64 Linux",
)
class LinuxInstaller(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="Power Dozer installer ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = self.root / (PACKAGE + ".tar.gz")
        self.output = self.root / "out"
        self.installer = self.output / INSTALLER
        self.home = self.root / "user home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), XDG_DATA_HOME=str(self.home / "custom data"))
        self.data_home = Path(self.env["XDG_DATA_HOME"])
        self.install_root = self.data_home / "power-dozer"
        self.app = self.install_root / "app"
        self.desktop = self.data_home / "applications/io.github.djultra64.PowerDozer.desktop"

    def fixture(self, payload="original", extra=None, runtime_version="0.84", missing=None, metadata=None):
        members = {
            "power-dozer": (
                f"#!/bin/bash\nprintf '%s\\n' '{payload}' \"$@\"\n"
                'if [[ ${POWER_DOZER_INSTALLER_TEST_BLOCK:-} == 1 ]]; then exec sleep 30; fi\n'
            ).encode(),
            "Run Power Dozer.sh": b'#!/bin/bash\nexec "$(dirname -- "$0")/power-dozer" "$@"\n',
            "README.txt": b"fixture",
            "gamecontrollerdb.txt": b"fixture",
            "licenses/Power-Dozer/LICENSE": b"fixture",
            "licenses/Power-Dozer/NOTICE": b"fixture",
            "licenses/Power-Dozer/CREDITS.md": b"fixture",
            "licenses/dxc/LICENSE.TXT": b"fixture",
            "licenses/sdl2-compat/LICENSE.txt": b"fixture",
            "licenses/sdl3/LICENSE.txt": b"fixture",
            "licenses/dbus/COPYING": b"fixture",
            "licenses/controller-db/LICENSE": b"fixture",
            "licenses/rt64/LICENSE": b"fixture",
            "licenses/N64ModernRuntime/COPYING": b"fixture",
            "lib/libSDL2-2.0.so.0": b"fixture",
            "lib/libSDL3.so.0": b"fixture",
            "lib/libdbus-1.so.3": b"fixture",
            "lib/libdxcompiler.so": b"fixture",
            "lib/libdxil.so": b"fixture",
        }
        if extra:
            members.update(extra)
        if missing:
            del members[missing]
        manifest = {
            "product": "Power Dozer", "version": runtime_version, "platform": "linux-x86_64",
            "schema": 1, "release_tag": f"v{runtime_version}", "commit": "a" * 40,
            "files": {name: hashlib.sha256(contents).hexdigest() for name, contents in members.items()},
        }
        if metadata:
            manifest.update(metadata)
        members["BUILD.json"] = json.dumps(manifest).encode()
        with tarfile.open(self.archive, "w:gz") as archive:
            for name, contents in members.items():
                member = tarfile.TarInfo(f"power-dozer-v{runtime_version}-linux-x86_64/{name}")
                member.size = len(contents)
                member.mode = 0o755 if name in ("power-dozer", "Run Power Dozer.sh") else 0o644
                archive.addfile(member, io.BytesIO(contents))

    def command(self, *args, check=True):
        return subprocess.run(
            args, cwd=self.root, env=self.env, check=check, text=True, capture_output=True, timeout=10
        )

    def build(self, check=True):
        return self.command(sys.executable, str(BUILDER), str(self.archive), "--output-dir", str(self.output), check=check)

    def test_install_launch_reinstall_and_uninstall(self):
        self.fixture()
        self.build()
        self.assertTrue(self.installer.read_bytes().endswith(self.archive.read_bytes()))
        self.command(str(self.installer))
        if shutil.which("desktop-file-validate"):
            self.command("desktop-file-validate", str(self.desktop))
        data = self.install_root / "data"
        launch = self.app / "launch.sh"
        self.assertEqual(
            self.command(str(launch), "--rom", "my ROM.zip").stdout.splitlines(),
            ["original", "--data-dir", str(data), "--rom", "my ROM.zip"],
        )
        self.assertEqual((self.app / "data").resolve(), data)
        progress = self.app / "data/eeprom.bin"
        progress.write_bytes(b"personal progress")
        self.fixture(payload="updated", runtime_version="0.85")
        self.build()
        self.command(str(self.installer))
        self.assertEqual(self.command(str(launch)).stdout.splitlines()[0], "updated")
        self.assertEqual((data / progress.name).read_bytes(), b"personal progress")
        self.command(str(self.app / "uninstall.sh"))
        self.assertFalse(self.desktop.exists())
        self.assertFalse(self.app.exists())
        self.assertEqual((data / progress.name).read_bytes(), b"personal progress")

    def test_invalid_payload_leaves_existing_install_intact(self):
        self.fixture()
        self.build()
        self.command(str(self.installer))
        blob = self.installer.read_bytes()
        self.installer.write_bytes(blob[:-1] + bytes([blob[-1] ^ 0xFF]))
        failed = self.command(str(self.installer), check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("checksum", failed.stderr)
        self.assertTrue(self.desktop.exists())
        self.assertEqual(self.command(str(self.app / "launch.sh")).stdout.splitlines()[0], "original")

    def test_interrupted_upgrade_restores_previous_app_before_retry(self):
        self.fixture()
        self.build()
        self.command(str(self.installer))
        backup = self.install_root / ".app-backup"
        self.app.rename(backup)
        self.assertFalse(self.desktop.exists())
        self.assertTrue(self.desktop.is_symlink())
        blob = self.installer.read_bytes()
        self.installer.write_bytes(blob[:-1])
        self.assertNotEqual(self.command(str(self.installer), check=False).returncode, 0)
        self.assertFalse(backup.exists())
        self.assertTrue(self.desktop.exists())
        self.assertEqual(self.command(str(self.app / "launch.sh")).stdout.splitlines()[0], "original")

    def test_interrupted_scratch_is_removed_but_lookalike_paths_are_preserved(self):
        self.fixture()
        self.build()
        self.install_root.mkdir(parents=True)
        unmanaged = self.install_root / ".install.personal"
        unmanaged.mkdir()
        sentinel = unmanaged / "personal-file"
        sentinel.write_text("personal")
        external = self.root / "outside"
        external.mkdir()
        marker = external / ".installer-owner"
        marker.write_text("io.github.djultra64.PowerDozer.scratch\n")
        external_file = external / "external-file"
        external_file.write_text("external")
        directory_link = self.install_root / ".retired.dir-link"
        directory_link.symlink_to(external, target_is_directory=True)
        marker_link = self.install_root / ".install.marker-link"
        marker_link.mkdir()
        (marker_link / marker.name).symlink_to(marker)

        for action in ("--install", "--uninstall"):
            with self.subTest(action=action):
                stages = [self.install_root / f".{prefix}.interrupted-{action[2:]}"
                          for prefix in ("install", "retired")]
                for stage in stages:
                    stage.mkdir()
                    (stage / marker.name).write_text(marker.read_text())
                    (stage / ".incomplete").write_text("old staging contents")
                self.command(str(self.installer), action)
                for stage in stages:
                    self.assertFalse(stage.exists())
                self.assertEqual(sentinel.read_text(), "personal")
                self.assertTrue(directory_link.is_symlink())
                self.assertTrue((marker_link / marker.name).is_symlink())
                self.assertEqual(external_file.read_text(), "external")

    def test_launcher_registration_failure_rolls_back_app_replacement(self):
        self.fixture()
        self.build()
        self.command(str(self.installer))
        self.desktop.unlink()
        self.desktop.parent.chmod(0o500)
        try:
            self.fixture(payload="updated")
            self.build()
            failed = self.command(str(self.installer), check=False)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("symbolic link", failed.stderr)
            self.assertEqual(self.command(str(self.app / "launch.sh")).stdout.splitlines()[0], "original")
            self.assertFalse((self.install_root / ".app-backup").exists())
        finally:
            self.desktop.parent.chmod(0o700)

    def test_running_launcher_blocks_upgrade_and_uninstall(self):
        self.fixture()
        self.build()
        self.command(str(self.installer))
        with subprocess.Popen(
            [str(self.app / "launch.sh")],
            env=dict(self.env, POWER_DOZER_INSTALLER_TEST_BLOCK="1"),
            stdout=subprocess.PIPE,
            text=True,
        ) as game:
            try:
                self.assertEqual(game.stdout.readline().strip(), "original")
                self.assertIsNone(game.poll())
                for args in ((), ("--uninstall",)):
                    result = self.command(str(self.installer), *args, check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Close Power Dozer", result.stderr)
                    self.assertTrue(self.desktop.exists())
            finally:
                game.terminate()

    def test_managed_app_with_legacy_data_is_preserved(self):
        self.fixture()
        self.build()
        self.command(str(self.installer))
        data = self.app / "data"
        data.unlink()
        data.mkdir()
        (data / "eeprom.bin").write_bytes(b"personal progress")
        for args in ((), ("--uninstall",)):
            result = self.command(str(self.installer), *args, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("data", result.stderr)
            self.assertEqual((data / "eeprom.bin").read_bytes(), b"personal progress")

    def test_builder_rejects_progress_even_when_listed_in_manifest(self):
        self.fixture(extra={"data/eeprom.bin": b"private"})
        failed = self.build(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Unexpected package directory: data", failed.stderr)
        self.assertFalse(self.installer.exists())

    def test_builder_rejects_mismatched_release_identity(self):
        self.fixture(metadata={"release_tag": "v0.01"})
        failed = self.build(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Unexpected portable build identity", failed.stderr)

    def test_builder_rejects_missing_runtime_library(self):
        self.fixture(missing="lib/libSDL3.so.0")
        failed = self.build(check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Missing required portable files: lib/libSDL3.so.0", failed.stderr)

    def test_relative_xdg_data_home_uses_default_path(self):
        self.env["XDG_DATA_HOME"] = "relative"
        self.fixture()
        self.build()
        self.command(str(self.installer))
        app = self.home / ".local/share/power-dozer/app"
        self.assertTrue((app / "launch.sh").is_file())
        self.command(str(app / "uninstall.sh"))
        self.assertFalse(app.exists())

    def test_existing_unowned_app_is_preserved(self):
        self.fixture()
        self.build()
        self.app.mkdir(parents=True)
        sentinel = self.app / "personal-file"
        sentinel.write_text("personal")
        for args in ((), ("--uninstall",)):
            self.assertNotEqual(self.command(str(self.installer), *args, check=False).returncode, 0)
            self.assertEqual(sentinel.read_text(), "personal")


if __name__ == "__main__":
    unittest.main()
