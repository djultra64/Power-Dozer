# Install Power Dozer on Windows

Download `power-dozer-v0.85-windows-x86_64-setup.exe` and run it. Setup v0.85 installs the v0.84 game runtime. The package is unsigned and installs offline for your Windows account. It requires 64-bit Windows 10 or later on an x86-64 processor with SSSE3 and SSE4.1, Vulkan-capable graphics drivers, and the [Microsoft Visual C++ x64 Redistributable](https://aka.ms/vc14/vc_redist.x64.exe).

Open **Power Dozer** from the Start menu. When prompted, select your own **Blast Corps (USA) (Rev 1)** ROM. The normalized ROM SHA-1 is `483f7161aea39de8b45c9fbc70a2c3883c4dea8c`.

Close Power Dozer before running Setup again to upgrade or repair the installation. To uninstall, open **Settings → Apps → Installed apps** (or **Apps & features** on Windows 10) and choose **Uninstall** for Power Dozer. Upgrades and uninstall preserve the `data` folder in `%LOCALAPPDATA%\Programs\Power Dozer`. Reinstalling uses that data again. Extra files added outside `data` are kept in a neighboring `Power Dozer.pd-retained-*` folder. If you are moving from a portable copy, you can run the installed `power-dozer.exe --import-data "PATH\TO\PORTABLE\data"` before the installed copy has populated its own data folder.

To verify the download in PowerShell, compare the result with the accompanying `.sha256` file.

```powershell
Get-FileHash .\power-dozer-v0.85-windows-x86_64-setup.exe -Algorithm SHA256
```

## Build the installer

The packaging tool uses Python 3.11 or later and NSIS 3.08 or later. Provide a portable Windows ZIP and the expected SHA-256 from its release. The builder retains the runtime's original `BUILD.json` and validates the archived file paths and hashes before compiling setup.

```sh
runtime=path/to/power-dozer-v0.84-windows-x86_64.zip
read -r digest _ < "$runtime.sha256"
python3 tools/package_windows_installer.py --runtime "$runtime" --sha256 "$digest" \
  --version 0.85 --output .local/release-v0.85
```

The output directory receives the setup executable and its SHA-256 sidecar. Use `--makensis` to select an NSIS compiler outside PATH.
