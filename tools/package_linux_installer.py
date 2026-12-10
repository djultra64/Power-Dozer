#!/usr/bin/env python3
"""Wrap the audited Linux portable package in a self-contained per-user installer."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile

from package_linux import LIBRARIES, PRODUCT, ROOT, audit, checked_relative

INSTALLER_VERSION = "0.85"
PLATFORM = "linux-x86_64"
NAME = f"power-dozer-v{INSTALLER_VERSION}-{PLATFORM}.run"
PACKAGE_NAME = re.compile(r"power-dozer-v([0-9]+\.[0-9]+(?:\.[0-9]+)?)-linux-x86_64")
REQUIRED = {
    "BUILD.json", "power-dozer", "Run Power Dozer.sh", "README.txt", "gamecontrollerdb.txt",
    "licenses/Power-Dozer/LICENSE", "licenses/Power-Dozer/NOTICE", "licenses/Power-Dozer/CREDITS.md",
    "licenses/dxc/LICENSE.TXT", "licenses/sdl2-compat/LICENSE.txt", "licenses/sdl3/LICENSE.txt",
    "licenses/dbus/COPYING", "licenses/controller-db/LICENSE", "licenses/rt64/LICENSE",
    "licenses/N64ModernRuntime/COPYING",
} | {f"lib/{library}" for library in LIBRARIES}
ICON = ROOT / "assets/branding/power-dozer-official-icon.png"


def verify_portable(payload, stage):
    names = set()
    portable_root = None
    with tarfile.open(payload, "r:gz") as archive:
        for member in archive:
            relative = checked_relative(member.name)
            if portable_root is None:
                portable_root = relative.parts[0]
            if (
                len(relative.parts) < 2
                or relative.parts[0] != portable_root
                or not member.isfile()
                or member.mode & 0o7022
                or relative in names
            ):
                raise ValueError(f"Invalid portable archive member {member.name}")
            names.add(relative)
            file = stage.joinpath(*relative.parts[1:])
            file.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as incoming, file.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            if file.name in {"power-dozer", "Run Power Dozer.sh"} and not member.mode & 0o100:
                raise ValueError(f"Missing executable mode on {member.name}")

    missing = REQUIRED - {name.relative_to(portable_root).as_posix() for name in names}
    if missing:
        raise ValueError(f"Missing required portable files: {', '.join(sorted(missing))}")
    identity = PACKAGE_NAME.fullmatch(portable_root)
    if not identity:
        raise ValueError("Unexpected portable archive root")
    manifest = json.loads((stage / "BUILD.json").read_text())
    if not isinstance(manifest, dict) or (
        manifest.get("product"), manifest.get("version"), manifest.get("platform"),
        manifest.get("schema"), manifest.get("release_tag"),
    ) != (PRODUCT, identity[1], PLATFORM, 1, f"v{identity[1]}"):
        raise ValueError("Unexpected portable build identity")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("commit"))):
        raise ValueError("Missing or invalid portable build commit")
    inventory = audit(stage)
    del inventory["BUILD.json"]
    if manifest.get("files") != inventory:
        raise ValueError("Portable build manifest does not match the payload")
    return portable_root


def build(portable, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".linux-installer-", dir=output_dir) as temp:
        work = Path(temp)
        payload = work / "portable.tar.gz"
        shutil.copyfile(portable, payload)
        portable_root = verify_portable(payload, work / "audit")
        icon = ICON.read_bytes()
        template = (ROOT / "tools/linux_installer.sh").read_bytes()
        header = template.replace(b"@INSTALLER_VERSION@", INSTALLER_VERSION.encode())
        header = header.replace(b"@PORTABLE_ROOT@", portable_root.encode())
        header = header.replace(b"@PAYLOAD_SHA256@", hashlib.sha256(payload.read_bytes()).hexdigest().encode())
        header = header.replace(b"@ICON_SHA256@", hashlib.sha256(icon).hexdigest().encode())
        header = header.replace(b"@ICON_LENGTH@", str(len(icon)).encode())
        marker = b"@HEADER_BYTES@"
        header_size = len(header) - len(marker) + 10
        header = header.replace(marker, f"{header_size:010d}".encode())
        assert len(header) == header_size
        installer = work / NAME
        with installer.open("wb") as file, payload.open("rb") as incoming:
            file.write(header)
            file.write(icon)
            shutil.copyfileobj(incoming, file)
        installer.chmod(0o755)
        digest = hashlib.sha256(installer.read_bytes()).hexdigest()
        checksum = work / (NAME + ".sha256")
        checksum.write_text(f"{digest}  {NAME}\n")
        installer.replace(output_dir / NAME)
        checksum.replace(output_dir / checksum.name)
    return output_dir / NAME


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("portable", type=Path, help="verified Power Dozer Linux portable .tar.gz")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(build(args.portable, args.output_dir))
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
