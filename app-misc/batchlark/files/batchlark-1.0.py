#!/usr/bin/env python3
"""Batchlark: batch document, media and image converter."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QSettings, QThread, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDropEvent, QIcon, QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSpinBox, QStackedWidget,
    QStyle, QVBoxLayout, QWidget,
)
from batchlark_frameless import install_frameless_titlebar

try:
    from batchlark_frost_activation import (
        finish_process_local_frost,
        prepare_process_local_frost,
        process_local_kvantum_theme,
    )
except ModuleNotFoundError:
    def prepare_process_local_frost():
        return None

    def finish_process_local_frost(_state):
        return None

    def process_local_kvantum_theme():
        return None

APP_NAME = "Batchlark"
APP_DESCRIPTION = "Batch document, media and image converter"
EXECUTABLE_NAME = "batchlark"
DESKTOP_FILE_NAME = "batchlark"
SETTINGS_ORGANIZATION = "SeanGriffiths"
SETTINGS_APPLICATION = "MediaTextConverter"
DOCUMENT_TYPES = {".pdf", ".odt", ".docx", ".doc", ".rtf", ".txt", ".md", ".markdown", ".html", ".htm", ".epub"}
DOCUMENT_FORMATS = {
    "Plain Text": (".txt", "plain"),
    "PDF": (".pdf", "pdf"),
    "OpenDocument Text": (".odt", "odt"),
    "Microsoft Word": (".docx", "docx"),
    "Rich Text Format": (".rtf", "rtf"),
    "Markdown": (".md", "markdown"),
    "HTML": (".html", "html5"),
    "EPUB e-book": (".epub", "epub3"),
}
VIDEO_TYPES = {
    ".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".mpeg", ".mpg",
    ".wmv", ".flv", ".ts", ".mts", ".m2ts", ".3gp", ".ogv",
}
AUDIO_TYPES = {
    ".wma", ".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus",
    ".oga", ".aif", ".aiff", ".ac3",
}
MEDIA_INPUT_TYPES = VIDEO_TYPES | AUDIO_TYPES
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".tif", ".tiff", ".bmp", ".gif"}
IMAGE_FORMATS = {
    "PNG": ".png", "JPEG": ".jpg", "WebP": ".webp", "AVIF": ".avif",
    "TIFF": ".tiff", "BMP": ".bmp",
}
AUDIO_FORMATS = {
    "MP3": (".mp3", ["-c:a", "libmp3lame"]),
    "M4A (AAC)": (".m4a", ["-c:a", "aac"]),
    "Opus": (".opus", ["-c:a", "libopus"]),
    "FLAC (lossless)": (".flac", ["-c:a", "flac"]),
    "WAV (uncompressed)": (".wav", ["-c:a", "pcm_s16le"]),
}
BITRATES = {"High — 320 kbps": "320k", "Balanced — 192 kbps": "192k", "Compact — 128 kbps": "128k"}


def audio_conversion_command(source: Path, output: Path, format_name: str,
                             quality_name: str, ffmpeg: str = "ffmpeg") -> list[str]:
    """Build a metadata-preserving audio extraction/transcode command."""
    extension, codec_args = AUDIO_FORMATS[format_name]
    quality_args = [] if format_name in {"FLAC (lossless)", "WAV (uncompressed)"} else [
        "-b:a", BITRATES[quality_name]
    ]
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-progress", "pipe:1",
            "-nostats", "-y", "-i", str(source), "-map", "0:a:0", "-vn",
            "-map_metadata", "0", "-map_metadata:s:a:0", "0:s:a:0",
            "-map_chapters", "0"] + codec_args + quality_args + [str(output)]


def output_overwrites_input(sources: list[Path], outputs: list[Path]) -> bool:
    """Guard against any queued source resolving to an output path."""
    source_paths = {source.resolve() for source in sources}
    return any(output.resolve() in source_paths for output in outputs)


def imagemagick_command() -> str | None:
    """Return the available ImageMagick front end (v7 or legacy v6)."""
    return shutil.which("magick") or shutil.which("convert")


def libreoffice_command() -> str | None:
    """Find conventional, versioned, or Gentoo-style LibreOffice launchers."""
    for name in ("libreoffice", "soffice"):
        command = shutil.which(name)
        if command:
            return command

    versioned: list[Path] = []
    seen: set[Path] = set()
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        folder = Path(directory)
        if folder in seen or not folder.is_dir():
            continue
        seen.add(folder)
        try:
            candidates = folder.glob("libreoffice[0-9]*")
            versioned.extend(
                candidate for candidate in candidates
                if re.fullmatch(r"libreoffice\d+(?:\.\d+)*", candidate.name)
                and candidate.is_file() and os.access(candidate, os.X_OK)
            )
        except OSError:
            continue
    if versioned:
        return str(max(versioned, key=lambda path: tuple(int(part) for part in re.findall(r"\d+", path.name))))

    return shutil.which("libreoffice-bin")


def dependency_state() -> dict[str, str | None]:
    return {
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "pandoc": shutil.which("pandoc"),
        "pdftotext": shutil.which("pdftotext"),
        "libreoffice": libreoffice_command(),
        "imagemagick": imagemagick_command(),
        "ocrmypdf": shutil.which("ocrmypdf"),
        "tesseract": shutil.which("tesseract"),
        "ghostscript": shutil.which("gs"),
    }


@dataclass
class Job:
    source: Path
    output: Path
    command: list[str]
    duration: float = 0.0


class BatchWorker(QThread):
    job_started = pyqtSignal(int)
    job_progress = pyqtSignal(int, int)
    job_succeeded = pyqtSignal(int, str)
    job_failed = pyqtSignal(int, str)
    batch_finished = pyqtSignal(bool)

    def __init__(self, jobs: list[Job]):
        super().__init__()
        self.jobs = jobs
        self.cancelled = False
        self.process: subprocess.Popen[str] | None = None

    def cancel(self) -> None:
        self.cancelled = True
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def run(self) -> None:
        for index, job in enumerate(self.jobs):
            if self.cancelled:
                break
            self.job_started.emit(index)
            try:
                self.process = subprocess.Popen(
                    job.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1,
                )
                messages: list[str] = []
                assert self.process.stdout is not None
                for raw_line in self.process.stdout:
                    line = raw_line.strip()
                    if job.duration and (line.startswith("out_time_us=") or line.startswith("out_time_ms=")):
                        try:
                            elapsed_us = int(line.split("=", 1)[1])
                            percent = min(99, int(elapsed_us / (job.duration * 1_000_000) * 100))
                            self.job_progress.emit(index, percent)
                        except ValueError:
                            pass
                    elif line:
                        messages.append(line)
                return_code = self.process.wait()
                if self.cancelled:
                    break
                if return_code:
                    raise RuntimeError("\n".join(messages[-8:]) or "The converter returned an error.")
                self.job_progress.emit(index, 100)
                self.job_succeeded.emit(index, str(job.output))
            except Exception as error:
                if not self.cancelled:
                    self.job_failed.emit(index, str(error))
            finally:
                if self.process and self.process.stdout:
                    self.process.stdout.close()
                self.process = None
        self.batch_finished.emit(self.cancelled)


class DropPanel(QFrame):
    files_dropped = pyqtSignal(list)

    def __init__(self, title: str, extensions: set[str]):
        super().__init__()
        self.extensions = extensions
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        icon = QLabel()
        icon.setPixmap(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton).pixmap(28, 28))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading = QLabel(title)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-weight: 600;")
        subtitle = QLabel("Drop one or several files")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setEnabled(False)
        layout.addWidget(icon)
        layout.addWidget(heading)
        layout.addWidget(subtitle)

    def paths(self, event: QDragEnterEvent | QDropEvent) -> list[str]:
        return [url.toLocalFile() for url in event.mimeData().urls()
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in self.extensions]

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        event.acceptProposedAction() if self.paths(event) else event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = self.paths(event)
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()


class HomePage(QWidget):
    document_requested = pyqtSignal()
    media_requested = pyqtSignal()
    image_requested = pyqtSignal()
    ocr_requested = pyqtSignal()
    requirements_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(38, 34, 38, 38)
        layout.setSpacing(12)
        title = QLabel("What would you like to convert?")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20pt; font-weight: 600;")
        subtitle = QLabel(APP_DESCRIPTION)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setEnabled(False)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)
        cards = QGridLayout()
        cards.setSpacing(16)
        self.document_card = self.card("Document Converter", "Convert between document formats", "x-office-document")
        self.media_card = self.card("Audio Converter", "Convert audio files and extract audio from videos.", "audio-x-generic")
        self.image_card = self.card("Image Converter", "Batch-convert and resize images", "image-x-generic")
        self.ocr_card = self.card("Searchable PDF (OCR)", "Recognise text in scanned PDFs", "application-pdf")
        self.document_card.clicked.connect(self.document_requested)
        self.media_card.clicked.connect(self.media_requested)
        self.image_card.clicked.connect(self.image_requested)
        self.ocr_card.clicked.connect(self.ocr_requested)
        cards.addWidget(self.document_card, 0, 0)
        cards.addWidget(self.media_card, 0, 1)
        cards.addWidget(self.image_card, 1, 0)
        cards.addWidget(self.ocr_card, 1, 1)
        cards.setColumnStretch(0, 1)
        cards.setColumnStretch(1, 1)
        requirements = QPushButton("Requirements")
        requirements.setIcon(QIcon.fromTheme("preferences-system"))
        requirements.setMinimumSize(270, 125)
        requirements.clicked.connect(self.requirements_requested)
        cards.addWidget(requirements, 2, 0, 1, 2)
        layout.addLayout(cards)
        actions = QHBoxLayout()
        actions.addStretch()
        self.quit_button = QPushButton("Quit")
        self.quit_button.setObjectName("homeQuitButton")
        self.quit_button.setIcon(QIcon.fromTheme("application-exit"))
        self.quit_button.clicked.connect(self.quit_requested)
        actions.addWidget(self.quit_button)
        layout.addLayout(actions)
        layout.addStretch()
        self.update_status()

    @staticmethod
    def card(title: str, description: str, icon_name: str) -> QPushButton:
        button = QPushButton(f"{title}\n{description}")
        button.setIcon(QIcon.fromTheme(icon_name))
        button.setIconSize(button.iconSize() * 2)
        button.setMinimumSize(270, 125)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setStyleSheet("QPushButton { text-align: left; padding: 22px; font-size: 11pt; }")
        button.setProperty("baseText", f"{title}\n{description}")
        return button

    def update_status(self) -> None:
        state = dependency_state()
        groups = (
            (self.document_card, ("pandoc", "pdftotext", "libreoffice")),
            (self.media_card, ("ffmpeg", "ffprobe")),
            (self.image_card, ("imagemagick",)),
            (self.ocr_card, ("ocrmypdf", "tesseract", "ghostscript")),
        )
        for card, requirements in groups:
            missing = [name for name in requirements if not state[name]]
            status = "✓ Ready" if not missing else "✗ Missing: " + ", ".join(missing)
            card.setText(f"{card.property('baseText')}\n{status}")


class RequirementsPage(QWidget):
    finished = pyqtSignal()

    REQUIREMENTS = (
        ("FFmpeg", "ffmpeg", "media-video/ffmpeg", "Audio conversion and video audio extraction"),
        ("FFprobe", "ffprobe", "media-video/ffmpeg", "Optional media duration and progress estimates"),
        ("Pandoc", "pandoc", "app-text/pandoc", "ODT text extraction"),
        ("pdftotext", "pdftotext", "app-text/poppler", "PDF text extraction"),
        ("LibreOffice", "libreoffice", "app-office/libreoffice", "Document-to-PDF conversion"),
        ("ImageMagick", "imagemagick", "media-gfx/imagemagick", "Image conversion and resizing"),
        ("OCRmyPDF", "ocrmypdf", "app-text/OCRmyPDF", "Searchable PDFs (GURU overlay)"),
        ("Tesseract", "tesseract", "app-text/tesseract", "OCR engine; language data also needed"),
        ("Ghostscript", "ghostscript", "app-text/ghostscript-gpl", "PDF processing for OCR"),
    )

    def __init__(self, settings: QSettings):
        super().__init__()
        self.settings = settings
        self.rows: dict[str, tuple[QLabel, QLabel]] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 30)
        layout.setSpacing(12)
        title = QLabel("Application Requirements")
        title.setStyleSheet("font-size: 20pt; font-weight: 600;")
        description = QLabel("Each converter remains available independently when its required tools are installed.")
        description.setWordWrap(True)
        description.setEnabled(False)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addSpacing(10)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(14)
        for column, heading in enumerate(("Status", "Component", "Purpose", "Gentoo package", "Detected location")):
            label = QLabel(heading)
            label.setStyleSheet("font-weight: 600;")
            grid.addWidget(label, 0, column)
        for row, (name, key, package, purpose) in enumerate(self.REQUIREMENTS, 1):
            icon = QLabel()
            component = QLabel(name)
            location = QLabel()
            location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(icon, row, 0)
            grid.addWidget(component, row, 1)
            grid.addWidget(QLabel(purpose), row, 2)
            package_label = QLabel(package)
            package_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(package_label, row, 3)
            grid.addWidget(location, row, 4)
            self.rows[key] = (icon, location)
        layout.addLayout(grid)
        layout.addStretch()
        self.summary = QLabel()
        self.summary.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.summary)
        buttons = QHBoxLayout()
        copy_button = QPushButton("Copy Install Command")
        copy_button.setIcon(QIcon.fromTheme("edit-copy"))
        copy_button.clicked.connect(self.copy_install_command)
        check_button = QPushButton("Check Again")
        check_button.setIcon(QIcon.fromTheme("view-refresh"))
        check_button.clicked.connect(self.refresh)
        continue_button = QPushButton("Continue")
        continue_button.setIcon(QIcon.fromTheme("go-next"))
        continue_button.setDefault(True)
        continue_button.clicked.connect(self.complete)
        buttons.addWidget(copy_button)
        buttons.addStretch()
        buttons.addWidget(check_button)
        buttons.addWidget(continue_button)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self) -> None:
        state = dependency_state()
        installed = 0
        for key, (icon, location) in self.rows.items():
            path = state[key]
            dark_theme = icon.palette().color(icon.backgroundRole()).lightness() < 128
            if path:
                installed += 1
                icon.setText("✓ Installed")
                icon.setStyleSheet(
                    f"color: {'#63d17d' if dark_theme else '#16723a'}; font-weight: 600;"
                )
                icon.setToolTip("Installed")
                location.setText(path)
            else:
                icon.setText("✕ Missing")
                icon.setStyleSheet(
                    f"color: {'#ff7373' if dark_theme else '#b4232d'}; font-weight: 600;"
                )
                icon.setToolTip("Missing")
                location.setText("Not found")
        self.summary.setText(f"{installed} of {len(self.REQUIREMENTS)} requirements detected")

    def copy_install_command(self) -> None:
        state = dependency_state()
        packages = []
        for _name, key, package, _purpose in self.REQUIREMENTS:
            if not state[key] and package not in packages:
                packages.append(package)
        command = "sudo emerge --ask " + " ".join(packages) if packages else "All requirements are already installed."
        QApplication.clipboard().setText(command)
        self.summary.setText("Install command copied to the clipboard" if packages else command)

    def complete(self) -> None:
        self.settings.setValue("firstRunComplete", True)
        self.finished.emit()


class QueuePage(QWidget):
    back_requested = pyqtSignal()

    def __init__(self, settings: QSettings, title: str, description: str, extensions: set[str], drop_title: str):
        super().__init__()
        self.settings = settings
        self.extensions = extensions
        self.sources: list[Path] = []
        self.worker: BatchWorker | None = None
        self.jobs: list[Job] = []
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(28, 20, 28, 22)
        self.layout.setSpacing(10)
        back = QPushButton("Back")
        back.setIcon(QIcon.fromTheme("go-previous"))
        back.clicked.connect(self.back_requested)
        top = QHBoxLayout()
        top.addWidget(back)
        top.addStretch()
        self.layout.addLayout(top)
        heading = QLabel(title)
        heading.setStyleSheet("font-size: 18pt; font-weight: 600;")
        detail = QLabel(description)
        detail.setEnabled(False)
        self.layout.addWidget(heading)
        self.layout.addWidget(detail)
        drop = DropPanel(drop_title, extensions)
        drop.files_dropped.connect(self.add_paths)
        self.layout.addWidget(drop)

        self.queue = QListWidget()
        self.queue.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.queue.setAlternatingRowColors(True)
        self.queue.setMinimumHeight(145)
        self.queue.setFrameShape(QFrame.Shape.NoFrame)
        queue_panel = QFrame()
        queue_panel.setFrameShape(QFrame.Shape.StyledPanel)
        queue_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        queue_layout = QVBoxLayout(queue_panel)
        queue_layout.setContentsMargins(1, 1, 1, 1)
        queue_layout.addWidget(self.queue)
        self.layout.addWidget(queue_panel, 1)
        self.layout.addSpacing(6)
        queue_buttons = QHBoxLayout()
        self.add_button = QPushButton("Add Files…")
        self.add_button.setIcon(QIcon.fromTheme("list-add"))
        self.add_button.clicked.connect(self.browse_inputs)
        self.remove_button = QPushButton("Remove Selected")
        self.remove_button.setIcon(QIcon.fromTheme("list-remove"))
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear_queue)
        queue_buttons.addWidget(self.add_button)
        queue_buttons.addWidget(self.remove_button)
        queue_buttons.addWidget(self.clear_button)
        queue_buttons.addStretch()
        self.count_label = QLabel("0 files")
        queue_buttons.addWidget(self.count_label)
        self.layout.addLayout(queue_buttons)

        output_row = QHBoxLayout()
        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText("Leave blank to save beside each source file")
        output_button = QPushButton("Output Folder…")
        output_button.setIcon(QIcon.fromTheme("folder-open"))
        output_button.clicked.connect(self.choose_output_directory)
        output_row.addWidget(self.output_dir, 1)
        output_row.addWidget(output_button)
        self.layout.addWidget(QLabel("Output folder"))
        self.layout.addLayout(output_row)

    def add_footer(self, button_text: str) -> None:
        self.open_folder = QCheckBox("Open output folder when finished")
        self.open_folder.setChecked(self.settings.value("openFolder", False, bool))
        self.layout.addWidget(self.open_folder)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("Ready")
        self.layout.addWidget(self.progress)
        footer = QHBoxLayout()
        self.status = QLabel("Ready")
        self.status.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setIcon(QIcon.fromTheme("process-stop"))
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        self.convert_button = QPushButton(button_text)
        self.convert_button.setIcon(QIcon.fromTheme("document-export"))
        self.convert_button.clicked.connect(self.convert)
        footer.addWidget(self.status)
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.convert_button)
        self.layout.addLayout(footer)

    def add_paths(self, paths: list[str]) -> None:
        if self.worker:
            return
        existing = {path.resolve() for path in self.sources}
        for value in paths:
            path = Path(value).expanduser()
            if path.is_file() and path.suffix.lower() in self.extensions and path.resolve() not in existing:
                self.sources.append(path)
                existing.add(path.resolve())
        self.refresh_queue()
        if paths:
            self.settings.setValue("lastDirectory", str(Path(paths[0]).parent))

    def refresh_queue(self) -> None:
        self.queue.clear()
        for path in self.sources:
            self.queue.addItem(f"Waiting   {path.name}")
        self.count_label.setText(f"{len(self.sources)} file{'s' if len(self.sources) != 1 else ''}")

    def remove_selected(self) -> None:
        selected_rows = sorted({self.queue.row(item) for item in self.queue.selectedItems()}, reverse=True)
        for row in selected_rows:
            del self.sources[row]
        self.refresh_queue()

    def clear_queue(self) -> None:
        self.sources.clear()
        self.refresh_queue()

    def choose_output_directory(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select output folder", self.output_dir.text() or self.last_directory())
        if path:
            self.output_dir.setText(path)

    def last_directory(self) -> str:
        return self.settings.value("lastDirectory", str(Path.home()), str)

    def output_for(self, source: Path, extension: str) -> Path:
        directory = Path(self.output_dir.text()).expanduser() if self.output_dir.text().strip() else source.parent
        return directory / source.with_suffix(extension).name

    def prepare_outputs(self, extension: str) -> bool:
        if not self.sources:
            QMessageBox.information(self, "Nothing to convert", "Add at least one file to the queue.")
            return False
        output_directory = self.output_dir.text().strip()
        if output_directory:
            try:
                Path(output_directory).expanduser().mkdir(parents=True, exist_ok=True)
            except OSError as error:
                QMessageBox.critical(self, "Cannot create output folder", str(error))
                return False
        outputs = [self.output_for(source, extension) for source in self.sources]
        if output_overwrites_input(self.sources, outputs):
            QMessageBox.warning(
                self, "Output matches input",
                "An output would overwrite a queued source file. Choose another format "
                "or select a separate output folder to protect the originals.",
            )
            return False
        if len({output.resolve() for output in outputs}) != len(outputs):
            QMessageBox.warning(
                self, "Duplicate output names",
                "Two or more source files would create the same output filename. "
                "Remove one of them or save the files beside their source files.",
            )
            return False
        conflicts = [output for output in outputs if output.exists()]
        if conflicts and QMessageBox.question(
            self, "Replace existing files?", f"{len(conflicts)} output file(s) already exist. Replace them?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return False
        return True

    def start_jobs(self, jobs: list[Job]) -> None:
        self.jobs = jobs
        self.settings.setValue("openFolder", self.open_folder.isChecked())
        self.set_busy(True)
        self.worker = BatchWorker(jobs)
        self.worker.job_started.connect(self.job_started)
        self.worker.job_progress.connect(self.job_progress)
        self.worker.job_succeeded.connect(self.job_succeeded)
        self.worker.job_failed.connect(self.job_failed)
        self.worker.batch_finished.connect(self.batch_finished)
        self.worker.start()

    def set_busy(self, busy: bool) -> None:
        for widget in (self.add_button, self.remove_button, self.clear_button, self.convert_button):
            widget.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def job_started(self, index: int) -> None:
        self.queue.item(index).setText(f"Converting   {self.jobs[index].source.name}")
        self.status.setText(f"File {index + 1} of {len(self.jobs)}")
        self.progress.setValue(0)
        self.progress.setFormat(f"{self.jobs[index].source.name} — %p%")

    def job_progress(self, index: int, percent: int) -> None:
        if self.queue.item(index):
            self.progress.setValue(percent)

    def job_succeeded(self, index: int, output: str) -> None:
        self.queue.item(index).setText(f"Completed   {self.jobs[index].source.name}")
        self.queue.item(index).setIcon(QIcon.fromTheme("dialog-ok-apply"))

    def job_failed(self, index: int, detail: str) -> None:
        self.queue.item(index).setText(f"Failed   {self.jobs[index].source.name}")
        self.queue.item(index).setIcon(QIcon.fromTheme("dialog-error"))
        self.queue.item(index).setToolTip(detail)

    def cancel(self) -> None:
        if self.worker:
            self.status.setText("Cancelling…")
            self.cancel_button.setEnabled(False)
            self.worker.cancel()

    def batch_finished(self, cancelled: bool) -> None:
        completed = sum(self.queue.item(i).text().startswith("Completed") for i in range(self.queue.count()))
        failed = sum(self.queue.item(i).text().startswith("Failed") for i in range(self.queue.count()))
        if cancelled:
            for i in range(self.queue.count()):
                if self.queue.item(i).text().startswith(("Waiting", "Converting")):
                    self.queue.item(i).setText(f"Cancelled   {self.jobs[i].source.name}")
            self.status.setText("Conversion cancelled")
            self.progress.setFormat("Cancelled")
        else:
            self.status.setText(f"Finished: {completed} completed, {failed} failed")
            self.progress.setValue(100)
            self.progress.setFormat("Batch complete")
            if self.open_folder.isChecked() and self.jobs:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.jobs[-1].output.parent)))
        self.set_busy(False)
        self.worker = None


class DocumentPage(QueuePage):
    def __init__(self, settings: QSettings):
        super().__init__(settings, "Document Converter", "Convert batches between popular document formats.", DOCUMENT_TYPES, "Drop document files here")
        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Output format"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(DOCUMENT_FORMATS)
        self.format_combo.setCurrentText(settings.value("documentFormat", "Plain Text", str))
        self.format_combo.currentTextChanged.connect(self.format_changed)
        format_row.addWidget(self.format_combo, 1)
        format_row.addStretch()
        self.layout.addLayout(format_row)
        self.preserve_layout = QCheckBox("Preserve PDF layout")
        self.preserve_layout.setChecked(settings.value("preserveLayout", True, bool))
        self.layout.addWidget(self.preserve_layout)
        self.compatibility = QLabel()
        self.compatibility.setWordWrap(True)
        self.compatibility.setEnabled(False)
        self.layout.addWidget(self.compatibility)
        self.add_footer("Convert Queue")
        self.format_changed(self.format_combo.currentText())
        missing = [tool for tool in ("pandoc", "pdftotext") if not shutil.which(tool)]
        if missing:
            self.status.setText("Missing: " + ", ".join(missing))

    def browse_inputs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select documents", self.last_directory(),
            "Supported documents (*.pdf *.odt *.docx *.doc *.rtf *.txt *.md *.markdown *.html *.htm *.epub);;All files (*)",
        )
        self.add_paths(paths)

    def format_changed(self, name: str) -> None:
        self.preserve_layout.setVisible(name == "Plain Text")
        if name == "PDF":
            self.compatibility.setText("PDF creation uses LibreOffice and preserves office-document layout. Markdown and EPUB are not offered as PDF sources.")
        elif name == "Plain Text":
            self.compatibility.setText("PDF extraction uses Poppler; other supported documents use Pandoc.")
        else:
            self.compatibility.setText("Conversion uses Pandoc. PDF input can only be converted to plain text.")

    def convert(self) -> None:
        format_name = self.format_combo.currentText()
        extension, writer = DOCUMENT_FORMATS[format_name]
        pdf_sources = [source for source in self.sources if source.suffix.lower() == ".pdf"]
        if pdf_sources and format_name != "Plain Text":
            QMessageBox.warning(self, "Unsupported conversion", "PDF input can currently be converted only to plain text. PDF-to-Word style conversion would require OCR and layout reconstruction.")
            return
        legacy_word_to_markdown = [source.name for source in self.sources if source.suffix.lower() == ".doc" and format_name == "Markdown"]
        if legacy_word_to_markdown:
            QMessageBox.warning(self, "Unsupported conversion", "Legacy .doc files cannot be converted directly to Markdown. Convert them to DOCX or ODT first.")
            return
        if format_name == "PDF":
            unsupported = [source.name for source in self.sources if source.suffix.lower() not in {".odt", ".docx", ".doc", ".rtf", ".txt", ".html", ".htm"}]
            if unsupported:
                QMessageBox.warning(self, "Unsupported PDF source", "LibreOffice PDF conversion does not reliably support these queued files:\n\n" + "\n".join(unsupported))
                return
        if not self.prepare_outputs(extension):
            return
        required = set()
        for source in self.sources:
            if source.suffix.lower() == ".pdf":
                required.add("pdftotext")
            elif format_name == "PDF" or source.suffix.lower() == ".doc":
                required.add("libreoffice")
            else:
                required.add("pandoc")
        commands = {"pandoc": shutil.which("pandoc"), "pdftotext": shutil.which("pdftotext"), "libreoffice": libreoffice_command()}
        missing = [tool for tool in sorted(required) if not commands[tool]]
        if missing:
            QMessageBox.critical(self, "Converter unavailable", "Missing required tool(s): " + ", ".join(missing))
            return
        jobs = []
        for source in self.sources:
            output = self.output_for(source, extension)
            source_ext = source.suffix.lower()
            if source_ext == ".pdf":
                command = [commands["pdftotext"]] + (["-layout"] if self.preserve_layout.isChecked() else []) + [str(source), str(output)]
            elif format_name == "PDF":
                command = [commands["libreoffice"], "--headless", "--convert-to", "pdf", "--outdir", str(output.parent), str(source)]
            elif source_ext == ".doc":
                libreoffice_filter = {"plain": "txt", "html5": "html", "markdown": "txt", "epub3": "epub"}.get(writer, writer)
                command = [commands["libreoffice"], "--headless", "--convert-to", libreoffice_filter, "--outdir", str(output.parent), str(source)]
            else:
                command = [commands["pandoc"], str(source), "-t", writer, "-o", str(output)]
            jobs.append(Job(source, output, command))
        self.settings.setValue("preserveLayout", self.preserve_layout.isChecked())
        self.settings.setValue("documentFormat", format_name)
        self.start_jobs(jobs)


class OCRPage(QueuePage):
    def __init__(self, settings: QSettings):
        super().__init__(settings, "Searchable PDF (OCR)",
                         "Add searchable text to scanned PDFs. Originals are kept; output names end in -ocr.pdf.",
                         {".pdf"}, "Drop scanned PDFs here")
        row = QHBoxLayout()
        row.addWidget(QLabel("Language codes"))
        self.languages = QLineEdit(settings.value("ocrLanguages", "eng", str))
        self.languages.setPlaceholderText("eng or eng+deu")
        self.languages.setToolTip("Tesseract language codes, separated by +. The matching language data must be installed.")
        row.addWidget(self.languages, 1)
        row.addWidget(QLabel("Existing text"))
        self.mode = QComboBox()
        self.mode.addItem("Keep pages that already have text", "--skip-text")
        self.mode.addItem("Replace old OCR; keep visible text", "--redo-ocr")
        self.mode.setCurrentIndex(max(0, self.mode.findData(settings.value("ocrMode", "--skip-text", str))))
        row.addWidget(self.mode, 1)
        self.layout.addLayout(row)
        options = QHBoxLayout()
        self.rotate = QCheckBox("Auto-rotate pages")
        self.rotate.setChecked(settings.value("ocrRotate", False, bool))
        self.deskew = QCheckBox("Straighten crooked scans")
        self.deskew.setChecked(settings.value("ocrDeskew", False, bool))
        self.deskew.setToolTip("Changes the page image. Unavailable when replacing old OCR.")
        options.addWidget(self.rotate)
        options.addWidget(self.deskew)
        options.addStretch()
        self.layout.addLayout(options)
        note = QLabel("Default: English, existing text kept, page rotation and straightening off. "
                      "OCR can take several minutes per book. Failed-job details are shown in the queue tooltip.")
        note.setWordWrap(True)
        note.setEnabled(False)
        self.layout.addWidget(note)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.mode_changed()
        self.add_footer("Create Searchable PDFs")

    def mode_changed(self, *_args) -> None:
        self.deskew.setEnabled(self.mode.currentData() != "--redo-ocr")

    def browse_inputs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Select scanned PDFs", self.last_directory(), "PDF files (*.pdf *.PDF)")
        self.add_paths(paths)

    def output_for(self, source: Path, extension: str) -> Path:
        directory = Path(self.output_dir.text().strip()).expanduser() if self.output_dir.text().strip() else source.parent
        return directory / (source.stem + "-ocr.pdf")

    def convert(self) -> None:
        commands = dependency_state()
        missing = [key for key in ("ocrmypdf", "tesseract", "ghostscript") if not commands[key]]
        if missing:
            QMessageBox.critical(self, "OCR tools unavailable", "Missing: " + ", ".join(missing) + ". Open Requirements for installation details.")
            return
        languages = self.languages.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", languages):
            QMessageBox.warning(self, "Invalid languages", "Enter Tesseract language codes, for example eng or eng+deu.")
            return
        try:
            result = subprocess.run([commands["tesseract"], "--list-langs"], capture_output=True, text=True, timeout=10)
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or "Tesseract could not list its languages.")
            installed = set((result.stdout + "\n" + result.stderr).splitlines())
            missing_languages = [code for code in languages.split("+") if code not in installed]
            if self.rotate.isChecked() and "osd" not in installed:
                missing_languages.append("osd (orientation detection)")
            if missing_languages:
                QMessageBox.warning(self, "Missing language data", "Install Tesseract language data for: " + ", ".join(missing_languages))
                return
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            QMessageBox.critical(self, "Cannot check OCR languages", str(error))
            return
        if not self.prepare_outputs(".pdf"):
            return
        jobs = []
        for source in self.sources:
            output = self.output_for(source, ".pdf")
            # Avoid PDF/A conversion and extra image optimisation by default.
            command = [commands["ocrmypdf"], "--output-type", "pdf", "--optimize", "0",
                       "--language", languages, self.mode.currentData()]
            if self.rotate.isChecked():
                command.append("--rotate-pages")
            if self.deskew.isEnabled() and self.deskew.isChecked():
                command.append("--deskew")
            command += [str(source.resolve()), str(output.resolve())]
            jobs.append(Job(source, output, command))
        self.settings.setValue("ocrLanguages", languages)
        self.settings.setValue("ocrMode", self.mode.currentData())
        self.settings.setValue("ocrRotate", self.rotate.isChecked())
        self.settings.setValue("ocrDeskew", self.deskew.isChecked())
        self.start_jobs(jobs)

    def job_started(self, index: int) -> None:
        super().job_started(index)
        self.progress.setRange(0, 0)
        self.progress.setFormat("Recognising text…")

    def batch_finished(self, cancelled: bool) -> None:
        self.progress.setRange(0, 100)
        super().batch_finished(cancelled)


class MediaPage(QueuePage):
    def __init__(self, settings: QSettings):
        super().__init__(settings, "Audio Converter", "Convert audio files and extract audio from videos.", MEDIA_INPUT_TYPES, "Drop audio or video files")
        options = QHBoxLayout()
        options.addWidget(QLabel("Audio format"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(AUDIO_FORMATS)
        self.format_combo.setCurrentText(settings.value("audioFormat", "MP3", str))
        self.format_combo.currentTextChanged.connect(self.format_changed)
        options.addWidget(self.format_combo, 1)
        options.addWidget(QLabel("Quality"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(BITRATES)
        self.quality_combo.setCurrentText(settings.value("audioQuality", "High — 320 kbps", str))
        options.addWidget(self.quality_combo, 1)
        self.layout.addLayout(options)
        self.add_footer("Convert Audio Queue")
        self.format_changed(self.format_combo.currentText())
        if not shutil.which("ffmpeg"):
            self.status.setText("Missing: ffmpeg")

    def browse_inputs(self) -> None:
        patterns = " ".join(f"*{extension}" for extension in sorted(MEDIA_INPUT_TYPES))
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select audio or video files", self.last_directory(),
            f"Supported media ({patterns});;All files (*)",
        )
        self.add_paths(paths)

    def format_changed(self, name: str) -> None:
        self.quality_combo.setEnabled(name not in {"FLAC (lossless)", "WAV (uncompressed)"})

    @staticmethod
    def duration(source: Path) -> float:
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(source)],
                capture_output=True, text=True, timeout=15,
            )
            return float(result.stdout.strip()) if result.returncode == 0 else 0.0
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0.0

    def convert(self) -> None:
        if not shutil.which("ffmpeg"):
            QMessageBox.critical(self, "FFmpeg unavailable", "Install media-video/ffmpeg before converting.")
            return
        format_name = self.format_combo.currentText()
        extension = AUDIO_FORMATS[format_name][0]
        if not self.prepare_outputs(extension):
            return
        jobs = []
        for source in self.sources:
            output = self.output_for(source, extension)
            command = audio_conversion_command(source, output, format_name,
                                               self.quality_combo.currentText())
            jobs.append(Job(source, output, command, self.duration(source)))
        self.settings.setValue("audioFormat", format_name)
        self.settings.setValue("audioQuality", self.quality_combo.currentText())
        self.start_jobs(jobs)


class ImagePage(QueuePage):
    def __init__(self, settings: QSettings):
        super().__init__(settings, "Image Converter", "Convert, resize and optimise one or many images with ImageMagick.", IMAGE_TYPES, "Drop image files here")
        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Output format"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(IMAGE_FORMATS)
        self.format_combo.setCurrentText(settings.value("imageFormat", "PNG", str))
        self.format_combo.currentTextChanged.connect(self.format_changed)
        format_row.addWidget(self.format_combo, 1)
        format_row.addWidget(QLabel("Quality"))
        self.quality = QSpinBox()
        self.quality.setRange(1, 100)
        self.quality.setSuffix("%")
        self.quality.setValue(settings.value("imageQuality", 90, int))
        format_row.addWidget(self.quality)
        self.layout.addLayout(format_row)

        background_row = QHBoxLayout()
        self.background_label = QLabel("Transparent areas")
        self.background_combo = QComboBox()
        self.background_combo.addItems(("White background", "Black background"))
        self.background_combo.setCurrentText(settings.value("imageBackground", "White background", str))
        background_row.addWidget(self.background_label)
        background_row.addWidget(self.background_combo)
        background_row.addStretch()
        self.layout.addLayout(background_row)

        resize_row = QHBoxLayout()
        self.resize_check = QCheckBox("Resize images")
        self.resize_check.setChecked(settings.value("resizeImages", False, bool))
        self.resize_mode = QComboBox()
        self.resize_mode.addItems(("Percentage", "Maximum dimensions"))
        self.resize_mode.setCurrentText(settings.value("resizeMode", "Percentage", str))
        self.resize_value = QSpinBox()
        self.resize_value.setRange(1, 500)
        self.resize_value.setValue(settings.value("resizePercent", 100, int))
        self.resize_value.setSuffix("%")
        self.width_value = QSpinBox()
        self.width_value.setRange(1, 32768)
        self.width_value.setValue(settings.value("resizeWidth", 1920, int))
        self.width_value.setSuffix(" px wide")
        self.height_value = QSpinBox()
        self.height_value.setRange(1, 32768)
        self.height_value.setValue(settings.value("resizeHeight", 1080, int))
        self.height_value.setSuffix(" px high")
        self.resize_check.toggled.connect(self.update_resize_controls)
        self.resize_mode.currentTextChanged.connect(self.update_resize_controls)
        resize_row.addWidget(self.resize_check)
        resize_row.addWidget(self.resize_mode)
        resize_row.addWidget(self.resize_value)
        resize_row.addWidget(self.width_value)
        resize_row.addWidget(self.height_value)
        resize_row.addStretch()
        self.layout.addLayout(resize_row)
        self.strip_metadata = QCheckBox("Remove metadata (EXIF, comments and profiles)")
        self.strip_metadata.setChecked(settings.value("stripMetadata", False, bool))
        self.layout.addWidget(self.strip_metadata)
        self.add_footer("Convert Image Queue")
        self.format_changed(self.format_combo.currentText())
        self.update_resize_controls()
        if not imagemagick_command():
            self.status.setText("Missing: ImageMagick")

    def browse_inputs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select images", self.last_directory(),
            "Image files (*.png *.jpg *.jpeg *.webp *.avif *.tif *.tiff *.bmp *.gif);;All files (*)",
        )
        self.add_paths(paths)

    def format_changed(self, name: str) -> None:
        self.quality.setEnabled(name in {"JPEG", "WebP", "AVIF"})
        opaque = name in {"JPEG", "BMP"}
        self.background_label.setVisible(opaque)
        self.background_combo.setVisible(opaque)

    def update_resize_controls(self, *_args) -> None:
        enabled = self.resize_check.isChecked()
        percentage = self.resize_mode.currentText() == "Percentage"
        self.resize_mode.setEnabled(enabled)
        self.resize_value.setVisible(percentage)
        self.resize_value.setEnabled(enabled and percentage)
        self.width_value.setVisible(not percentage)
        self.height_value.setVisible(not percentage)
        self.width_value.setEnabled(enabled and not percentage)
        self.height_value.setEnabled(enabled and not percentage)

    def convert(self) -> None:
        executable = imagemagick_command()
        if not executable:
            QMessageBox.critical(self, "ImageMagick unavailable", "Install media-gfx/imagemagick before converting.")
            return
        format_name = self.format_combo.currentText()
        extension = IMAGE_FORMATS[format_name]
        if not self.prepare_outputs(extension):
            return
        jobs = []
        for source in self.sources:
            output = self.output_for(source, extension)
            command = [executable, str(source), "-auto-orient"]
            if self.resize_check.isChecked():
                if self.resize_mode.currentText() == "Percentage":
                    command += ["-resize", f"{self.resize_value.value()}%"]
                else:
                    command += ["-resize", f"{self.width_value.value()}x{self.height_value.value()}>"]
            if self.strip_metadata.isChecked():
                command.append("-strip")
            if format_name in {"JPEG", "BMP"}:
                background = "white" if self.background_combo.currentText().startswith("White") else "black"
                command += ["-background", background, "-alpha", "remove", "-alpha", "off"]
            if format_name in {"JPEG", "WebP", "AVIF"}:
                command += ["-quality", str(self.quality.value())]
            command.append(str(output))
            jobs.append(Job(source, output, command))
        self.settings.setValue("imageFormat", format_name)
        self.settings.setValue("imageQuality", self.quality.value())
        self.settings.setValue("imageBackground", self.background_combo.currentText())
        self.settings.setValue("resizeImages", self.resize_check.isChecked())
        self.settings.setValue("resizeMode", self.resize_mode.currentText())
        self.settings.setValue("resizePercent", self.resize_value.value())
        self.settings.setValue("resizeWidth", self.width_value.value())
        self.settings.setValue("resizeHeight", self.height_value.value())
        self.settings.setValue("stripMetadata", self.strip_metadata.isChecked())
        self.start_jobs(jobs)


class MainWindow(QMainWindow):
    def __init__(self, settings_file: str | None = None) -> None:
        super().__init__()
        # Keep the original namespace so upgrades retain preferences and first-run state.
        self.settings = (QSettings(settings_file, QSettings.Format.IniFormat) if settings_file
                         else QSettings(SETTINGS_ORGANIZATION, SETTINGS_APPLICATION))
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon.fromTheme("applications-multimedia"))
        self.setMinimumSize(880, 700)
        self.quit_action = QAction("Quit", self)
        self.quit_action.setObjectName("batchlarkQuitAction")
        self.quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.quit_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.quit_action.triggered.connect(self.close)
        self.addAction(self.quit_action)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        install_frameless_titlebar(self, APP_NAME)
        self.home = HomePage()
        self.document = DocumentPage(self.settings)
        self.media = MediaPage(self.settings)
        self.image = ImagePage(self.settings)
        self.ocr = OCRPage(self.settings)
        self.requirements = RequirementsPage(self.settings)
        for page in (self.home, self.document, self.media, self.image, self.ocr, self.requirements):
            self.pages.addWidget(page)
        self.home.document_requested.connect(lambda: self.pages.setCurrentWidget(self.document))
        self.home.media_requested.connect(lambda: self.pages.setCurrentWidget(self.media))
        self.home.image_requested.connect(lambda: self.pages.setCurrentWidget(self.image))
        self.home.ocr_requested.connect(lambda: self.pages.setCurrentWidget(self.ocr))
        self.home.requirements_requested.connect(self.show_requirements)
        self.home.quit_requested.connect(self.close)
        self.document.back_requested.connect(self.show_home)
        self.media.back_requested.connect(self.show_home)
        self.image.back_requested.connect(self.show_home)
        self.ocr.back_requested.connect(self.show_home)
        self.requirements.finished.connect(self.show_home)
        if not self.settings.value("firstRunComplete", False, bool):
            self.pages.setCurrentWidget(self.requirements)

    def show_home(self) -> None:
        self.home.update_status()
        self.pages.setCurrentWidget(self.home)

    def show_requirements(self) -> None:
        self.requirements.refresh()
        self.pages.setCurrentWidget(self.requirements)

    def closeEvent(self, event) -> None:
        active = next((page for page in (self.document, self.media, self.image, self.ocr) if page.worker), None)
        if active:
            answer = QMessageBox.question(self, "Conversion in progress", "Cancel the active conversion and close?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            active.worker.cancel()
            if not active.worker.wait(3000):
                event.ignore()
                return
        event.accept()


def main() -> int:
    frost_activation = prepare_process_local_frost()
    app = QApplication(sys.argv)
    process_theme = process_local_kvantum_theme()
    if process_theme:
        app.setProperty("BatchLark.ProcessLocalKvantumTheme", process_theme)
    finish_process_local_frost(frost_activation)
    app.setApplicationName(EXECUTABLE_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(SETTINGS_ORGANIZATION)
    app.setDesktopFileName(DESKTOP_FILE_NAME)
    settings_file = os.environ.pop('BATCHLARK_SETTINGS_FILE', None)
    window = MainWindow(settings_file)
    window.show()
    arguments = [Path(arg) for arg in sys.argv[1:]]
    documents = [str(path) for path in arguments if path.suffix.lower() in DOCUMENT_TYPES]
    media = [str(path) for path in arguments if path.suffix.lower() in MEDIA_INPUT_TYPES]
    images = [str(path) for path in arguments if path.suffix.lower() in IMAGE_TYPES]
    if documents:
        window.document.add_paths(documents)
        window.pages.setCurrentWidget(window.document)
    elif media:
        window.media.add_paths(media)
        window.pages.setCurrentWidget(window.media)
    elif images:
        window.image.add_paths(images)
        window.pages.setCurrentWidget(window.image)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
