"""PySide6 + QML GUI application for converting 32-bit PQ PNGs to Ultra HDR JPEGs."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    QPointF,
    QRectF,
    QThread,
    QUrl,
    Qt,
    Property,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

from converter import (
    CONFIG_PATH,
    ConversionError,
    DEFAULT_OUTPUT_DIR,
    FB_VIDEO_DEFAULT_DURATION,
    FB_VIDEO_MAX_DURATION,
    FB_VIDEO_MIN_DURATION,
    convert_png_to_uhdr,
    load_configured_output_dir,
    save_configured_output_dir,
)


@dataclass
class JobEntry:
    """Represents one queued, active, or finished conversion item."""

    source_name: str
    source_path: str
    output_name: str = ""
    output_path: str = ""
    dimensions: str = ""
    peak_label: str = ""
    social_label: str = ""
    status: str = "queued"  # queued | converting | done | error
    has_warning: bool = False
    message: str = "Waiting in queue..."


class HistoryModel(QAbstractListModel):
    """List model backing the conversion history / queue view in QML."""

    SourceNameRole = Qt.UserRole + 1
    SourcePathRole = Qt.UserRole + 2
    OutputNameRole = Qt.UserRole + 3
    OutputPathRole = Qt.UserRole + 4
    DimensionsRole = Qt.UserRole + 5
    PeakLabelRole = Qt.UserRole + 6
    SocialLabelRole = Qt.UserRole + 7
    StatusRole = Qt.UserRole + 8
    HasWarningRole = Qt.UserRole + 9
    MessageRole = Qt.UserRole + 10

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._items: list[JobEntry] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        item = self._items[index.row()]
        role_map = {
            self.SourceNameRole: item.source_name,
            self.SourcePathRole: item.source_path,
            self.OutputNameRole: item.output_name,
            self.OutputPathRole: item.output_path,
            self.DimensionsRole: item.dimensions,
            self.PeakLabelRole: item.peak_label,
            self.SocialLabelRole: item.social_label,
            self.StatusRole: item.status,
            self.HasWarningRole: item.has_warning,
            self.MessageRole: item.message,
        }
        return role_map.get(role)

    def roleNames(self) -> dict[int, bytes]:  # noqa: N802
        return {
            self.SourceNameRole: b"sourceName",
            self.SourcePathRole: b"sourcePath",
            self.OutputNameRole: b"outputName",
            self.OutputPathRole: b"outputPath",
            self.DimensionsRole: b"dimensions",
            self.PeakLabelRole: b"peakLabel",
            self.SocialLabelRole: b"socialLabel",
            self.StatusRole: b"status",
            self.HasWarningRole: b"hasWarning",
            self.MessageRole: b"message",
        }

    def prepend_entry(self, entry: JobEntry) -> int:
        """Insert a new entry at the top of the list and return its row index."""
        self.beginInsertRows(QModelIndex(), 0, 0)
        self._items.insert(0, entry)
        self.endInsertRows()
        return 0

    def append_entry(self, entry: JobEntry) -> JobEntry:
        """Append an entry at the end of the list."""
        row = len(self._items)
        self.beginInsertRows(QModelIndex(), row, row)
        self._items.append(entry)
        self.endInsertRows()
        return entry

    def update_entry(self, entry: JobEntry, **changes: object) -> None:
        """Mutate fields on an existing entry and notify QML views."""
        for key, value in changes.items():
            setattr(entry, key, value)
        try:
            row = self._items.index(entry)
        except ValueError:
            return
        idx = self.index(row, 0)
        self.dataChanged.emit(idx, idx)

    def clear_completed(self) -> None:
        """Remove finished/error entries while preserving active or queued ones."""
        kept = [item for item in self._items if item.status in ("queued", "converting")]
        self.beginResetModel()
        self._items = kept
        self.endResetModel()


class ConversionWorker(QObject):
    """Runs PNG-to-Ultra-HDR conversions sequentially on a background QThread."""

    stepProgress = Signal(object, str)
    jobFinished = Signal(object, bool, bool, str, str, str, str, str)

    @Slot(object, str, str, int, int, int, bool, bool, int)
    def processJob(
        self,
        entry: JobEntry,
        input_path: str,
        output_dir: str,
        base_quality: int,
        gainmap_quality: int,
        target_peak_nits: int,
        social_media_export: bool,
        facebook_video_export: bool,
        facebook_video_duration: int,
    ) -> None:
        try:
            resolved_peak_arg = None if target_peak_nits <= 0 else target_peak_nits
            result = convert_png_to_uhdr(
                input_png=Path(input_path),
                output_dir=Path(output_dir),
                base_quality=base_quality,
                gainmap_quality=gainmap_quality,
                target_peak_nits=resolved_peak_arg,
                social_media_export=social_media_export,
                facebook_video_export=facebook_video_export,
                facebook_video_duration=facebook_video_duration,
                progress_cb=lambda msg: self.stepProgress.emit(entry, msg),
            )
            dims = f"{result.width}×{result.height}"
            peak_label = f"{result.peak_nits} nits"
            has_warning = bool(result.warnings)
            if has_warning:
                skipped_tags: list[str] = []
                if any("Skipped -IG" in w for w in result.warnings):
                    skipped_tags.append("-IG")
                if any("Skipped -FB" in w for w in result.warnings):
                    skipped_tags.append("-FB")
                if skipped_tags:
                    skipped_note = f"{', '.join(skipped_tags)} skipped"
                    social_label = (
                        f"+{len(result.extra_outputs)} Social ({skipped_note})"
                        if result.extra_outputs
                        else skipped_note
                    )
                else:
                    social_label = (
                        f"+{len(result.extra_outputs)} Social (!)"
                        if result.extra_outputs
                        else "Warning"
                    )
                finish_msg = (
                    f"Saved to {result.output_path.name} · {'; '.join(result.warnings)}"
                )
            else:
                social_label = (
                    f"+{len(result.extra_outputs)} Social" if result.extra_outputs else ""
                )
                extra_note = (
                    f" + {len(result.extra_outputs)} social files"
                    if result.extra_outputs
                    else ""
                )
                finish_msg = (
                    f"Saved to {result.output_path.name}{extra_note} · Peak {result.peak_nits} nits"
                )
            self.jobFinished.emit(
                entry,
                True,
                has_warning,
                str(result.output_path),
                dims,
                peak_label,
                social_label,
                finish_msg,
            )
        except ConversionError as exc:
            self.jobFinished.emit(entry, False, False, "", "", "", "", str(exc))
        except Exception as exc:  # pragma: no cover - safety net for unexpected OS errors
            self.jobFinished.emit(
                entry, False, False, "", "", "", "", f"Unexpected error: {exc}"
            )


class AppController(QObject):
    """QML-facing controller managing settings, file drops, and job queue."""

    outputDirChanged = Signal()
    baseQualityChanged = Signal()
    gainMapQualityChanged = Signal()
    autoPeakChanged = Signal()
    targetPeakNitsChanged = Signal()
    socialMediaExportChanged = Signal()
    facebookVideoExportChanged = Signal()
    facebookVideoDurationChanged = Signal()
    isBusyChanged = Signal()
    queueCountChanged = Signal()
    statusTextChanged = Signal()
    statusErrorChanged = Signal()
    statusWarningChanged = Signal()

    _dispatchJob = Signal(object, str, str, int, int, int, bool, bool, int)

    def __init__(
        self,
        parent: QObject | None = None,
        config_path: Path = CONFIG_PATH,
    ) -> None:
        super().__init__(parent)
        self._config_path = Path(config_path)
        self._output_dir = str(load_configured_output_dir(self._config_path))
        self._base_quality = 92
        self._gainmap_quality = 90
        self._auto_peak = True
        self._target_peak_nits = 600
        self._social_media_export = True
        self._facebook_video_export = True
        self._facebook_video_duration = FB_VIDEO_DEFAULT_DURATION
        self._is_busy = False
        self._status_text = "Drop one or more PNG files to convert to Ultra HDR JPEG."
        self._status_error = False
        self._status_warning = False

        self._history_model = HistoryModel(self)
        self._queue: deque[tuple[JobEntry, Path, Path, int, int, int, bool, bool, int]] = deque()

        self._worker_thread = QThread(self)
        self._worker = ConversionWorker()
        self._worker.moveToThread(self._worker_thread)

        self._dispatchJob.connect(self._worker.processJob, Qt.QueuedConnection)
        self._worker.stepProgress.connect(self._on_step_progress, Qt.QueuedConnection)
        self._worker.jobFinished.connect(self._on_job_finished, Qt.QueuedConnection)
        self._worker_thread.start()

    @Property(QObject, constant=True)
    def historyModel(self) -> HistoryModel:  # noqa: N802
        return self._history_model

    @Property(str, notify=outputDirChanged)
    def outputDir(self) -> str:  # noqa: N802
        return self._output_dir

    @Property(QUrl, notify=outputDirChanged)
    def outputDirUrl(self) -> QUrl:  # noqa: N802
        return QUrl.fromLocalFile(self._output_dir)

    @outputDir.setter
    def outputDir(self, value: str) -> None:
        cleaned = str(Path(value)) if value.strip() else str(DEFAULT_OUTPUT_DIR)
        if cleaned != self._output_dir:
            self._output_dir = cleaned
            self.outputDirChanged.emit()
            try:
                save_configured_output_dir(Path(cleaned), self._config_path)
            except OSError:
                pass

    @Property(int, notify=baseQualityChanged)
    def baseQuality(self) -> int:  # noqa: N802
        return self._base_quality

    @baseQuality.setter
    def baseQuality(self, value: int) -> None:
        clamped = max(1, min(100, int(value)))
        if clamped != self._base_quality:
            self._base_quality = clamped
            self.baseQualityChanged.emit()

    @Property(int, notify=gainMapQualityChanged)
    def gainMapQuality(self) -> int:  # noqa: N802
        return self._gainmap_quality

    @gainMapQuality.setter
    def gainMapQuality(self, value: int) -> None:
        clamped = max(1, min(100, int(value)))
        if clamped != self._gainmap_quality:
            self._gainmap_quality = clamped
            self.gainMapQualityChanged.emit()

    @Property(bool, notify=autoPeakChanged)
    def autoPeak(self) -> bool:  # noqa: N802
        return self._auto_peak

    @autoPeak.setter
    def autoPeak(self, value: bool) -> None:
        flag = bool(value)
        if flag != self._auto_peak:
            self._auto_peak = flag
            self.autoPeakChanged.emit()

    @Property(int, notify=targetPeakNitsChanged)
    def targetPeakNits(self) -> int:  # noqa: N802
        return self._target_peak_nits

    @targetPeakNits.setter
    def targetPeakNits(self, value: int) -> None:
        clamped = max(203, min(10000, int(value)))
        if clamped != self._target_peak_nits:
            self._target_peak_nits = clamped
            self.targetPeakNitsChanged.emit()

    @Property(bool, notify=socialMediaExportChanged)
    def socialMediaExport(self) -> bool:  # noqa: N802
        return self._social_media_export

    @socialMediaExport.setter
    def socialMediaExport(self, value: bool) -> None:
        flag = bool(value)
        if flag != self._social_media_export:
            self._social_media_export = flag
            self.socialMediaExportChanged.emit()

    @Property(bool, notify=facebookVideoExportChanged)
    def facebookVideoExport(self) -> bool:  # noqa: N802
        return self._facebook_video_export

    @facebookVideoExport.setter
    def facebookVideoExport(self, value: bool) -> None:
        flag = bool(value)
        if flag != self._facebook_video_export:
            self._facebook_video_export = flag
            self.facebookVideoExportChanged.emit()

    @Property(int, notify=facebookVideoDurationChanged)
    def facebookVideoDuration(self) -> int:  # noqa: N802
        return self._facebook_video_duration

    @facebookVideoDuration.setter
    def facebookVideoDuration(self, value: int) -> None:
        clamped = max(FB_VIDEO_MIN_DURATION, min(FB_VIDEO_MAX_DURATION, int(value)))
        if clamped != self._facebook_video_duration:
            self._facebook_video_duration = clamped
            self.facebookVideoDurationChanged.emit()

    @Property(bool, notify=isBusyChanged)
    def isBusy(self) -> bool:  # noqa: N802
        return self._is_busy

    @Property(int, notify=queueCountChanged)
    def queueCount(self) -> int:  # noqa: N802
        return len(self._queue)

    @Property(str, notify=statusTextChanged)
    def statusText(self) -> str:  # noqa: N802
        return self._status_text

    @Property(bool, notify=statusErrorChanged)
    def statusError(self) -> bool:  # noqa: N802
        return self._status_error

    @Property(bool, notify=statusWarningChanged)
    def statusWarning(self) -> bool:  # noqa: N802
        return self._status_warning

    def _set_status(
        self, text: str, is_error: bool = False, is_warning: bool = False
    ) -> None:
        if text != self._status_text:
            self._status_text = text
            self.statusTextChanged.emit()
        if is_error != self._status_error:
            self._status_error = is_error
            self.statusErrorChanged.emit()
        if is_warning != self._status_warning:
            self._status_warning = is_warning
            self.statusWarningChanged.emit()

    @Slot("QVariantList")
    def enqueueUrls(self, urls: list) -> None:  # noqa: N802
        """Accept dropped or picked file URLs/paths and queue valid PNG files."""
        accepted = 0
        skipped: list[str] = []

        for raw in urls:
            local_path = self._to_local_path(raw)
            if local_path is None:
                continue
            if local_path.is_dir():
                skipped.append(f"{local_path.name} (folder)")
                continue
            if local_path.suffix.lower() != ".png":
                skipped.append(local_path.name)
                continue

            entry = JobEntry(
                source_name=local_path.name,
                source_path=str(local_path),
                status="queued",
                message="Queued...",
            )
            self._history_model.prepend_entry(entry)
            self._queue.append(
                (
                    entry,
                    local_path,
                    Path(self._output_dir),
                    self._base_quality,
                    self._gainmap_quality,
                    0 if self._auto_peak else self._target_peak_nits,
                    self._social_media_export,
                    self._facebook_video_export,
                    self._facebook_video_duration,
                )
            )
            accepted += 1

        self.queueCountChanged.emit()

        if skipped and accepted == 0:
            self._set_status(
                f"Skipped non-PNG item(s): {', '.join(skipped)}",
                is_error=True,
            )
            return
        if skipped:
            self._set_status(
                f"Queued {accepted} PNG file(s). Skipped: {', '.join(skipped)}",
                is_error=False,
            )

        self._pump_queue()

    @Slot(str)
    def setOutputDirFromUrl(self, folder_url: str) -> None:  # noqa: N802
        local = self._to_local_path(folder_url)
        if local is not None:
            self.outputDir = str(local)

    @Slot()
    def openOutputDir(self) -> None:  # noqa: N802
        target = Path(self._output_dir)
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    @Slot(str)
    def revealFile(self, file_path: str) -> None:  # noqa: N802
        target = Path(file_path)
        if not target.exists():
            self.openOutputDir()
            return
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent)))

    @Slot()
    def clearHistory(self) -> None:  # noqa: N802
        self._history_model.clear_completed()

    def _to_local_path(self, value: object) -> Path | None:
        if isinstance(value, QUrl):
            local = value.toLocalFile()
            return Path(local) if local else None
        text = str(value).strip()
        if not text:
            return None
        if text.startswith("file:"):
            local = QUrl(text).toLocalFile()
            return Path(local) if local else None
        return Path(text)

    def _pump_queue(self) -> None:
        if self._is_busy or not self._queue:
            return

        (
            entry,
            input_path,
            output_dir,
            base_q,
            gain_q,
            peak_nits,
            social_export,
            fb_video_export,
            fb_video_duration,
        ) = self._queue.popleft()
        self.queueCountChanged.emit()

        self._is_busy = True
        self.isBusyChanged.emit()

        self._history_model.update_entry(
            entry,
            status="converting",
            message="Starting conversion...",
        )
        self._set_status(f"Converting {entry.source_name}...", is_error=False)
        self._dispatchJob.emit(
            entry,
            str(input_path),
            str(output_dir),
            base_q,
            gain_q,
            peak_nits,
            social_export,
            fb_video_export,
            fb_video_duration,
        )

    @Slot(object, str)
    def _on_step_progress(self, entry: JobEntry, message: str) -> None:
        self._history_model.update_entry(entry, message=message)
        self._set_status(f"{entry.source_name}: {message}", is_error=False)

    @Slot(object, bool, bool, str, str, str, str, str)
    def _on_job_finished(
        self,
        entry: JobEntry,
        success: bool,
        has_warning: bool,
        output_path: str,
        dimensions: str,
        peak_label: str,
        social_label: str,
        message: str,
    ) -> None:
        if success:
            out_name = Path(output_path).name
            self._history_model.update_entry(
                entry,
                status="done",
                has_warning=has_warning,
                output_name=out_name,
                output_path=output_path,
                dimensions=dimensions,
                peak_label=peak_label,
                social_label=social_label,
                message=message,
            )
            if has_warning:
                self._set_status(message, is_error=False, is_warning=True)
            else:
                self._set_status(f"Created {out_name} ({dimensions})", is_error=False)
        else:
            self._history_model.update_entry(
                entry,
                status="error",
                has_warning=False,
                message=message,
            )
            self._set_status(f"Failed ({entry.source_name}): {message}", is_error=True)

        self._is_busy = False
        self.isBusyChanged.emit()
        self._pump_queue()

    @Slot()
    def shutdown(self) -> None:
        self._worker_thread.quit()
        self._worker_thread.wait(3000)


def create_app_icon() -> QIcon:
    """Load the studio crest .ico or fall back to drawing a Capture One prism icon."""
    ico_file = Path(__file__).resolve().parent.parent / "assets" / "UltraHDRConverter.ico"
    if ico_file.is_file():
        loaded = QIcon(str(ico_file))
        if not loaded.isNull():
            return loaded

    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing, True)

        margin = max(1.0, size * 0.06)
        rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
        radius = size * 0.22

        bg_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg_grad.setColorAt(0.0, QColor("#2c2c2c"))
        bg_grad.setColorAt(1.0, QColor("#181818"))
        painter.setBrush(bg_grad)
        painter.setPen(QPen(QColor("#484848"), max(1.0, size * 0.04)))
        painter.drawRoundedRect(rect, radius, radius)

        cx = size * 0.5
        cy = size * 0.5
        r = size * 0.27
        diamond = QPolygonF([
            QPointF(cx, cy - r),
            QPointF(cx + r, cy),
            QPointF(cx, cy + r),
            QPointF(cx - r, cy),
        ])
        prism_grad = QLinearGradient(QPointF(cx - r, cy - r), QPointF(cx + r, cy + r))
        prism_grad.setColorAt(0.0, QColor("#f6b93b"))
        prism_grad.setColorAt(0.55, QColor("#e87d24"))
        prism_grad.setColorAt(1.0, QColor("#c95a12"))
        painter.setBrush(prism_grad)
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(diamond)

        inner_r = r * 0.38
        inner = QPolygonF([
            QPointF(cx, cy - inner_r),
            QPointF(cx + inner_r, cy),
            QPointF(cx, cy + inner_r),
            QPointF(cx - inner_r, cy),
        ])
        painter.setBrush(QColor("#fff3d6"))
        painter.drawPolygon(inner)

        painter.end()
        icon.addPixmap(pix)
    return icon


def apply_windows_dark_titlebar(window: QQuickWindow) -> None:
    """Color-match the native Windows 11 title bar to the Capture One studio chrome."""
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return
    try:
        from ctypes import wintypes

        hwnd = wintypes.HWND(int(window.winId()))
        dwmapi = ctypes.windll.dwmapi
        dark_mode = ctypes.c_int(1)
        caption_bgr = ctypes.c_uint32(0x001D1D1D)  # #1d1d1d
        text_bgr = ctypes.c_uint32(0x00EAEAEA)     # #eaeaea
        border_bgr = ctypes.c_uint32(0x00363636)   # #363636

        # DWMWA_USE_IMMERSIVE_DARK_MODE (20), DWMWA_BORDER_COLOR (34),
        # DWMWA_CAPTION_COLOR (35), DWMWA_TEXT_COLOR (36)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, 34, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, 36, ctypes.byref(text_bgr), ctypes.sizeof(text_bgr)
        )
    except Exception:
        pass


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "UltraHDR_Toolchain.UltraHDRConverter"
            )
        except Exception:
            pass

    QQuickStyle.setStyle("Fusion")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Ultra HDR PNG Converter")
    app.setOrganizationName("UltraHDR_Toolchain")
    app.setWindowIcon(create_app_icon())

    controller = AppController()
    app.aboutToQuit.connect(controller.shutdown)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", controller)

    qml_path = Path(__file__).resolve().parent / "ui" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))

    if not engine.rootObjects():
        return 1

    root_obj = engine.rootObjects()[0]
    if isinstance(root_obj, QQuickWindow):
        apply_windows_dark_titlebar(root_obj)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
