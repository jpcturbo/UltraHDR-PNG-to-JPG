"""Core PNG-to-Ultra-HDR JPEG conversion logic and filename conflict resolution."""

from __future__ import annotations

import array
import heapq
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

SRC_DIR = Path(__file__).resolve().parent
APP_DIR = SRC_DIR.parent
TOOLS_DIR = APP_DIR / "tools"
CONFIG_PATH = APP_DIR / "config.json"
DEFAULT_OUTPUT_DIR = Path.home() / "Pictures" / "UltraHDR"


def load_configured_output_dir(config_path: Path = CONFIG_PATH) -> Path:
    """Return output_dir from config.json, or fallback to ~/Pictures/UltraHDR."""
    if config_path.is_file():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            raw_dir = str(data.get("output_dir", "")).strip()
            if raw_dir:
                return Path(raw_dir)
        except (OSError, ValueError, TypeError):
            pass
    return DEFAULT_OUTPUT_DIR


def save_configured_output_dir(output_dir: Path, config_path: Path = CONFIG_PATH) -> None:
    """Persist the chosen output directory in local config.json."""
    data: dict[str, object] = {}
    if config_path.is_file():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError, TypeError):
            data = {}
    data["output_dir"] = str(output_dir)
    config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

SOCIAL_PNG_LONG_AXIS = 2048
SOCIAL_JPG_PROFILES: tuple[tuple[str, int], ...] = (
    ("-IG", 1080),
    ("-WA", 1600),
)
FB_VIDEO_LONG_EDGE = 1920
FB_VIDEO_SHORT_EDGE = 1080
FB_VIDEO_FPS = 30
FB_VIDEO_DEFAULT_DURATION = 7
FB_VIDEO_MIN_DURATION = 3
FB_VIDEO_MAX_DURATION = 30
IG_MIN_WIDTH = 320           # Below 320 px width, Instagram upscales to 320 px
IG_MAX_WIDTH = 1080          # Above 1080 px width, Instagram downscales to 1080 px
IG_MIN_ASPECT_RATIO = 0.75   # 3:4 portrait (1080x1440 max uncropped IG feed ratio)
IG_MAX_ASPECT_RATIO = 1.91   # 1.91:1 landscape (1080x566 max uncropped IG feed ratio)


@dataclass(frozen=True)
class ConversionResult:
    """Result of a single PNG-to-Ultra-HDR JPEG conversion."""

    input_path: Path
    output_path: Path
    width: int
    height: int
    peak_nits: int
    extra_outputs: tuple[Path, ...] = ()
    warnings: tuple[str, ...] = ()


class ConversionError(RuntimeError):
    """Raised when any step of the Ultra HDR conversion pipeline fails."""


def find_tool(name: str) -> Path:
    """Locate a required CLI binary in the local tools folder or PATH."""
    exe_name = f"{name}.exe" if os.name == "nt" and not name.endswith(".exe") else name
    local_candidate = TOOLS_DIR / exe_name
    if local_candidate.is_file():
        return local_candidate

    path_candidate = shutil.which(name)
    if path_candidate:
        return Path(path_candidate)

    raise ConversionError(
        f"Required tool '{exe_name}' was not found in '{TOOLS_DIR}' or on PATH."
    )


def resolve_output_path(
    input_png: Path,
    output_dir: Path,
    suffix: str = "_uhdr",
    ext: str = ".jpg",
) -> Path:
    """Return a non-conflicting output path in output_dir.

    Uses '<stem><suffix><ext>' first; on conflict appends ' (1)', ' (2)', etc.
    """
    base_name = f"{input_png.stem}{suffix}"

    candidate = output_dir / f"{base_name}{ext}"
    if not candidate.exists():
        return candidate

    index = 1
    while True:
        candidate = output_dir / f"{base_name} ({index}){ext}"
        if not candidate.exists():
            return candidate
        index += 1


def is_instagram_aspect_ratio_compatible(width: int, height: int) -> bool:
    """Return True if dimensions fit Instagram's uncropped feed range (3:4 to 1.91:1)."""
    if width <= 0 or height <= 0:
        return False
    ratio = width / height
    return IG_MIN_ASPECT_RATIO <= ratio <= IG_MAX_ASPECT_RATIO


