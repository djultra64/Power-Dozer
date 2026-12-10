# Install Power Dozer on Linux

The v0.85 installer sets up Power Dozer for the current user on Linux x86-64.
Download `power-dozer-v0.85-linux-x86_64.run` and its `.sha256` file into the
same folder. Open a terminal in that folder and run these commands as your
desktop user.

```sh
sha256sum -c power-dozer-v0.85-linux-x86_64.run.sha256
bash ./power-dozer-v0.85-linux-x86_64.run
```

Open **Power Dozer** in the applications menu. For a terminal launch, use
`"$HOME/.local/share/power-dozer/app/launch.sh"`. Replace `$HOME/.local/share`
with your absolute `$XDG_DATA_HOME` if you set one.

The installer uses Bash, GNU coreutils, GNU tar, gzip and flock. The game
requires SSSE3/SSE4.1, glibc 2.38 or later, libstdc++ with `GLIBCXX_3.4.31`
and `CXXABI_1.3.9`, `libz.so.1`, Vulkan drivers, X11 or XWayland, and a desktop
file selector.

## ROM and progress

At first launch, select your own Blast Corps **USA Rev 1** ROM (z64, v64, n64,
or a ZIP containing one valid ROM). Settings, cached ROM and progress go in
`~/.local/share/power-dozer/data` by default. The installer supplies the
application, libraries and notices.

To import progress from a portable installation, close the game and run:

```sh
"$HOME/.local/share/power-dozer/app/launch.sh" \
  --import-data "/path/to/old/data" --rom "/path/to/your/Blast Corps.zip"
```

The import requires a new or empty destination. Supply the ROM separately
if the selector asks for it.

## Upgrade or uninstall

Close Power Dozer and run the newer installer to replace the application.
To uninstall, run `"$HOME/.local/share/power-dozer/app/uninstall.sh"`, or run
the downloaded installer with `--uninstall`. Set the same `XDG_DATA_HOME`
value when uninstalling via the downloaded installer. The uninstaller removes
the game and menu entry and keeps the data directory for a future installation.

## Build the installer

Verify the audited portable archive against its published or build-generated
checksum, then wrap it with the installer:

```sh
python3 tools/package_linux_installer.py path/to/power-dozer-v0.85-linux-x86_64.tar.gz \
  --output-dir path/to/output
python3 tests/test_linux_installer.py
```

The builder checks the portable inventory and embeds the archive byte for byte.
The installed `BUILD.json` identifies the runtime, and `INSTALLER_VERSION`
identifies the installer. The builder writes a SHA-256 file next to the `.run`.
