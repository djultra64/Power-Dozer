#!/usr/bin/env python3
"""Wrap a verified Power Dozer Windows runtime ZIP in an offline NSIS installer."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

import package_linux
import package_windows


REQUIRED = package_windows.TOP | package_windows.DLLS
PLATFORM = "windows-x86_64"
SAFE_PART = re.compile(r"[A-Za-z0-9_+(). -]+")
RESERVED = re.compile(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", re.IGNORECASE)
TEMPLATE = Path(__file__).with_name("windows-installer.nsi")
EMBEDDED_NOTICES = json.loads(
    (package_windows.ROOT / "licenses/embedded/provenance.json").read_text(encoding="utf-8")
)["files"]


def parse_version(version):
    if not re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}", version):
        raise ValueError("Version must have two numeric components")
    numbers = tuple(map(int, version.split(".")))
    if max(numbers) > 65535:
        raise ValueError("Version components must fit Windows version metadata")
    return numbers


def check_member(info):
    parts = info.filename.split("/")
    if len(parts) < 2 or any(
        not SAFE_PART.fullmatch(part)
        or part.startswith(" ")
        or part.endswith((".", " "))
        or RESERVED.fullmatch(part.split(".")[0])
        for part in parts
    ):
        raise ValueError(f"Unsafe Windows ZIP member: {info.filename}")
    if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
        raise ValueError(f"Expected a regular file: {info.filename}")
    name = PurePosixPath(*parts[1:])
    if name.as_posix() not in REQUIRED:
        basename = name.name.lower()
        notice = (
            basename.startswith(("license", "copying", "notice", "thirdpartynotice"))
            or basename in {"copyright", "credits.md", "provenance.json"}
            or ("LICENSES" in name.parts[1:-1] and name.suffix.lower() == ".txt")
            or (name.parts[:-1] == ("licenses", "embedded") and name.name in EMBEDDED_NOTICES)
        )
        if len(name.parts) < 3 or name.parts[0] != "licenses" or not notice:
            raise ValueError(f"Unexpected Windows ZIP member: {info.filename}")
    if name.suffix.lower() in package_linux.PRIVATE:
        raise ValueError(f"Private Windows ZIP member: {info.filename}")
    return parts[0], name


def extract_runtime(source, expected_digest, destination):
    source.seek(0)
    if hashlib.file_digest(source, "sha256").hexdigest() != expected_digest.lower():
        raise ValueError("Input archive SHA-256 does not match the expected digest")
    source.seek(0)
    files = {}
    casefold_paths = {}
    roots = set()
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            root, name = check_member(info)
            roots.add(root)
            if name in files:
                raise ValueError(f"Duplicate Windows ZIP member: {name}")
            for path in (name, *name.parents):
                folded = path.as_posix().casefold()
                if casefold_paths.setdefault(folded, path) != path:
                    raise ValueError(f"Case-insensitive Windows ZIP collision: {name}")
            files[name] = info
        if len(roots) != 1 or any(parent in files for name in files for parent in name.parents):
            raise ValueError("Windows ZIP must have one root and consistent file paths")
        if not REQUIRED <= {name.as_posix() for name in files}:
            raise ValueError("Windows ZIP is missing required runtime files")
        metadata = PurePosixPath("BUILD.json")
        manifest = json.loads(archive.read(files[metadata]))
        version = manifest["version"]
        parse_version(version)
        if (
            roots != {f"power-dozer-v{version}-{PLATFORM}"}
            or manifest.get("schema") != 1
            or manifest.get("product") != "Power Dozer"
            or manifest.get("platform") != PLATFORM
            or manifest.get("release_tag") != f"v{version}"
            or not re.fullmatch(r"[0-9a-f]{40}", manifest.get("commit", ""))
        ):
            raise ValueError("Invalid Windows runtime manifest")
        for name, info in files.items():
            data = archive.read(info)
            if data[:4] in package_windows.ROM_MAGIC:
                raise ValueError(f"Disguised ROM data: {name}")
            target = destination.joinpath(*name.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    installed = package_windows.audit(destination)
    installed.pop("BUILD.json")
    if installed != manifest.get("files"):
        raise ValueError("Runtime manifest does not match payload file names and SHA-256 hashes")
    return manifest


def payload_instructions(names):
    include = []
    remove = []
    directories = set()
    for filename in sorted(names):
        name = PurePosixPath(filename)
        parent = "\\".join(name.parent.parts)
        target = "$PayloadDir" + (f"\\{parent}" if parent else "")
        include.extend((f'SetOutPath "{target}"', f'File "payload/{name}"'))
        remove.append('Delete "$PayloadDir\\' + "\\".join(name.parts) + '"')
        directories.update(path for path in name.parents if path.parts)
    checks = [
        '  !insertmacro CheckOwnedDirectory "$PayloadDir\\' + "\\".join(path.parts) + '" cleanup_done'
        for path in sorted(directories)
    ]
    for path in sorted(directories, key=lambda path: (-len(path.parts), path)):
        remove.append('RMDir "$PayloadDir\\' + "\\".join(path.parts) + '"')
    return "\n".join(include) + "\n", "\n".join(checks + remove) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True, help="Portable Windows release ZIP")
    parser.add_argument("--sha256", required=True, help="Expected SHA-256 from the runtime release")
    parser.add_argument("--version", required=True, help="Installer version, e.g. 0.85")
    parser.add_argument("--makensis", default="makensis", help="NSIS compiler command or path")
    parser.add_argument("--output", type=Path, required=True, help="Output directory")
    args = parser.parse_args()

    try:
        major, minor = parse_version(args.version)
        compiler = shutil.which(args.makensis)
        if compiler is None:
            raise ValueError(f"NSIS compiler not found: {args.makensis}")
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=True)
        filename = f"power-dozer-v{args.version}-{PLATFORM}-setup.exe"
        with tempfile.TemporaryDirectory(prefix="installer-", dir=output) as temporary:
            work = Path(temporary)
            payload = work / "payload"
            with args.runtime.open("rb") as source:
                manifest = extract_runtime(source, args.sha256, payload)
            copy, remove = payload_instructions(package_windows.audit(payload))
            (work / "install-files.nsh").write_text(copy, encoding="ascii")
            (work / "uninstall-files.nsh").write_text(remove, encoding="ascii")
            shutil.copyfile(TEMPLATE, work / "setup.nsi")
            define = "/D" if os.name == "nt" else "-D"
            subprocess.run(
                [
                    str(Path(compiler).resolve()),
                    f"{define}SETUP_VERSION={args.version}",
                    f"{define}WINDOWS_VERSION={major}.{minor}.0.0",
                    f"{define}RUNTIME_VERSION={manifest['version']}",
                    "setup.nsi",
                ],
                cwd=work,
                check=True,
            )
            setup = work / "power-dozer-installer.exe"
            checksum = package_linux.digest(setup)
            sidecar = work / f"{filename}.sha256"
            sidecar.write_text(f"{checksum}  {filename}\n", encoding="ascii")
            setup.replace(output / filename)
            sidecar.replace(output / sidecar.name)
        print(json.dumps({"installer": str(output / filename), "sha256": checksum,
                          "installer_version": args.version, "runtime_version": manifest["version"],
                          "runtime_commit": manifest["commit"]}))
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