def compute_instagram_max_dims(src_w: int, src_h: int, require_even: bool = True) -> tuple[int, int]:
    """Return Instagram's max un-downscaled (1080 px wide) dimensions for the image's ratio."""
    if src_w <= 0 or src_h <= 0:
        raise ValueError("Source dimensions must be positive.")
    raw_h = IG_MAX_WIDTH * (src_h / src_w)
    if require_even:
        max_h = max(2, 2 * round(raw_h / 2))
    else:
        max_h = max(1, round(raw_h))
    return IG_MAX_WIDTH, max_h


def compute_instagram_target_dims(
    src_w: int,
    src_h: int,
    require_even: bool = True,
) -> tuple[int, int]:
    """Scale down to 1080 px width when wider; preserve smaller dimensions without upscaling."""
    if src_w <= IG_MAX_WIDTH:
        if require_even:
            return max(2, src_w - (src_w % 2)), max(2, src_h - (src_h % 2))
        return src_w, src_h
    return compute_instagram_max_dims(src_w, src_h, require_even=require_even)


def compute_resized_dims(
    src_w: int,
    src_h: int,
    max_long_edge: int,
    require_even: bool = True,
) -> tuple[int, int]:
    """Scale (src_w, src_h) preserving aspect ratio so the long axis <= max_long_edge."""
    long_edge = max(src_w, src_h)
    if long_edge <= max_long_edge:
        if require_even:
            return max(2, src_w - (src_w % 2)), max(2, src_h - (src_h % 2))
        return src_w, src_h

    scale = max_long_edge / long_edge
    raw_w = src_w * scale
    raw_h = src_h * scale
    if require_even:
        return max(2, 2 * round(raw_w / 2)), max(2, 2 * round(raw_h / 2))
    return max(1, round(raw_w)), max(1, round(raw_h))


def compute_fit_dims(
    src_w: int,
    src_h: int,
    max_w: int,
    max_h: int,
    require_even: bool = True,
    allow_upscale: bool = False,
) -> tuple[int, int]:
    """Scale (src_w, src_h) proportionally to fit within (max_w, max_h) without cropping."""
    if src_w <= 0 or src_h <= 0 or max_w <= 0 or max_h <= 0:
        raise ValueError("Source and target dimensions must be positive.")

    scale = min(max_w / src_w, max_h / src_h)
    if not allow_upscale:
        scale = min(1.0, scale)
    raw_w = src_w * scale
    raw_h = src_h * scale
    if require_even:
        max_even_w = max(2, max_w - (max_w % 2))
        max_even_h = max(2, max_h - (max_h % 2))
        fitted_w = min(max_even_w, max(2, 2 * round(raw_w / 2)))
        fitted_h = min(max_even_h, max(2, 2 * round(raw_h / 2)))
        return fitted_w, fitted_h
    return min(max_w, max(1, round(raw_w))), min(max_h, max(1, round(raw_h)))


def compute_facebook_video_dims(
    src_w: int,
    src_h: int,
    require_even: bool = True,
) -> tuple[int, int]:
    """Compute native-aspect 1080p dimensions for Facebook Feed HDR video without padding."""
    if src_w <= src_h:
        max_w, max_h = FB_VIDEO_SHORT_EDGE, FB_VIDEO_LONG_EDGE
    else:
        max_w, max_h = FB_VIDEO_LONG_EDGE, FB_VIDEO_SHORT_EDGE
    return compute_fit_dims(
        src_w,
        src_h,
        max_w=max_w,
        max_h=max_h,
        require_even=require_even,
        allow_upscale=False,
    )


def _run_subprocess(args: list[str], step_name: str) -> subprocess.CompletedProcess[str]:
    """Run a CLI tool with no console window on Windows and raise on error."""
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            check=False,
            creationflags=creation_flags,
        )
    except OSError as exc:
        raise ConversionError(f"Failed to launch {step_name}: {exc}") from exc

    if proc.returncode != 0:
        details = (proc.stderr or proc.stdout or "").strip()
        suffix = f": {details}" if details else f" (exit code {proc.returncode})"
        raise ConversionError(f"{step_name} failed{suffix}")

    return proc


