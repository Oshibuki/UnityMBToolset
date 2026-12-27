# Installation & Setup Guide

UnityMBToolset supports **Windows** and **Linux** (Unity Editor-only). This guide covers both platforms; the Linux path uses native Linux external tools and does not need Wine.

## 1. Install Unity Hub

If you are new to Unity, you will first need to install Unity Hub, which manages your Unity projects and editor versions.
1. Download **Unity Hub** from the [official Unity website](https://unity.com/download).
2. Run the installer and create a free Unity account if you don't have one.
3. Open Unity Hub, go to the **Installs** tab, and install **Unity 6000.6.12f1** (the version in `ProjectSettings/ProjectVersion.txt`). On Linux, add the Linux Editor module and activate your license by signing in to Unity Hub.

![Install Unity Version](doc_images/installation/install_step_u_version.png)

## 2. Clone the Repository

Clone the project to your local machine using Git, or download it directly as a ZIP from GitHub:

```bash
git clone https://github.com/markpryk/UnityMBToolset.git
```
![Clone Repository](doc_images/installation/clone.png)

## 3. Linux Setup (Native Tools, No Wine)

### 3.1 Prerequisites

- Linux x86_64 (Ubuntu/Debian-family or equivalent) with `bash`, `chmod`, `python3 >= 3.8` and standard coreutils.
- Unity **6000.6.12f1** Linux Editor installed and licensed (Unity Hub).
- Optional for the GPU/shader verification script: `xvfb-run` (package `xvfb`) and Mesa software OpenGL (installed by default on most desktops). A physical GPU and a desktop session are recommended for final visual acceptance.
- **No Wine, PowerShell, Python 2, or Windows `.exe` tools are required on Linux.**

### 3.2 Install / Check the Native Tools

Every native tool lives in `Assets/MBEditor/ExternalTools/linux/`:

```bash
bash scripts/linux/setup-tools.sh          # sets +x and checks Python, shared libraries, probes
bash scripts/linux/setup-tools.sh --check  # verify only, does not modify files
```

The setup script checks:

- `python3 >= 3.8` (used by `ms_converter`, `mab_sco_unpack`, `mab_sco_repack`);
- executable bits on `texconv`, `brf_sync`, `ms_converter`, `mab_sco_unpack`, `mab_sco_repack`, `TerrainGenerator`;
- shared library resolution for the compiled binaries via `ldd`;
- 20 converter scripts under `ExternalTools/linux/ms_converters/`;
- safe read-only probes (`brf_sync --version`, `ms_converter --list --json`, `texconv --help`);
- presence of the matching Unity editor (warning only; Unity can be installed separately).

If a tool is missing its executable bit, either rerun the setup script or run `chmod +x Assets/MBEditor/ExternalTools/linux/<tool>`.

### 3.3 Verify the Installation

From the repository root:

```bash
bash scripts/linux/verify.sh
```

This runs, in order:

1. `setup-tools.sh --check` and `scripts/linux/check_release.py` (dead-asset / docs / CI / Linux tool checks);
2. `scripts/linux/smoke_tools.sh` (native SCO, ms_converter, texconv, brf_sync, TerrainGenerator against synthetic fixtures);
3. Unity batchmode compile (`-batchmode -nographics -quit`) with a compiler-error scan;
4. Unity EditMode tests (`-runTests -testPlatform EditMode`) with `failed="0"` assertion.

Logs are written to `Logs/linux-release.log`, `Logs/linux-smoke.log`, `Logs/linux-compile.log`, `Logs/linux-tests.log` and results to `TestResults/editmode.xml`. Override the editor location with `UNITY_PATH=/path/to/Editor/Unity`.

Optional GPU / compute-shader verification (needs no `-nographics`; uses Xvfb + Mesa software OpenGL by default):

```bash
bash scripts/linux/verify_gpu.sh
```

It writes `Logs/gpu-verification.json` and `Logs/linux-gpu.log`.

### 3.4 Open the Project and Configure Paths

1. Open **Unity Hub → Projects → Add → Add project from disk** and select the cloned `UnityMBToolset` folder.
2. Wait for the initial package import (requires network access to Unity packages and the `com.chaser324.unity-wireframe` git dependency).
3. In the editor, open **MBToolset → Settings** and configure the Mount & Blade: Warband directory:
   - **Native Linux install** (recommended): e.g. `~/.steam/steam/steamapps/common/MountBlade Warband` — must contain `mb_warband_linux`, `Modules/` and `Textures/`.
   - **Proton / Windows install**: a directory containing `mb_warband.exe`, plus `Modules/` and `Textures/`.
   - Directory/executable name matching is case-insensitive, so `modules`/`MODULES` and `textures`/`Textures` are accepted.
4. Open **MBToolset → Diagnostics → Linux Preflight** and confirm every native tool shows **[Available]**, and the Warband path is **Valid**.
5. Initialize **Native** in the Settings window, then use **MBToolset → Import Module** for other modules.

`MBTOOLSET_TOOLS_DIR` can override the external tools root (for custom/relocated tool installs).

### 3.5 Try Without a Warband Installation (Synthetic Sample)

For a pure synthetic desktop walkthrough (no game assets):

```bash
bash scripts/linux/prepare-synthetic-module.sh /tmp/umb-synthetic-warband
```

Then point **MBToolset → Settings** at `/tmp/umb-synthetic-warband` and follow `docs/linux/desktop-gui-acceptance.md`.

## 4. Windows Installation

1. Install Unity **6000.6.12f1** via Unity Hub.
2. Clone/download the repository and add the project in Unity Hub.
3. The Windows external tools keep their legacy layout under `Assets/MBEditor/ExternalTools/` (`texconv.exe`, `Converters/ms_converter.exe`, `MabScoTools/mab_sco_unpack.exe` / `mab_sco_repack.exe`, `TerrainGenerator/TerrainGenerator.exe`, `BrfSync/brf_sync.exe`). No Linux setup script is needed.
4. Open **MBToolset → Settings**, configure the Warband path (folder containing `mb_warband.exe` and `Modules/`), then initialize Native and import modules.
5. Before a release, run the manual regression checklist in `docs/linux/windows-regression-checklist.md`.

## 5. Known Limitations & Troubleshooting (Linux)

- **GUI interaction is not covered by headless tests.** `verify.sh` runs Unity with `-batchmode -nographics`; window clicks, folder pickers, dialogs and a full editor restart must be checked manually on a desktop session. See `docs/linux/desktop-gui-acceptance.md`.
- **GPU / Compute Shaders need a real graphics device.** `-nographics` uses the Null device and cannot compile shaders or run compute shaders; Erosion and Tint preview show a warning in that mode. Use `bash scripts/linux/verify_gpu.sh` (OpenGL Core via Xvfb/Mesa by default) and a physical GPU desktop session for final screenshot comparison; see `docs/linux/gpu-shader-verification.md`.
- **Warband path rejected**: confirm the folder contains both `Modules/` and `Textures/`, plus `mb_warband_linux` (native) or `mb_warband.exe` (Proton/Windows). Check permissions and casing.
- **Tool shows "Not executable"**: run `bash scripts/linux/setup-tools.sh` or `chmod +x Assets/MBEditor/ExternalTools/linux/<tool>`.
- **`python3` missing / too old**: install Python 3.8+ (`ms_converter` and the SCO tools are Python scripts); verify with `bash scripts/linux/setup-tools.sh --check`.
- **Unity not found by scripts**: install Unity 6000.6.12f1 via Unity Hub or set `UNITY_PATH=/path/to/Editor/Unity`.
- **Package restore / network errors on first open**: the project depends on Unity public packages and the git package `com.chaser324.unity-wireframe`; check proxy/network and `Packages/packages-lock.json`.
- **License decisions pending**: `TerrainGenerator` core upstream has no LICENSE file (extensions reimplemented from behavior/disassembly), `brf_sync` is GPL-2.0 with a vcglib GPLv3 text compatibility question, and `ms_converter` sources were recovered from the bundled upstream executable. These are user/legal decisions; details and evidence are recorded in `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`.
- **Windows WIC Fant pixel differences**: the Linux `texconv` reproduces the Wine-generated baseline (nearest-neighbour fallback); real Windows WIC Fant resampling of DDS mipmaps may differ in pixels while keeping dimensions/format/mip layout. See `PROVENANCE.md`.

## 6. Verification Records

- `docs/linux/iteration-1-verification.md` … `iteration-4-verification.md`: per-iteration verification records.
- `docs/linux/iteration-5-verification.md`: end-to-end import, release quality, compile/test logs and remaining risks.
- `docs/linux/real-mod-regression.md`: real Steam Warband Native regression (module structure, SCO/BRF/DDS/TerrainGenerator baselines, real scene pipeline, real heightmap Erosion/Tint compute, fixes and remaining desktop/Windows steps).
