*[Lire en français](README.fr.md)*

# Convert DDS — PNG ⇄ DDS converter for MSFS 2020 and 2024 liveries (Linux)

A graphical tool (Python + GTK 3) that batch-converts livery textures for **Microsoft Flight Simulator 2020 and 2024**: PNG to DDS (albd1, albd3, albd7, norm, comp, emis) and DDS to PNG. It also writes the `.PNG.DDS.json` file the simulator expects and can regenerate a livery's `layout.json`.

Author: iky_tg. Code written with the help of Claude (Anthropic).

## Why this tool

- Make liveries on Linux, without going through Windows.
- GIMP 2.10 reads DDS files badly.
- paint.net reads the **signed BC5** format used by MSFS for normal maps incorrectly: normal maps saved from paint.net look too light in the sim. This tool reads and writes that format correctly.

## Output formats

| Choice | DDS format | Note |
|---|---|---|
| albd1 | BC1 (DXT1) | small, enough for most liveries |
| albd3 | BC3 (DXT5) | smooth transparency |
| albd7 | BC7 sRGB | high quality |
| norm | signed BC5 (BC5S) | encoded by the program itself |
| comp | BC1, or linear BC7 | json with metal / roughness / AO flags |
| emis | BC1, or BC7 sRGB | |
| png | — | DDS to PNG (normal maps are decoded correctly) |

Mipmaps are always generated. Naming: `texture.png` gives `texture.PNG.DDS` and `texture.PNG.DDS.json`; `texture.PNG.DDS` gives `texture.png`.

## Features

- Short explanation of each format below the format list, and a **Help** tab (what each texture type is for, which one to choose).
- Batch processing, optional output folder (empty = next to the source file), optional overwrite.
- `.PNG.DDS.json` file with the right flags for each type (transparent albedo detected automatically).
- Regeneration of a livery's `layout.json` (root folder containing `manifest.json`).
- French or English interface depending on the system language (force with `--fr` or `--en`).
- GTK 3 interface that follows the system theme, with native file choosers; fallback Tk interface (`--tk`).
- **Settings** tab: checks dependencies, installs what is missing (password required), two checkboxes for the shortcuts (applications menu, desktop): they show whether each shortcut really exists; tick to create it, untick to remove it.
- **About** tab: author, licence, link to this repository.
- Launcher also from the command line: `python3 convertisseur_dds.py --installer-lanceur` (removal: `--retirer-lanceur`).

## Installation (Linux Mint / Ubuntu)

Easy way: install only `python3-numpy` and `python3-pil` (`sudo apt install python3-numpy python3-pil`), start the tool, then click **Install what is missing** in the Settings tab. Manual installation:

1. Python modules and interface:
   `sudo apt install python3-numpy python3-pil python3-gi gir1.2-gtk-3.0 python3-tk zenity`
2. AMD **Compressonator CLI** (engine for BC1, BC3, BC7), Linux `.deb` version: <https://github.com/GPUOpen-Tools/compressonator/releases>
   `sudo apt install ./compressonatorcli_linux_x86_64_4.6.0.deb` (installed in `/usr/local/compressonator`).
3. On Linux Mint 22 / Ubuntu 24.04, two OpenEXR 2.5 libraries are missing: download `libopenexr25` and `libilmbase25` (Ubuntu 22.04, <https://packages.ubuntu.com/jammy/amd64/libopenexr25/download> and `.../libilmbase25/download>`), extract them with `dpkg -x package.deb extrait_exr`, then copy `extrait_exr/usr/lib/x86_64-linux-gnu/.` into `/usr/local/compressonator/pkglibs/`. Check: `LD_LIBRARY_PATH=/usr/local/compressonator/pkglibs ldd /usr/local/compressonator/compressonatorcli-bin | grep "not found"` must print nothing.

The norm format and DDS to PNG conversion work without Compressonator.

## Running

```
git clone https://github.com/iky-tg/Convert_DDS.git
cd Convert_DDS
python3 convertisseur_dds.py
```

## Status

All formats have been validated in game in MSFS 2020 (Steam / Proton), including 4096 textures, as well as DDS to PNG conversion and batch processing. The DDS liveries produced also work in **MSFS 2024** for aircraft coming from 2020. Native 2024 aircraft need KTX2 textures, not supported yet.

## Windows (experimental)

The tool is made for Linux first. An experimental Windows version, not officially distributed, is built automatically by GitHub (**Actions** tab, `ConvertDDS-Windows` artifact). On first start, in the **Settings** tab, **Install what is missing** downloads Compressonator (about 76 MB, no administrator rights needed).

## Licence

MIT (see `LICENSE`).