def probe_dimensions(ffprobe_bin: Path, input_png: Path) -> tuple[int, int]:
    """Read raw image dimensions via ffprobe."""
    proc = _run_subprocess(
        [
            str(ffprobe_bin),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(input_png),
        ],
        "ffprobe",
    )

    raw_dims = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else ""
    parts = raw_dims.split("x")
    if len(parts) != 2:
        raise ConversionError(f"Unexpected ffprobe dimension output: '{raw_dims}'")

    try:
        raw_w = int(parts[0])
        raw_h = int(parts[1])
    except ValueError as exc:
        raise ConversionError(f"Invalid dimensions from ffprobe: '{raw_dims}'") from exc

    if raw_w - (raw_w % 2) <= 0 or raw_h - (raw_h % 2) <= 0:
        raise ConversionError(f"Image dimensions too small for P010: {raw_w}x{raw_h}")

    return raw_w, raw_h


def probe_even_dimensions(ffprobe_bin: Path, input_png: Path) -> tuple[int, int]:
    """Read image dimensions via ffprobe and round down to even numbers for P010."""
    raw_w, raw_h = probe_dimensions(ffprobe_bin, input_png)
    return raw_w - (raw_w % 2), raw_h - (raw_h % 2)


def _pq_eotf_nits(pq_signal: float) -> float:
    """Convert normalized SMPTE ST.2084 PQ signal [0, 1] to luminance in nits."""
    if pq_signal <= 0.0:
        return 0.0
    m1 = 2610.0 / 16384.0
    m2 = (2523.0 / 4096.0) * 128.0
    c1 = 3424.0 / 4096.0
    c2 = (2413.0 / 4096.0) * 32.0
    c3 = (2392.0 / 4096.0) * 32.0
    n_pow = pq_signal ** (1.0 / m2)
    numerator = max(0.0, n_pow - c1)
    denominator = c2 - c3 * n_pow
    if denominator <= 0.0:
        return 10000.0
    return 10000.0 * ((numerator / denominator) ** (1.0 / m1))


def measure_pq_peak_nits(ffprobe_or_ffmpeg_bin: Path, input_png: Path) -> int:
    """Estimate target peak brightness (nits) for ISO 21496-1 hdrCapacityMax.

    Uses the 99th percentile of max(R, G, B) in PQ nits and caps at 600 nits so
    tiny high-nit speculars don't inflate hdrCapacityMax and dim highlights on
    typical HDR displays, while preserving full headroom in maxContentBoost.
    """
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            [
                str(ffprobe_or_ffmpeg_bin),
                "-v",
                "error",
                "-i",
                str(input_png),
                "-vf",
                "scale='min(640,iw)':-2:flags=neighbor",
                "-pix_fmt",
                "rgb48le",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            check=False,
            creationflags=creation_flags,
        )
    except OSError as exc:
        raise ConversionError(f"Failed to launch ffmpeg for peak measurement: {exc}") from exc

    if proc.returncode != 0:
        details = (proc.stderr.decode(errors="replace") if proc.stderr else "").strip()
        suffix = f": {details}" if details else f" (exit code {proc.returncode})"
        raise ConversionError(f"ffmpeg peak measurement failed{suffix}")

    samples = array.array("H")
    samples.frombytes(proc.stdout)
    if len(samples) < 3:
        return 600

    pixel_peaks = [
        max(samples[i], samples[i + 1], samples[i + 2])
        for i in range(0, len(samples) - 2, 3)
    ]
    top_count = max(1, int(len(pixel_peaks) * 0.01))  # 99th percentile
    percentile_val = heapq.nlargest(top_count, pixel_peaks)[-1]
    nits = round(_pq_eotf_nits(percentile_val / 65535.0))
    return max(203, min(600, nits))


