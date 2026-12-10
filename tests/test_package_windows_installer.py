import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import package_windows
import package_windows_installer as installer


class WindowsInstallerPayload(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        self.stage = work / "stage"
        self.stage.mkdir()
        self.runtime = work / "portable.zip"
        for name in package_windows.TOP | package_windows.DLLS | {"licenses/Power-Dozer/NOTICE"}:
            path = self.stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        self.manifest = package_windows.write_archive(self.stage, self.runtime, version="0.84", commit="a" * 40)

    def extract(self):
        dest = self.stage.parent / "payload"
        with self.runtime.open("rb") as source:
            manifest = installer.extract_runtime(source, hashlib.sha256(source.read()).hexdigest(), dest)
        return manifest, dest

    def replace_archive(self, name, data):
        with zipfile.ZipFile(self.runtime) as archive:
            members = {item: archive.read(item) for item in archive.namelist()}
        root = f"power-dozer-v{self.manifest['version']}-{installer.PLATFORM}/"
        members[root + name] = data
        with zipfile.ZipFile(self.runtime, "w") as archive:
            for item, payload in members.items():
                archive.writestr(item, payload)

    def test_preserves_original_runtime_manifest_and_excludes_user_data(self):
        manifest, dest = self.extract()
        self.assertEqual(manifest, self.manifest)
        self.assertEqual(json.loads((dest / "BUILD.json").read_bytes()), self.manifest)
        self.assertEqual(package_windows.audit(dest).keys(), self.manifest["files"].keys() | {"BUILD.json"})
        self.assertFalse((dest / "data").exists())

    def test_rejects_untrusted_zip_digest(self):
        with self.runtime.open("rb") as source, self.assertRaisesRegex(ValueError, "SHA-256"):
            installer.extract_runtime(source, "0" * 64, self.stage.parent / "payload")

    def test_rejects_unlisted_private_and_unsafe_members(self):
        for name, data, rejection in [
            ("data/progress.json", b"progress", "Unexpected"),
            ("licenses/save.eep", b"progress", "Unexpected"),
            ("licenses/Example/LICENSE.rom", b"private", "Private"),
            ("licenses/../README.txt", b"escape", "Unsafe"),
            (r"licenses/NOTICE.txt\$:stream", b"invalid", "Unsafe"),
            ("licenses/Example/LICENSE.ROM.txt", bytes.fromhex("80371240"), "Disguised ROM"),
        ]:
            with self.subTest(name=name):
                original = self.runtime.read_bytes()
                try:
                    self.replace_archive(name, data)
                    with self.assertRaisesRegex(ValueError, rejection):
                        self.extract()
                finally:
                    self.runtime.write_bytes(original)

    def test_rejects_manifest_file_mismatch(self):
        self.replace_archive("SDL2.dll", b"changed")
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.extract()

    def test_generated_uninstall_deletes_only_installed_payload(self):
        _, dest = self.extract()
        copy, remove = installer.payload_instructions(package_windows.audit(dest))
        self.assertIn('File "payload/power-dozer.exe"', copy)
        self.assertIn(r'Delete "$PayloadDir\power-dozer.exe"', remove)
        self.assertNotIn("RMDir /r", remove)
        self.assertNotIn(r"$PayloadDir\data", remove)

    @unittest.skipUnless(shutil.which("makensis"), "NSIS compiler unavailable")
    def test_compiles_offline_setup_and_checksum(self):
        output = self.stage.parent / "setup output"
        subprocess.run(
            [
                sys.executable, str(Path(installer.__file__)),
                "--runtime", str(self.runtime),
                "--sha256", hashlib.sha256(self.runtime.read_bytes()).hexdigest(),
                "--version", "0.85",
                "--output", str(output),
            ],
            check=True, capture_output=True, text=True,
        )
        setup = output / "power-dozer-v0.85-windows-x86_64-setup.exe"
        self.assertEqual(setup.read_bytes()[:2], b"MZ")
        self.assertEqual(
            setup.with_suffix(".exe.sha256").read_text(),
            f"{hashlib.sha256(setup.read_bytes()).hexdigest()}  {setup.name}\n",
        )
