"""Exercise import option ordering through the real executable without a ROM."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXECUTABLE = Path(sys.argv.pop(1)).resolve()


class ImportOptions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Power Dozer CLI ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "old data"
        self.source.mkdir()
        self.settings = self.source / "settings.json"
        self.settings.write_text('{"schema":1,"volume":32,"mute":true,"wide":false}', encoding="utf-8")
        self.destination = self.root / "new data"

    def command(self, *args):
        return subprocess.run(
            [str(EXECUTABLE), *map(str, args)], cwd=self.root,
            capture_output=True, text=True, encoding="utf-8", timeout=20,
        )

    def test_invalid_arguments_leave_destination_untouched(self):
        for args in (
            ("--does-not-exist",), ("--seconds", "2bad"), ("--seconds", "-1"),
            ("--volume", "101"), ("--presentation", "invalid"), ("--capture-audio",),
            ("--capture-audio", self.destination / "eeprom.bin"),
        ):
            with self.subTest(args=args):
                result = self.command("--import-data", self.source, "--data-dir", self.destination, *args)
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.destination.exists(), result.stderr)

    def test_help_leaves_destination_untouched(self):
        result = self.command("--import-data", self.source, "--data-dir", self.destination, "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--import-data", result.stdout)
        self.assertFalse(self.destination.exists())

    def test_option_like_path_is_consumed_as_a_value(self):
        for path in ("--import-data", "--help"):
            with self.subTest(path=path):
                result = self.command("--data-dir", self.destination, "--rom", path, "--no-rom-dialog")
                self.assertEqual(result.returncode, 66, result.stdout + result.stderr)
                self.assertIn("ROM:", result.stderr)
                self.assertFalse(self.destination.exists())

    def test_help_and_invalid_rom_do_not_create_or_replace_audio_capture(self):
        output = self.root / "capture.wav"
        result = self.command("--capture-audio", output, "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(output.exists())
        output.write_bytes(b"existing recording")
        result = self.command(
            "--capture-audio", output, "--data-dir", self.destination, "--no-rom-dialog"
        )
        self.assertEqual(result.returncode, 66, result.stderr)
        self.assertEqual(output.read_bytes(), b"existing recording")

    def assert_capture_rejected_before_import(self, output):
        result = self.command(
            "--import-data", self.source, "--data-dir", self.destination,
            "--capture-audio", output, "--no-rom-dialog",
        )
        self.assertEqual(result.returncode, 74, result.stderr)
        self.assertIn("Audio capture:", result.stderr)
        self.assertIn(str(output), result.stderr)
        self.assertFalse(self.destination.exists(), result.stderr)

    def test_unusable_capture_path_leaves_import_retryable(self):
        recording = self.root / "existing recording.wav"
        recording.write_bytes(b"existing recording")
        for target in (recording, self.root, self.root / "missing folder" / "capture.wav"):
            with self.subTest(target=target):
                self.assert_capture_rejected_before_import(target)
        self.assertEqual(recording.read_bytes(), b"existing recording")
        result = self.command(
            "--import-data", self.source, "--data-dir", self.destination,
            "--capture-audio", "retry.wav", "--no-rom-dialog",
        )
        self.assertEqual(result.returncode, 66, result.stderr)
        self.assertEqual((self.destination / "settings.json").read_bytes(), self.settings.read_bytes())
        self.assertFalse((self.root / "retry.wav").exists())

    def test_dangling_capture_link_leaves_import_untouched(self):
        output = self.root / "capture link.wav"
        try:
            output.symlink_to(self.root / "missing recording.wav")
        except OSError as error:
            if sys.platform != "win32":
                raise
            self.skipTest(f"Cannot create Windows symlink: {error}")
        self.assert_capture_rejected_before_import(output)
        self.assertTrue(output.is_symlink())

    def test_unicode_import_and_rom_paths(self):
        source = self.root / "old data 漢字"
        self.source.rename(source)
        destination = self.root / "new data 漢字"
        rom_path = self.root / "ROM 漢字.ZIP"
        rom_path.write_bytes(b"invalid archive")
        result = self.command(
            "--data-dir", destination, "--import-data", source,
            "--rom", rom_path, "--no-rom-dialog",
        )
        self.assertEqual(result.returncode, 66, result.stderr)
        self.assertIn("ROM: Invalid ZIP archive", result.stderr)
        self.assertEqual(
            (destination / "settings.json").read_bytes(), (source / "settings.json").read_bytes()
        )

    def test_imported_defaults_and_later_explicit_overrides(self):
        result = self.command(
            "--volume", "40", "--import-data", self.source, "--data-dir", self.destination,
            "--no-mute", "--volume", "73", "--no-rom-dialog",
        )
        self.assertEqual(result.returncode, 66, result.stderr)
        effective = next(json.loads(line) for line in result.stderr.splitlines() if '"effective_settings"' in line)
        self.assertEqual(effective["volume"], 73)
        self.assertFalse(effective["mute"])
        self.assertFalse(effective["wide"])
        self.assertEqual((self.destination / "settings.json").read_bytes(), self.settings.read_bytes())


if __name__ == "__main__":
    unittest.main()