def _encode_uhdr_jpeg(
    ffmpeg_bin: Path,
    ultrahdr_bin: Path,
    input_png: Path,
    raw_file: Path,
    out_jpg: Path,
    crop_w: int,
    crop_h: int,
    target_w: int,
    target_h: int,
    base_quality: int,
    gainmap_quality: int,
    peak_nits: int,
) -> None:
    """Extract P010LE frames (optionally Lanczos-scaled) and encode an Ultra HDR JPEG."""
    if target_w == crop_w and target_h == crop_h:
        vf_filter = f"crop={crop_w}:{crop_h}:0:0,scale=out_color_matrix=bt2020:out_range=tv"
    else:
        vf_filter = (
            f"crop={crop_w}:{crop_h}:0:0,"
            f"scale={target_w}:{target_h}:flags=lanczos:out_color_matrix=bt2020:out_range=tv"
        )

    _run_subprocess(
        [
            str(ffmpeg_bin),
            "-y",
            "-v",
            "error",
            "-i",
            str(input_png),
            "-vf",
            vf_filter,
            "-pix_fmt",
            "p010le",
            "-f",
            "rawvideo",
            str(raw_file),
        ],
        "ffmpeg",
    )

    _run_subprocess(
        [
            str(ultrahdr_bin),
            "-m",
            "0",
            "-p",
            str(raw_file),
            "-w",
            str(target_w),
            "-h",
            str(target_h),
            "-a",
            "0",
            "-C",
            "2",
            "-c",
            "0",
            "-t",
            "2",
            "-R",
            "0",
            "-M",
            "0",
            "-L",
            str(peak_nits),
            "-q",
            str(base_quality),
            "-Q",
            str(gainmap_quality),
            "-z",
            str(out_jpg),
        ],
        "ultrahdr_app",
    )

    if not out_jpg.is_file() or out_jpg.stat().st_size == 0:
        raise ConversionError(f"ultrahdr_app produced no output at: {out_jpg}")


def check_ffmpeg_hlg_capabilities(ffmpeg_bin: Path) -> list[str]:
    """Return a list of missing FFmpeg features required for HLG HEVC video encoding."""
    missing: list[str] = []

    filters_proc = _run_subprocess(
        [str(ffmpeg_bin), "-hide_banner", "-filters"],
        "ffmpeg (-filters)",
    )
    if not re.search(r"(?m)^\s*[T\.][S\.][C\.]\s+zscale\b", filters_proc.stdout):
        missing.append("zscale filter")

    encoders_proc = _run_subprocess(
        [str(ffmpeg_bin), "-hide_banner", "-encoders"],
        "ffmpeg (-encoders)",
    )
    if not re.search(r"(?m)^\s*V[F\.][S\.][X\.][B\.][D\.]\s+libx265\b", encoders_proc.stdout):
        missing.append("libx265 encoder")

    return missing


