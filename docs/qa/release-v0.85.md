# Power Dozer v0.85 candidate verification

The Linux installer builds from the v0.85 host. The Windows setup has its own
version and records the bundled game's version in its welcome screen. The
locally tested Windows payload is the published v0.84 x64 executable.

## Installer and game coverage

The Linux and Windows installer tests use isolated user directories. Coverage
includes a fresh install, upgrades, preservation of progress, registration
of launchers, uninstall and reinstall. Linux uses the XDG applications menu.
The Windows setup tests use an isolated GE-Proton prefix and check the Start
menu shortcut, the current-user uninstall entry and the installed files
against the portable ZIP. The installers contain neither a ROM nor player data.

The Release build passed 63 Linux CTest cases and 193 Python tests with NSIS
available. The Linux binary was launched from the final installer in a private
Cage/XWayland display on the physical RX 9070 XT. A 95-second keyboard run
loaded an existing save, selected Simian Acres, moved the vehicle, paused and
resumed. The original EEPROM/Pak fixtures retained their hashes. The run ended
normally after 5,701 VI and 2,848 audio tasks.

For the 60 Hz target at 2× rendering scale, the test logged 26 complete
two-second windows during active, unpaused gameplay. The new build averaged
60.00 successful swapchain submissions per second. The baseline build from
the same SDK averaged 59.98 on the same route. Both reported zero failed
submissions. These counts measure the renderer's output to the swapchain.

## Native performance

On a Ryzen 7 7800X3D and Radeon RX 9070 XT, the Linux v0.84 packaged runtime
used 9.7 CPU-seconds over a 45-second title and attract-mode run at the
120 Hz target. This run overlapped an SDK build. The render and presentation
threads accounted for more CPU time than the recompiled game threads.
GPU clock management and interpolation timing are unchanged.

The v0.85 host copies whole cartridge DMA words into RDRAM using native byte
swaps. It handles unaligned endpoints separately. Tests compared the resulting
bytes against the old loop for 768 offset and size combinations. The Linux
microbenchmark used GCC 15.3, SSSE3/SSE4.1, warm buffers and the median of
seven 256 MiB batches. The ratios below measure that copy alone.

| Transfer size | Speedup with aligned destination | Speedup with unaligned destination |
| --- | ---: | ---: |
| 64 B | 7.89× | 4.54× |
| 4 KiB | 15.99× | 15.27× |
| 256 KiB | 13.31× | 11.99× |

The game CPU and audio microcode execute as statically recompiled code.
RT64 translates the game's graphics commands to Vulkan. The native host
retains guest memory layout, task completion messages and the scheduler
because the game and audio ordering depend on them.

## Windows evidence

A fresh 30-second run of the Windows v0.84 payload at the 60 Hz target under
GE-Proton on the RX 9070 XT recorded 59.64 successful presentations per
second after the first reporting window, zero failed presentations and 899
audio tasks. The previous native Windows run used an RTX 2060. Its recorded
average was 59.17 presentations per second after the first reporting window.
Different hardware, graphics settings and execution environments limit the
comparison. The previous Windows QA host was unavailable for a new native run.

The documented Visual Studio build could not run here. The local clang-cl
probe lacked MSVC and Windows SDK import libraries. The LLVM-MinGW probe
also found incompatible Direct3D 12 headers in the pinned Plume dependency.
Standalone Windows x64 tests for DMA, EEPROM recovery and Unicode WAV capture
passed under Wine. The new Windows game executable and native performance
still need a Windows build and a run on physical hardware.
