"""Automated tests for converter logic, conflict indexing, and QML loading."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from converter import (
    ConversionError,
    DEFAULT_OUTPUT_DIR,
    check_ffmpeg_hlg_capabilities,
    compute_facebook_video_dims,
    compute_instagram_max_dims,
    compute_instagram_target_dims,
    compute_resized_dims,
    convert_png_to_facebook_hdr_video,
    convert_png_to_uhdr,
    find_tool,
    is_instagram_aspect_ratio_compatible,
    load_configured_output_dir,
    measure_pq_peak_nits,
    resolve_output_path,
    save_configured_output_dir,
)


class ConverterTests(unittest.TestCase):
    """Tests for tool discovery, conflict naming, conversion, and QML load."""

    def test_tools_exist_locally(self) -> None:
        for tool_name in ("ffmpeg", "ffprobe", "ultrahdr_app"):
            tool_path = find_tool(tool_name)
            self.assertTrue(tool_path.is_file(), f"Missing {tool_name}")
            self.assertEqual(tool_path.parent, ROOT_DIR / "tools")

    def test_conflict_resolution_windows_style(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            src = out_dir / "IMG_0001.png"

            p0 = resolve_output_path(src, out_dir)
            self.assertEqual(p0.name, "IMG_0001_uhdr.jpg")
            p0.touch()

            p1 = resolve_output_path(src, out_dir)
            self.assertEqual(p1.name, "IMG_0001_uhdr (1).jpg")
            p1.touch()

            p2 = resolve_output_path(src, out_dir)
            self.assertEqual(p2.name, "IMG_0001_uhdr (2).jpg")
            p2.touch()

            p3 = resolve_output_path(src, out_dir)
            self.assertEqual(p3.name, "IMG_0001_uhdr (3).jpg")

    def test_end_to_end_odd_dimension_png_conversion_and_conflict(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        ffprobe_bin = find_tool("ffprobe")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            input_png = tmp_dir / "canon_test.png"
            out_dir = tmp_dir / "out"

            # Create a 16-bit RGB PNG with odd dimensions (129x97) using ffmpeg
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=129x97:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(input_png),
                ],
                check=True,
            )

            res1 = convert_png_to_uhdr(
                input_png=input_png,
                output_dir=out_dir,
                base_quality=92,
                gainmap_quality=90,
                target_peak_nits=1000,
            )
            self.assertEqual(res1.width, 128)
            self.assertEqual(res1.height, 96)
            self.assertEqual(res1.peak_nits, 1000)
            self.assertEqual(res1.output_path.name, "canon_test_uhdr.jpg")
            self.assertTrue(res1.output_path.is_file())
            self.assertGreater(res1.output_path.stat().st_size, 0)

            # Verify output JPEG dimensions match even-cropped size
            probe = subprocess.run(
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
                    str(res1.output_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(probe.stdout.strip(), "128x96")

            # Verify Ultra HDR gain map metadata is valid via ultrahdr_app probe mode
            uhdr_probe = subprocess.run(
                [str(find_tool("ultrahdr_app")), "-m", "1", "-P", "-j", str(res1.output_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Ultra HDR Image: Yes", uhdr_probe.stdout)
            self.assertIn("--useBaseColorSpace 1", uhdr_probe.stdout)
            self.assertIn("--hdrCapacityMax 4.92611", uhdr_probe.stdout)

            jpg_bytes = res1.output_path.read_bytes()
            self.assertIn(b"urn:iso:std:iso:ts:21496:-1", jpg_bytes)
            self.assertIn(b"http://ns.adobe.com/hdr-gain-map/1.0/", jpg_bytes)

            # Run again with default auto peak to verify conflict resolution + measurement
            res2 = convert_png_to_uhdr(
                input_png=input_png,
                output_dir=out_dir,
            )
            self.assertEqual(res2.output_path.name, "canon_test_uhdr (1).jpg")
            self.assertTrue(res2.output_path.is_file())
            self.assertGreaterEqual(res2.peak_nits, 203)
            self.assertLessEqual(res2.peak_nits, 10000)

    def test_measure_pq_peak_nits_tracks_image_content(self) -> None:
        import struct

        ffmpeg_bin = find_tool("ffmpeg")

        def pq_oetf(nits: float) -> float:
            m1 = 2610.0 / 16384.0
            m2 = (2523.0 / 4096.0) * 128.0
            c1 = 3424.0 / 4096.0
            c2 = (2413.0 / 4096.0) * 32.0
            c3 = (2392.0 / 4096.0) * 32.0
            y = (nits / 10000.0) ** m1
            return ((c1 + c2 * y) / (1.0 + c3 * y)) ** m2

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            v_bg = round(pq_oetf(100.0) * 65535)
            v_hi = round(pq_oetf(450.0) * 65535)
            raw = tmp_dir / "peak450.raw"
            with open(raw, "wb") as f:
                for y in range(100):
                    for x in range(100):
                        v = v_hi if (x < 20 and y < 20) else v_bg  # 4% highlight area
                        f.write(struct.pack(">HHH", v, v, v))
            png = tmp_dir / "peak450.png"
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb48be",
                    "-s",
                    "100x100",
                    "-i",
                    str(raw),
                    str(png),
                ],
                check=True,
            )
            self.assertEqual(measure_pq_peak_nits(ffmpeg_bin, png), 450)

            # High speculars (>600 nits) cap at 600 so hdrCapacityMax stays bright
            v_spec = round(pq_oetf(2000.0) * 65535)
            raw_hi = tmp_dir / "peak2000.raw"
            with open(raw_hi, "wb") as f:
                for y in range(100):
                    for x in range(100):
                        v = v_spec if (x < 20 and y < 20) else v_bg
                        f.write(struct.pack(">HHH", v, v, v))
            png_hi = tmp_dir / "peak2000.png"
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb48be",
                    "-s",
                    "100x100",
                    "-i",
                    str(raw_hi),
                    str(png_hi),
                ],
                check=True,
            )
            self.assertEqual(measure_pq_peak_nits(ffmpeg_bin, png_hi), 600)

    def test_compute_resized_dims_preserves_ratio(self) -> None:
        self.assertEqual(compute_resized_dims(6000, 4000, 2048, require_even=False), (2048, 1365))
        self.assertEqual(compute_resized_dims(6000, 4000, 2048, require_even=True), (2048, 1366))
        self.assertEqual(compute_resized_dims(4000, 6000, 1440, require_even=True), (960, 1440))
        self.assertEqual(compute_resized_dims(1001, 701, 2048, require_even=True), (1000, 700))

    def test_compute_facebook_video_dims_native_aspect(self) -> None:
        # Portrait / square: up to 1080x1920, no upscaling
        self.assertEqual(compute_facebook_video_dims(4000, 5000), (1080, 1350))
        self.assertEqual(compute_facebook_video_dims(3000, 4000), (1080, 1440))
        self.assertEqual(compute_facebook_video_dims(3000, 3000), (1080, 1080))
        self.assertEqual(compute_facebook_video_dims(2160, 3840), (1080, 1920))
        self.assertEqual(compute_facebook_video_dims(1080, 2400), (864, 1920))
        self.assertEqual(compute_facebook_video_dims(400, 500), (400, 500))

        # Landscape: up to 1920x1080, no upscaling
        self.assertEqual(compute_facebook_video_dims(3840, 2160), (1920, 1080))
        self.assertEqual(compute_facebook_video_dims(2400, 1600), (1620, 1080))
        self.assertEqual(compute_facebook_video_dims(4000, 3000), (1440, 1080))
        self.assertEqual(compute_facebook_video_dims(2560, 1080), (1920, 810))
        self.assertEqual(compute_facebook_video_dims(1280, 720), (1280, 720))

        # Odd dimensions align down/even within bounds
        w, h = compute_facebook_video_dims(1081, 1920)
        self.assertLessEqual(w, 1080)
        self.assertLessEqual(h, 1920)
        self.assertEqual(w % 2, 0)
        self.assertEqual(h % 2, 0)

    def test_instagram_aspect_ratio_compatibility(self) -> None:
        # Compatible: 3:4 (0.75) through 1.91:1
        self.assertTrue(is_instagram_aspect_ratio_compatible(1080, 1440))
        self.assertTrue(is_instagram_aspect_ratio_compatible(1080, 1350))
        self.assertTrue(is_instagram_aspect_ratio_compatible(1080, 1080))
        self.assertTrue(is_instagram_aspect_ratio_compatible(2400, 1600))
        self.assertTrue(is_instagram_aspect_ratio_compatible(1920, 1080))
        self.assertTrue(is_instagram_aspect_ratio_compatible(1910, 1000))

        # Incompatible: 2:3 vertical, 9:16 vertical, 21:9 ultrawide, invalid dims
        self.assertFalse(is_instagram_aspect_ratio_compatible(1080, 1620))
        self.assertFalse(is_instagram_aspect_ratio_compatible(1080, 1920))
        self.assertFalse(is_instagram_aspect_ratio_compatible(2560, 1080))
        self.assertFalse(is_instagram_aspect_ratio_compatible(0, 1080))

    def test_instagram_max_and_target_dims_by_ratio(self) -> None:
        self.assertEqual(compute_instagram_max_dims(3000, 4000, require_even=True), (1080, 1440))
        self.assertEqual(compute_instagram_max_dims(1152, 1440, require_even=True), (1080, 1350))
        self.assertEqual(compute_instagram_max_dims(2000, 2000, require_even=True), (1080, 1080))
        self.assertEqual(compute_instagram_max_dims(2400, 1600, require_even=True), (1080, 720))
        self.assertEqual(compute_instagram_max_dims(1910, 1000, require_even=True), (1080, 566))

        # Scales down when wider than 1080, preserves (even-aligned) when <= 1080
        self.assertEqual(compute_instagram_target_dims(1152, 1440, require_even=True), (1080, 1350))
        self.assertEqual(compute_instagram_target_dims(1080, 1350, require_even=True), (1080, 1350))
        self.assertEqual(compute_instagram_target_dims(800, 1000, require_even=True), (800, 1000))

    def test_social_media_export_warns_when_ig_below_ratio_max_or_min_width(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            out_dir = tmp_dir / "out"

            # 240x300 (4:5): below 320 px Instagram minimum width
            tiny_png = tmp_dir / "tiny_4x5.png"
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=240x300:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(tiny_png),
                ],
                check=True,
            )
            res_tiny = convert_png_to_uhdr(
                input_png=tiny_png,
                output_dir=out_dir,
                social_media_export=True,
            )
            self.assertTrue((out_dir / "tiny_4x5_uhdr-IG.jpg").is_file())
            self.assertEqual(len(res_tiny.warnings), 1)
            self.assertIn("320 px minimum width", res_tiny.warnings[0])
            self.assertIn("1080×1350", res_tiny.warnings[0])

            # 640x800 (4:5): between 320 and 1080, warns below 1080x1350 max for 4:5
            mid_png = tmp_dir / "mid_4x5.png"
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=640x800:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(mid_png),
                ],
                check=True,
            )
            res_mid = convert_png_to_uhdr(
                input_png=mid_png,
                output_dir=out_dir,
                social_media_export=True,
            )
            self.assertTrue((out_dir / "mid_4x5_uhdr-IG.jpg").is_file())
            self.assertEqual(len(res_mid.warnings), 1)
            self.assertIn("1080×1350 max dimensions", res_mid.warnings[0])

    def test_social_media_export_skips_ig_and_warns_when_aspect_ratio_incompatible(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_png = tmp_dir / "tall_2x3.png"
            out_dir = tmp_dir / "out"

            # 200x300 (2:3 = 0.67:1) is taller than Instagram's 3:4 (0.75:1) minimum
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=200x300:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(src_png),
                ],
                check=True,
            )

            res = convert_png_to_uhdr(
                input_png=src_png,
                output_dir=out_dir,
                social_media_export=True,
                facebook_video_duration=3,
            )
            self.assertTrue(res.output_path.is_file())
            self.assertTrue((out_dir / "tall_2x3-SM.png").is_file())
            self.assertTrue((out_dir / "tall_2x3_hdr-FB.mp4").is_file())
            self.assertTrue((out_dir / "tall_2x3_uhdr-WA.jpg").is_file())
            self.assertFalse((out_dir / "tall_2x3_uhdr-FB.jpg").exists())
            self.assertFalse((out_dir / "tall_2x3_uhdr-IG.jpg").exists())
            self.assertEqual(len(res.extra_outputs), 3)
            self.assertEqual(len(res.warnings), 1)
            self.assertIn("Skipped -IG export", res.warnings[0])

    def test_social_media_export_creates_all_outputs_and_resolves_conflicts(self) -> None:
        import struct
        import zlib

        ffmpeg_bin = find_tool("ffmpeg")
        ffprobe_bin = find_tool("ffprobe")
        uhdr_bin = find_tool("ultrahdr_app")

        def inject_cicp(png_bytes: bytes) -> bytes:
            cicp_data = bytes([9, 16, 0, 1])
            crc = zlib.crc32(b"cICP" + cicp_data) & 0xFFFFFFFF
            chunk = struct.pack(">I", 4) + b"cICP" + cicp_data + struct.pack(">I", crc)
            return png_bytes[:33] + chunk + png_bytes[33:]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_png = tmp_dir / "social_test.png"
            out_dir = tmp_dir / "out"

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=2400x1600:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(src_png),
                ],
                check=True,
            )
            src_png.write_bytes(inject_cicp(src_png.read_bytes()))

            res1 = convert_png_to_uhdr(
                input_png=src_png,
                output_dir=out_dir,
                social_media_export=True,
            )
            expected_names = {
                "social_test_uhdr.jpg": ("2400x1600", True),
                "social_test-SM.png": ("2048x1365", False),
                "social_test_hdr-FB.mp4": ("1620x1080", False),
                "social_test_uhdr-IG.jpg": ("1080x720", True),
                "social_test_uhdr-WA.jpg": ("1600x1066", True),
            }
            self.assertFalse((out_dir / "social_test_uhdr-FB.jpg").exists())
            self.assertEqual(len(res1.extra_outputs), 4)
            for fname, (expected_dim, is_uhdr) in expected_names.items():
                fpath = out_dir / fname
                self.assertTrue(fpath.is_file(), f"Missing {fname}")
                dims = subprocess.run(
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
                        str(fpath),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip()
                self.assertEqual(dims, expected_dim, f"Unexpected dims for {fname}")
                if is_uhdr:
                    probe = subprocess.run(
                        [str(uhdr_bin), "-m", "1", "-P", "-j", str(fpath)],
                        capture_output=True,
                        text=True,
                        check=True,
                    ).stdout
                    self.assertIn("Ultra HDR Image: Yes", probe, f"{fname} missing gain map")

            # Verify PNG -SM preserved cICP PQ + BT.2020 tags
            sm_stream = subprocess.run(
                [
                    str(ffprobe_bin),
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=color_range,color_transfer,color_primaries",
                    "-of",
                    "default=noprint_wrappers=1",
                    str(out_dir / "social_test-SM.png"),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertIn("color_transfer=smpte2084", sm_stream)
            self.assertIn("color_primaries=bt2020", sm_stream)

            # Verify _hdr-FB.mp4 native HLG metadata, pixel format, hvc1 tag, and default 7s duration
            fb_stream = subprocess.run(
                [
                    str(ffprobe_bin),
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,pix_fmt,color_range,color_space,color_transfer,color_primaries,codec_tag_string,duration",
                    "-of",
                    "default=noprint_wrappers=1",
                    str(out_dir / "social_test_hdr-FB.mp4"),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertIn("width=1620", fb_stream)
            self.assertIn("height=1080", fb_stream)
            self.assertIn("pix_fmt=yuv420p10le", fb_stream)
            self.assertIn("color_transfer=arib-std-b67", fb_stream)
            self.assertIn("color_primaries=bt2020", fb_stream)
            self.assertIn("color_space=bt2020nc", fb_stream)
            self.assertIn("color_range=tv", fb_stream)
            self.assertIn("codec_tag_string=hvc1", fb_stream)
            self.assertIn("duration=7.000000", fb_stream)

            # Second run should conflict-suffix all 5 outputs with (1)
            res2 = convert_png_to_uhdr(
                input_png=src_png,
                output_dir=out_dir,
                social_media_export=True,
            )
            self.assertEqual(res2.output_path.name, "social_test_uhdr (1).jpg")
            for extra_name in (
                "social_test-SM (1).png",
                "social_test_hdr-FB (1).mp4",
                "social_test_uhdr-IG (1).jpg",
                "social_test_uhdr-WA (1).jpg",
            ):
                self.assertTrue((out_dir / extra_name).is_file(), f"Missing {extra_name}")

    def test_facebook_hdr_video_4x5_portrait_native_dims(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        ffprobe_bin = find_tool("ffprobe")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_png = tmp_dir / "portrait_4x5.png"
            out_dir = tmp_dir / "out"

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=1600x2000:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(src_png),
                ],
                check=True,
            )

            out_mp4 = convert_png_to_facebook_hdr_video(
                input_png=src_png,
                output_dir=out_dir,
                duration_seconds=3,
            )
            self.assertEqual(out_mp4.name, "portrait_4x5_hdr-FB.mp4")
            dims = subprocess.run(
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
                    str(out_mp4),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(dims, "1080x1350")

    def test_facebook_hdr_video_can_be_disabled_independently(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_png = tmp_dir / "no_fb.png"
            out_dir = tmp_dir / "out"

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=400x500:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(src_png),
                ],
                check=True,
            )

            res = convert_png_to_uhdr(
                input_png=src_png,
                output_dir=out_dir,
                social_media_export=True,
                facebook_video_export=False,
            )
            self.assertTrue((out_dir / "no_fb-SM.png").is_file())
            self.assertTrue((out_dir / "no_fb_uhdr-IG.jpg").is_file())
            self.assertTrue((out_dir / "no_fb_uhdr-WA.jpg").is_file())
            self.assertFalse((out_dir / "no_fb_hdr-FB.mp4").exists())
            self.assertEqual(len(res.extra_outputs), 3)

    def test_ffmpeg_hlg_capabilities_and_missing_support_handling(self) -> None:
        ffmpeg_bin = find_tool("ffmpeg")
        self.assertEqual(check_ffmpeg_hlg_capabilities(ffmpeg_bin), [])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src_png = tmp_dir / "cap_test.png"
            out_dir = tmp_dir / "out"
            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=200x250:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(src_png),
                ],
                check=True,
            )

            with mock.patch(
                "converter.check_ffmpeg_hlg_capabilities",
                return_value=["zscale filter", "libx265 encoder"],
            ):
                with self.assertRaises(ConversionError) as ctx:
                    convert_png_to_facebook_hdr_video(src_png, output_dir=out_dir)
                self.assertIn("zscale filter", str(ctx.exception))
                self.assertIn("libx265 encoder", str(ctx.exception))

                res = convert_png_to_uhdr(
                    input_png=src_png,
                    output_dir=out_dir,
                    social_media_export=True,
                )
                self.assertTrue(res.output_path.is_file())
                self.assertFalse((out_dir / "cap_test_hdr-FB.mp4").exists())
                self.assertTrue(any("Skipped -FB video export" in w for w in res.warnings))

    def test_qml_ui_loads_cleanly(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QUrl, qInstallMessageHandler
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtQuickControls2 import QQuickStyle
        from main import AppController

        qml_errors: list[str] = []

        def _msg_handler(_mode, _context, message: str) -> None:
            if "error" in message.lower() or "warning" in message.lower():
                qml_errors.append(message)

        prev_handler = qInstallMessageHandler(_msg_handler)
        try:
            QQuickStyle.setStyle("Fusion")
            app = QGuiApplication.instance() or QGuiApplication([])
            controller = AppController()
            engine = QQmlApplicationEngine()
            engine.rootContext().setContextProperty("backend", controller)
            engine.load(QUrl.fromLocalFile(str(SRC_DIR / "ui" / "Main.qml")))

            self.assertTrue(engine.rootObjects(), "QML root object failed to load")
            self.assertEqual(qml_errors, [], f"Unexpected QML messages: {qml_errors}")
            controller.shutdown()
            del engine
        finally:
            qInstallMessageHandler(prev_handler)

    def test_controller_enqueue_urls_async_queue(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtGui import QGuiApplication
        from main import AppController, HistoryModel

        ffmpeg_bin = find_tool("ffmpeg")
        app = QGuiApplication.instance() or QGuiApplication([])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            png_path = tmp_dir / "drop_sample.png"
            txt_path = tmp_dir / "ignore_me.txt"
            out_dir = tmp_dir / "out"
            txt_path.write_text("not an image", encoding="utf-8")

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=64x64:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(png_path),
                ],
                check=True,
            )

            controller = AppController(config_path=tmp_dir / "config.json")
            controller.outputDir = str(out_dir)
            controller.socialMediaExport = False

            loop = QEventLoop()
            def check_done() -> None:
                if not controller.isBusy and controller.queueCount == 0:
                    loop.quit()

            controller.isBusyChanged.connect(check_done)
            QTimer.singleShot(5000, loop.quit)

            controller.enqueueUrls([
                QUrl.fromLocalFile(str(png_path)),
                QUrl.fromLocalFile(str(txt_path)),
            ])
            loop.exec()

            model = controller.historyModel
            self.assertEqual(model.rowCount(), 1)
            idx = model.index(0, 0)
            self.assertEqual(model.data(idx, HistoryModel.StatusRole), "done")
            self.assertFalse(model.data(idx, HistoryModel.HasWarningRole))
            self.assertFalse(controller.statusWarning)
            self.assertEqual(model.data(idx, HistoryModel.OutputNameRole), "drop_sample_uhdr.jpg")
            self.assertEqual(model.data(idx, HistoryModel.DimensionsRole), "64×64")
            self.assertTrue((out_dir / "drop_sample_uhdr.jpg").is_file())
            controller.shutdown()

    def test_controller_surfaces_warning_when_ig_aspect_ratio_incompatible(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtGui import QGuiApplication
        from main import AppController, HistoryModel

        ffmpeg_bin = find_tool("ffmpeg")
        QGuiApplication.instance() or QGuiApplication([])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            png_path = tmp_dir / "wide_21x9.png"
            out_dir = tmp_dir / "out"

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=210x90:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(png_path),
                ],
                check=True,
            )

            controller = AppController(config_path=tmp_dir / "config.json")
            controller.outputDir = str(out_dir)

            loop = QEventLoop()

            def check_done() -> None:
                if not controller.isBusy and controller.queueCount == 0:
                    loop.quit()

            controller.isBusyChanged.connect(check_done)
            QTimer.singleShot(20000, loop.quit)

            controller.enqueueUrls([QUrl.fromLocalFile(str(png_path))])
            loop.exec()

            model = controller.historyModel
            self.assertEqual(model.rowCount(), 1)
            idx = model.index(0, 0)
            self.assertEqual(model.data(idx, HistoryModel.StatusRole), "done")
            self.assertTrue(model.data(idx, HistoryModel.HasWarningRole))
            self.assertIn("-IG skipped", model.data(idx, HistoryModel.SocialLabelRole))
            self.assertIn("Skipped -IG export", model.data(idx, HistoryModel.MessageRole))
            self.assertTrue(controller.statusWarning)
            self.assertFalse(controller.statusError)
            self.assertTrue((out_dir / "wide_21x9_hdr-FB.mp4").is_file())
            self.assertFalse((out_dir / "wide_21x9_uhdr-IG.jpg").exists())
            controller.shutdown()

    def test_controller_facebook_video_defaults_duration_and_async_export(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtGui import QGuiApplication
        from main import AppController, HistoryModel

        ffmpeg_bin = find_tool("ffmpeg")
        ffprobe_bin = find_tool("ffprobe")
        QGuiApplication.instance() or QGuiApplication([])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            png_path = tmp_dir / "portrait_4x5.png"
            out_dir = tmp_dir / "out"

            subprocess.run(
                [
                    str(ffmpeg_bin),
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=400x500:rate=1",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "rgb48be",
                    str(png_path),
                ],
                check=True,
            )

            controller = AppController(config_path=tmp_dir / "config.json")
            self.assertTrue(controller.socialMediaExport)
            self.assertTrue(controller.facebookVideoExport)
            self.assertEqual(controller.facebookVideoDuration, 7)

            # Duration clamps cleanly to 3..30
            controller.facebookVideoDuration = 1
            self.assertEqual(controller.facebookVideoDuration, 3)
            controller.facebookVideoDuration = 99
            self.assertEqual(controller.facebookVideoDuration, 30)
            controller.facebookVideoDuration = 4
            self.assertEqual(controller.facebookVideoDuration, 4)

            controller.outputDir = str(out_dir)

            loop = QEventLoop()

            def check_done() -> None:
                if not controller.isBusy and controller.queueCount == 0:
                    loop.quit()

            controller.isBusyChanged.connect(check_done)
            QTimer.singleShot(20000, loop.quit)

            controller.enqueueUrls([QUrl.fromLocalFile(str(png_path))])
            loop.exec()

            model = controller.historyModel
            self.assertEqual(model.rowCount(), 1)
            idx = model.index(0, 0)
            self.assertEqual(model.data(idx, HistoryModel.StatusRole), "done")

            fb_path = out_dir / "portrait_4x5_hdr-FB.mp4"
            self.assertTrue(fb_path.is_file())
            fb_probe = subprocess.run(
                [
                    str(ffprobe_bin),
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,pix_fmt,color_transfer,color_primaries,codec_tag_string,duration",
                    "-of",
                    "default=noprint_wrappers=1",
                    str(fb_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertIn("width=400", fb_probe)
            self.assertIn("height=500", fb_probe)
            self.assertIn("pix_fmt=yuv420p10le", fb_probe)
            self.assertIn("color_transfer=arib-std-b67", fb_probe)
            self.assertIn("color_primaries=bt2020", fb_probe)
            self.assertIn("codec_tag_string=hvc1", fb_probe)
            self.assertIn("duration=4.000000", fb_probe)
            controller.shutdown()

    def test_config_output_dir_load_and_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            self.assertEqual(load_configured_output_dir(cfg), DEFAULT_OUTPUT_DIR)

            cfg.write_text('{"output_dir": ""}', encoding="utf-8")
            self.assertEqual(load_configured_output_dir(cfg), DEFAULT_OUTPUT_DIR)

            custom = Path(tmp) / "CustomOut"
            save_configured_output_dir(custom, cfg)
            self.assertEqual(load_configured_output_dir(cfg), custom)


if __name__ == "__main__":
    unittest.main()