def convert_png_to_facebook_hdr_video(
    input_png: Path,
    output_dir: Path | None = None,
    duration_seconds: int = FB_VIDEO_DEFAULT_DURATION,
    progress_cb: Callable[[str], None] | None = None,
    ffmpeg_bin: Path | None = None,
    ffprobe_bin: Path | None = None,
    src_dimensions: tuple[int, int] | None = None,
) -> Path:
    """Convert a 32-bit PQ Rec.2020 PNG into a static native-aspect 10-bit HLG Facebook MP4."""
    input_path = Path(input_png)
    out_dir = Path(output_dir) if output_dir is not None else load_configured_output_dir()

    if not input_path.is_file():
        raise ConversionError(f"Input file does not exist: {input_path}")
    if input_path.suffix.lower() != ".png":
        raise ConversionError(f"Expected a .png file, got: {input_path.name}")
    if not (FB_VIDEO_MIN_DURATION <= duration_seconds <= FB_VIDEO_MAX_DURATION):
        raise ConversionError(
            f"Facebook HDR video duration must be {FB_VIDEO_MIN_DURATION}..{FB_VIDEO_MAX_DURATION}s "
            f"(got {duration_seconds}s)"
        )

    resolved_ffmpeg = ffmpeg_bin if ffmpeg_bin is not None else find_tool("ffmpeg")
    resolved_ffprobe = ffprobe_bin if ffprobe_bin is not None else find_tool("ffprobe")

    missing_caps = check_ffmpeg_hlg_capabilities(resolved_ffmpeg)
    if missing_caps:
        raise ConversionError(
            f"FFmpeg at '{resolved_ffmpeg}' is missing required support for Facebook HDR video: "
            f"{', '.join(missing_caps)}."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_w, raw_h = (
        src_dimensions
        if src_dimensions is not None
        else probe_dimensions(resolved_ffprobe, input_path)
    )
    target_w, target_h = compute_facebook_video_dims(raw_w, raw_h, require_even=True)
    out_mp4 = resolve_output_path(input_path, out_dir, suffix="_hdr-FB", ext=".mp4")

    if progress_cb:
        progress_cb(
            f"Encoding Facebook HDR Video ({out_mp4.name}, "
            f"{target_w}×{target_h} HLG, {duration_seconds}s)..."
        )

    vf_filter = (
        f"zscale=w={target_w}:h={target_h}:f=lanczos:"
        "tin=smpte2084:pin=bt2020:min=gbr:rin=full:"
        "t=arib-std-b67:m=bt2020nc:p=bt2020:r=limited,"
        "format=yuv420p10le"
    )
    _run_subprocess(
        [
            str(resolved_ffmpeg),
            "-y",
            "-v",
            "error",
            "-loop",
            "1",
            "-framerate",
            str(FB_VIDEO_FPS),
            "-t",
            str(duration_seconds),
            "-i",
            str(input_path),
            "-vf",
            vf_filter,
            "-c:v",
            "libx265",
            "-crf",
            "16",
            "-preset",
            "slow",
            "-tag:v",
            "hvc1",
            "-movflags",
            "+faststart",
            "-color_primaries",
            "bt2020",
            "-color_trc",
            "arib-std-b67",
            "-colorspace",
            "bt2020nc",
            "-x265-params",
            "hdr-opt=1:repeat-headers=1:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
            str(out_mp4),
        ],
        "ffmpeg (Facebook HDR Video)",
    )

    if not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        raise ConversionError(f"ffmpeg produced no Facebook HDR video output at: {out_mp4}")

    return out_mp4


def convert_png_to_uhdr(
    input_png: Path,
    output_dir: Path | None = None,
    base_quality: int = 92,
    gainmap_quality: int = 90,
    target_peak_nits: int | None = None,
    social_media_export: bool = False,
    facebook_video_export: bool = True,
    facebook_video_duration: int = FB_VIDEO_DEFAULT_DURATION,
    progress_cb: Callable[[str], None] | None = None,
) -> ConversionResult:
    """Convert a 32-bit PQ Rec.2020 PNG into an ISO 21496-1 Ultra HDR JPEG."""
    input_path = Path(input_png)
    out_dir = Path(output_dir) if output_dir is not None else load_configured_output_dir()

    if not input_path.is_file():
        raise ConversionError(f"Input file does not exist: {input_path}")
    if input_path.suffix.lower() != ".png":
        raise ConversionError(f"Expected a .png file, got: {input_path.name}")
    if not (1 <= base_quality <= 100):
        raise ConversionError(f"Base quality must be 1..100 (got {base_quality})")
    if not (1 <= gainmap_quality <= 100):
        raise ConversionError(f"Gain map quality must be 1..100 (got {gainmap_quality})")
    if target_peak_nits is not None and not (203 <= target_peak_nits <= 10000):
        raise ConversionError(
            f"Target peak brightness must be 203..10000 nits (got {target_peak_nits})"
        )
    if social_media_export and facebook_video_export and not (
        FB_VIDEO_MIN_DURATION <= facebook_video_duration <= FB_VIDEO_MAX_DURATION
    ):
        raise ConversionError(
            f"Facebook HDR video duration must be {FB_VIDEO_MIN_DURATION}..{FB_VIDEO_MAX_DURATION}s "
            f"(got {facebook_video_duration}s)"
        )

    ffprobe_bin = find_tool("ffprobe")
    ffmpeg_bin = find_tool("ffmpeg")
    ultrahdr_bin = find_tool("ultrahdr_app")

    out_dir.mkdir(parents=True, exist_ok=True)

    if progress_cb:
        progress_cb("Reading image dimensions...")
    raw_w, raw_h = probe_dimensions(ffprobe_bin, input_path)
    width = raw_w - (raw_w % 2)
    height = raw_h - (raw_h % 2)

    if target_peak_nits is None:
        if progress_cb:
            progress_cb("Measuring image HDR peak brightness...")
        resolved_peak_nits = measure_pq_peak_nits(ffmpeg_bin, input_path)
    else:
        resolved_peak_nits = target_peak_nits

    extra_outputs: list[Path] = []
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="uhdr_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        raw_file = tmp_path / f"{input_path.stem}_tmp.raw"
        out_jpg = resolve_output_path(input_path, out_dir, suffix="_uhdr", ext=".jpg")

        if progress_cb:
            progress_cb(f"Encoding Ultra HDR JPEG ({out_jpg.name}, {width}×{height})...")
        _encode_uhdr_jpeg(
            ffmpeg_bin=ffmpeg_bin,
            ultrahdr_bin=ultrahdr_bin,
            input_png=input_path,
            raw_file=raw_file,
            out_jpg=out_jpg,
            crop_w=width,
            crop_h=height,
            target_w=width,
            target_h=height,
            base_quality=base_quality,
            gainmap_quality=gainmap_quality,
            peak_nits=resolved_peak_nits,
        )

        if social_media_export:
            sm_w, sm_h = compute_resized_dims(
                raw_w, raw_h, SOCIAL_PNG_LONG_AXIS, require_even=False
            )
            sm_png = resolve_output_path(input_path, out_dir, suffix="-SM", ext=".png")
            if progress_cb:
                progress_cb(f"Saving resized PNG ({sm_png.name}, {sm_w}×{sm_h})...")
            _run_subprocess(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(input_path),
                    "-vf",
                    f"scale={sm_w}:{sm_h}:flags=lanczos",
                    str(sm_png),
                ],
                "ffmpeg",
            )
            extra_outputs.append(sm_png)

            for postfix, profile_limit in SOCIAL_JPG_PROFILES:
                if postfix == "-IG":
                    ratio = width / height
                    if not is_instagram_aspect_ratio_compatible(width, height):
                        warnings.append(
                            f"Skipped -IG export: aspect ratio {ratio:.2f}:1 ({width}×{height}) "
                            "is outside Instagram's uncropped feed range (3:4 max 1080×1440 to 1.91:1 max 1080×566). "
                            "Crop before converting to preserve HDR."
                        )
                        continue

                    max_ig_w, max_ig_h = compute_instagram_max_dims(width, height, require_even=True)
                    tw, th = compute_instagram_target_dims(width, height, require_even=True)
                    if width < IG_MIN_WIDTH:
                        warnings.append(
                            f"-IG ({tw}×{th}) is below Instagram's 320 px minimum width "
                            f"(max for {ratio:.2f}:1 is {max_ig_w}×{max_ig_h}); Instagram will upscale to 320 px."
                        )
                    elif width < max_ig_w:
                        warnings.append(
                            f"-IG ({tw}×{th}) is below Instagram's {max_ig_w}×{max_ig_h} max dimensions "
                            f"for its {ratio:.2f}:1 aspect ratio."
                        )
                else:
                    tw, th = compute_resized_dims(width, height, profile_limit, require_even=True)
                social_jpg = resolve_output_path(
                    input_path, out_dir, suffix=f"_uhdr{postfix}", ext=".jpg"
                )
                if progress_cb:
                    progress_cb(
                        f"Encoding {postfix[1:]} Ultra HDR ({social_jpg.name}, {tw}×{th})..."
                    )
                _encode_uhdr_jpeg(
                    ffmpeg_bin=ffmpeg_bin,
                    ultrahdr_bin=ultrahdr_bin,
                    input_png=input_path,
                    raw_file=raw_file,
                    out_jpg=social_jpg,
                    crop_w=width,
                    crop_h=height,
                    target_w=tw,
                    target_h=th,
                    base_quality=base_quality,
                    gainmap_quality=gainmap_quality,
                    peak_nits=resolved_peak_nits,
                )
                extra_outputs.append(social_jpg)

            if facebook_video_export:
                try:
                    fb_mp4 = convert_png_to_facebook_hdr_video(
                        input_png=input_path,
                        output_dir=out_dir,
                        duration_seconds=facebook_video_duration,
                        progress_cb=progress_cb,
                        ffmpeg_bin=ffmpeg_bin,
                        ffprobe_bin=ffprobe_bin,
                        src_dimensions=(raw_w, raw_h),
                    )
                    extra_outputs.append(fb_mp4)
                except ConversionError as exc:
                    warnings.append(f"Skipped -FB video export: {exc}")

    return ConversionResult(
        input_path=input_path,
        output_path=out_jpg,
        width=width,
        height=height,
        peak_nits=resolved_peak_nits,
        extra_outputs=tuple(extra_outputs),
        warnings=tuple(warnings),
    )
