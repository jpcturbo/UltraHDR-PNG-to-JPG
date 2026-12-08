# UltraHDRConverter (PNG → Ultra HDR JPEG)

A cross-platform (**Windows & Linux**) desktop drag-and-drop GUI built with **Python**, **PySide6**, and **Qt Quick (QML)** that converts **32-bit PQ Rec.2020 PNG** images into **ISO 21496-1 Ultra HDR Gain Map JPEGs** using `ffmpeg`, `ffprobe`, and Google's `libultrahdr` (`ultrahdr_app`).

> **Scope Note:** This current version is intentionally hardcoded for **PNG (`32-bit PQ Rec.2020`) → Ultra HDR Gain Map JPEG (`_uhdr.jpg`)**. Because the underlying `ffmpeg` + `libultrahdr` pipeline already supports raw/HDR streams and HEIF/AVIF targets, future versions can be extended to accept additional HDR input formats (e.g., OpenEXR, 16-bit TIFF, HLG/AVIF) or output containers without changing the core architecture.

![UltraHDRConverter UI](assets/screenshot.jpg)

---

## Features

- **Drag & Drop + Batch Queue:** Drop one or more `.png` files (or pick via file dialog) to process sequentially on a background worker thread.
- **Accurate BT.2020 + PQ Pipeline:**
  - Probes exact dimensions via `ffprobe` and enforces even width/height for `p010le`.
  - Extracts 10-bit `p010le` via `ffmpeg` using explicit BT.2020 limited-range matrix (`scale=out_color_matrix=bt2020:out_range=tv`).
  - Encodes ISO 21496-1 Gain Map JPEGs via `ultrahdr_app` (`-a 0 -C 2 -c 0 -t 2 -R 0`).
- **Content-Adaptive Auto Peak (`-L`):** Samples each PNG's 99th-percentile PQ luminance (capped at `600` nits) so highlights stay bright across monitors and mobile OLED displays while preserving full highlight headroom in `maxContentBoost`. Manual override is available when `Auto Peak` is unchecked.
- **Automatic Conflict Numbering:** Saves to your configured `output_dir` in `config.json` (defaults to `~/Pictures/UltraHDR` if left blank, and can be changed anytime in the UI) as `<name>_uhdr.jpg`, appending ` (1)`, ` (2)`, etc. on filename collisions.
- **Social Media Export (checked by default):** Optionally generates social-ready copies alongside the full-resolution `_uhdr.jpg`:
  - `<name>-SM.png` — `2048 px` long axis (preserves `cICP` BT.2020 + PQ tags)
  - `<name>_hdr-FB.mp4` — **Facebook HDR Video** (native aspect ratio, strictly static 10-bit HLG `arib-std-b67` BT.2020 HEVC/`hvc1` MP4, checked by default with a `3–30s` duration selector defaulting to `7s`; proportionally scaled via `zscale` Lanczos up to `1080×1920` portrait / `1920×1080` landscape with no cropping or black bars)
  - `<name>_uhdr-IG.jpg` — `1080 px` max width Ultra HDR JPEG (Instagram; skipped with a warning if the aspect ratio is outside Instagram's uncropped `3:4` to `1.91:1` feed range, and warns if width is below `320 px` or below the `1080 px` target for that ratio)
  - `<name>_uhdr-WA.jpg` — `1600 px` long axis Ultra HDR JPEG (WhatsApp standard photo; send main `_uhdr.jpg` as a Document for untouched full resolution)

---

## Repository Structure

```text
UltraHDRConverter/
├── assets/
│   ├── UltraHDRConverter.ico       # Application icon
│   └── screenshot.jpg              # Application screenshot
├── src/
│   ├── converter.py                # Core FFmpeg + ultrahdr_app conversion & social export logic
│   ├── main.py                     # PySide6 controller, QThread worker queue, desktop integration
│   └── ui/
│       └── Main.qml                # Capture One-inspired QML UI with geometric filigree frames
├── tests/
│   └── test_converter.py           # Unit & integration tests (conversion, conflict naming, QML smoke test)
├── tools/                          # Local CLI binaries (git-ignored; populated by setup.ps1 or falls back to PATH)
├── HDR Process Cheat Sheet reference.md
├── Run_UltraHDR_Converter.bat      # Windows double-click launcher
├── config.example.json             # Template for local config.json (output_dir)
├── requirements.txt
├── setup.ps1                       # Windows setup script (.venv, FFmpeg, ultrahdr_app.exe, optional shortcuts)
└── .gitignore
```

---

## Setup & Usage (Windows)

1. **Run the setup script** (creates `.venv`, installs `PySide6`, downloads FFmpeg, creates a blank `config.json` if missing, and builds `ultrahdr_app.exe` if CMake/Visual Studio C++ tools are present):
   ```powershell
   .\setup.ps1 -CreateShortcuts
   ```
2. **Launch the app:**
   - Double-click `Run_UltraHDR_Converter.bat`, or search **UltraHDRConverter** in the Windows Start Menu (if `-CreateShortcuts` was used).
3. **Run the test suite:**
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   ```

---

## Setup & Usage (Linux)

### 1. Install System Dependencies

- **Ubuntu / Debian:**
  ```bash
  sudo apt update
  sudo apt install -y python3 python3-venv python3-pip ffmpeg git cmake build-essential libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0
  ```
- **Fedora:**
  ```bash
  sudo dnf install -y python3 python3-pip ffmpeg-free git cmake gcc-c++
  ```
- **Arch Linux:**
  ```bash
  sudo pacman -S --needed python ffmpeg git cmake base-devel
  ```

### 2. Build `ultrahdr_app` from `google/libultrahdr`

Build the `ultrahdr_app` CLI and place it in `tools/` (or anywhere on your `PATH`):

```bash
git clone --depth 1 https://github.com/google/libultrahdr.git /tmp/libultrahdr
cmake -S /tmp/libultrahdr -B /tmp/libultrahdr-build -DUHDR_BUILD_DEPS=1 -DUHDR_ENABLE_HEIF=0 -DUHDR_BUILD_EXAMPLES=1
cmake --build /tmp/libultrahdr-build -j"$(nproc)" --target ultrahdr_app
mkdir -p tools
cp /tmp/libultrahdr-build/ultrahdr_app tools/
rm -rf /tmp/libultrahdr /tmp/libultrahdr-build
```

### 3. Set Up Python Environment & Config

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp config.example.json config.json
```

### 4. Launch & Run Tests

- **Launch the app:**
  ```bash
  .venv/bin/python src/main.py
  ```
- **Run the test suite:**
  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

---

## Notes on Binaries

- `ffmpeg`, `ffprobe`, and `ultrahdr_app` binaries exceed GitHub's 100 MB per-file push limit (for FFmpeg static builds), so `tools/`, `.venv/`, and `config.json` are excluded in `.gitignore`. On Windows they are populated by `setup.ps1`; on Linux `converter.py` checks `tools/` first and falls back to `PATH`.

---

## License

Licensed under the [MIT License](LICENSE) — Copyright (c) 2026 Jeff Chojnacki. Free to use, modify, and distribute with attribution.

Third-party tools (`FFmpeg`, `libultrahdr`, and `PySide6`) remain subject to their own respective licenses.
