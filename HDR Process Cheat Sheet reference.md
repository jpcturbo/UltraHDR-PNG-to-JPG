### 1. One-Time Global Settings (`Edit → Settings`)

Configure these once so Affinity Photo 2 preserves 32-bit float headroom from `.CR3` RAW import through display preview:

| Menu Path | Setting | Value | Why |
| --- | --- | --- | --- |
| **Assistant → Develop Assistant** | RAW output format | `RGB (32 bit HDR)` | Retains 14-bit sensor highlight data above diffuse white (`1.0`). |
| **Assistant → Develop Assistant** | Tone curve | `Take no action` | Prevents an automatic SDR S-curve from compressing highlight headroom. |
| **Assistant → Develop Assistant** | Exposure bias | `Take no action` | Leaves highlight placement strictly under your manual control. |
| **Color** | Enable HDR by default in 32-bit RGB Views | **Checked** | Automatically engages HDR output when opening or re-opening 32-bit files. |

*(Windows 11 prerequisite: **Settings → System → Display → Use HDR** must be **On**.)*

---

### 2. 32-Bit Preview Panel (`Window → 32-bit Preview`)

These controls govern how your monitor displays the canvas—**they do not modify the exported image**:

* **Enable HDR:** Checked
* **Monitor reference white (nits):** `100`–`200` (match your Windows *SDR content brightness* slider so values above `1.0` have visible display headroom; leaving this at `1000` hides HDR highlights)
* **Exposure:** `0` *(must stay at `0` so preview brightness matches exported pixel values)*
* **Gamma:** `1.0` *(must stay at `1.0`)*
* **Display Transform:** `ICC Display Transform`
* **Clip to Max (Peak) / Clip warning:** Off while grading; toggle **On** briefly to check if specular highlights clip at your monitor's peak brightness.

---

### 3. HDR Editing Rules (Layers Panel)

* **Shape HDR with Adjustment Layers, not Preview sliders:** Use **Exposure** and **Levels** adjustment layers in the **Layers** panel. In **Levels**, adjusting **White Level** and **Gamma** gives cleaner control over specular roll-off than Curves.
* **Keep diffuse whites at or below `1.0`:** Hover over normal white surfaces (paint, fur, paper, clouds) and check the **Info** panel. Keep them around `0.85–1.00`; push only true light sources and specular reflections above `1.0`.
* **Ignore the Export dialog preview:** Affinity's Export window renders in SDR and clamps everything above `1.0` to flat white. Verify the real result by dragging the exported PNG into Chrome.

---

### 4. Export Settings (`File → Export`)

#### A. Web, Chrome, & Ultra HDR Pipeline Master (`PNG-HDR`)

Use this exact preset whenever exporting for Chrome viewing or converting to Instagram Ultra HDR:

| Setting | Value | Critical Note |
| --- | --- | --- |
| **Format** | `PNG` | — |
| **Preset** | `PNG-HDR (PQ, Rec.2020, Full range)` | Must select this preset; plain `PNG` omits HDR tags. |
| **Pixel format** | `RGB 32-Bit` | Preserves floating-point values above `1.0`. |
| **Primaries** | `BT.2020` | — |
| **Transfer Function** | `PQ` | Writes `cICP` ST 2084 metadata for HDR browsers. |
| **Full Range** | **Checked** | Unchecking compresses dynamic range to SDR. |
| **Embed ICC profiles** | **Unchecked** | Prevents Chrome from prioritizing an SDR ICC tag over `cICP`. |

#### B. Archival Master (`OpenEXR`)

* **Format:** `OpenEXR` | **Pixel format:** `RGB 32-bit` (or `Half-float 16-bit`) | **Compression:** `ZIP` or `PIZ` (lossless linear master; not for direct web/phone viewing).
* **Do not use:** Affinity V2's `JPEG XL` exporter (clamps values to SDR) or standard 8/16-bit formats.

---

### 5. Instagram & Mobile Conversion (`PNG-HDR` → Ultra HDR JPEG)

Instagram strips HDR from 32-bit PNGs, so convert the `PNG-HDR` to an **ISO 21496-1 Gain Map JPEG** before uploading:

1. **Convert via CLI (`FFmpeg` + `libultrahdr`) or launch [Run_UltraHDR_Converter.bat](Run_UltraHDR_Converter.bat):**
```powershell
# 1. Extract 10-bit P010 raw frames (enforce even dimensions + BT.2020 limited range)
ffmpeg -y -i input_hdr.png -vf "crop=trunc(iw/2)*2:trunc(ih/2)*2:0:0,scale=out_color_matrix=bt2020:out_range=tv" -pix_fmt p010le -f rawvideo hdr.raw

# 2. Encode Ultra HDR Gain Map JPEG (-C 2 = HDR BT.2100/2020, -c 0 = SDR BT.709, -t 2 = PQ, -a 0 = P010, -R 0 = narrow range, -M 0 = single-channel gain map for XMP+ISO, -L = actual image peak nits)
ultrahdr_app -m 0 -p hdr.raw -w <EVEN_WIDTH> -h <EVEN_HEIGHT> -a 0 -C 2 -c 0 -t 2 -R 0 -M 0 -L <IMAGE_PEAK_NITS> -q 92 -Q 90 -z output_uhdr.jpg
```


2. **Prepare for Instagram (`-IG`):** Crop your source `PNG-HDR` to an uncropped Instagram feed aspect ratio (`3:4` max `1080×1440` through `1.91:1` max `1080×566`, e.g., `4:5` = `1080×1350`) before converting so `UltraHDRConverter` produces `<name>_uhdr-IG.jpg` (`1080 px` max width, single-channel `-M 0`, dual XMP + ISO 21496-1 metadata).
3. **Upload Option A — Desktop Web (`instagram.com` in Chrome on Windows HDR PC):**
   * Select `<name>_uhdr-IG.jpg` in the web post creator (it will render in HDR in the initial crop screen).
   * Click the crop icon and switch from `1:1` to **Original**; do not apply any filters, crops, or adjustments.
   * Click **Next** and **Share**. *(Note: the preview during the finalization steps appears as SDR in the browser UI, which is normal—the published post retains HDR.)*
4. **Upload Option B — Mobile App (iPhone, Pixel, or Galaxy S24+ / newer):**
   * Transfer `<name>_uhdr-IG.jpg` unmodified via USB, AirDrop, Quick Share, or full-resolution cloud download (never SMS/MMS or messaging apps).
   * In Instagram, enable **Settings and activity → Media quality → Upload at highest quality**, then post to your **Feed** without applying any filters, crops, or adjustments (note: older Android phones lacking native Ultra HDR photo support, such as the Galaxy S23 Ultra, may flatten uploads to SDR in the mobile app).