"""Main WinLiveWall window and local wallpaper gallery."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QIcon,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from core.importer import (
    SUPPORTED_VIDEO_EXTENSIONS,
    VIDEO_FILE_FILTER,
    is_supported_video,
)


class MainWindow(QMainWindow):
    download_requested = Signal(str)
    import_requested = Signal(object)
    wallpaper_selected = Signal(str)
    wallpaper_stopped = Signal()
    wallpaper_pause_requested = Signal()
    wallpaper_resume_requested = Signal()
    auto_pause_changed = Signal(bool)
    wallpaper_deletion_requested = Signal(str)

    def __init__(
        self,
        wallpapers_dir: Path,
        pause_on_fullscreen: bool = True,
    ) -> None:
        super().__init__()
        self._wallpapers_dir = wallpapers_dir
        self._tray_available = True
        self._busy = False
        self._wallpaper_active = False
        self._wallpaper_paused = False

        self.setWindowTitle("WinLiveWall")
        self.setMinimumSize(760, 560)
        self.resize(920, 680)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            """
            QMainWindow, QWidget#centralWidget { background: #111318; color: #e8eaf0; }
            QLabel { color: #e8eaf0; }
            QLabel#subtitle, QLabel#statusLabel { color: #9ba3b4; }
            QCheckBox { color: #c7ccd6; spacing: 8px; }
            QLineEdit, QListWidget {
                background: #191d25; color: #e8eaf0; border: 1px solid #303644;
                border-radius: 8px; padding: 10px;
            }
            QListWidget { padding: 12px; }
            QListWidget::item {
                background: #202530; border: 1px solid #303644;
                border-radius: 8px; padding: 8px; margin: 6px;
            }
            QListWidget::item:selected { background: #263b5c; border-color: #5b9cff; }
            QPushButton {
                background: #252b37; color: #eef2f8; border: 1px solid #384151;
                border-radius: 8px; padding: 10px 16px;
            }
            QPushButton:hover { background: #303949; }
            QPushButton:disabled { color: #707887; background: #1b1f27; }
            QPushButton#primaryButton { background: #3478e5; border-color: #3478e5; }
            QPushButton#primaryButton:hover { background: #4388f3; }
            QFrame#header { background: #171a21; border-radius: 10px; }
            """
        )

        central = QWidget()
        central.setObjectName("centralWidget")
        central.setAcceptDrops(True)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(16)

        heading = QLabel("WinLiveWall")
        heading.setStyleSheet("font-size: 26px; font-weight: 700;")
        subtitle = QLabel("Videos cortos como fondo animado de Windows")
        subtitle.setObjectName("subtitle")

        header = QFrame()
        header.setObjectName("header")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(18, 16, 18, 16)
        header_layout.addWidget(heading)
        header_layout.addWidget(subtitle)

        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setAcceptDrops(False)
        self.url_input.setPlaceholderText("Pega una URL de YouTube Shorts, TikTok o Instagram Reels")
        self.url_input.returnPressed.connect(self._request_download)
        self.download_button = QPushButton("Descargar")
        self.download_button.setObjectName("primaryButton")
        self.download_button.clicked.connect(self._request_download)
        self.import_button = QPushButton("Importar video")
        self.import_button.clicked.connect(self._open_import_dialog)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.download_button)
        url_row.addWidget(self.import_button)

        self.auto_pause_checkbox = QCheckBox(
            "Pausar automáticamente en pantalla completa / maximizado"
        )
        self.auto_pause_checkbox.setChecked(pause_on_fullscreen)
        self.auto_pause_checkbox.toggled.connect(self.auto_pause_changed)

        gallery_heading = QLabel("Mi galería")
        gallery_heading.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.gallery = QListWidget()
        self.gallery.setViewMode(QListWidget.ViewMode.IconMode)
        self.gallery.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.gallery.setMovement(QListWidget.Movement.Static)
        self.gallery.setIconSize(QSize(220, 124))
        self.gallery.setGridSize(QSize(246, 174))
        self.gallery.setSpacing(8)
        self.gallery.setWordWrap(True)
        self.gallery.setUniformItemSizes(True)
        self.gallery.itemDoubleClicked.connect(self._play_selected)
        self.gallery.currentItemChanged.connect(self._selection_changed)

        controls = QHBoxLayout()
        self.status_label = QLabel("Listo")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.play_button = QPushButton("Establecer como fondo")
        self.pause_button = QPushButton("Pausar")
        self.resume_button = QPushButton("Reanudar")
        self.stop_button = QPushButton("Detener")
        self.delete_button = QPushButton("Eliminar")
        self.play_button.clicked.connect(self._play_selected)
        self.pause_button.clicked.connect(self.wallpaper_pause_requested.emit)
        self.resume_button.clicked.connect(self.wallpaper_resume_requested.emit)
        self.stop_button.clicked.connect(self.wallpaper_stopped.emit)
        self.delete_button.clicked.connect(self._delete_selected)
        controls.addWidget(self.status_label, 1)
        controls.addWidget(self.play_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.resume_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.delete_button)

        layout.addWidget(header)
        layout.addLayout(url_row)
        layout.addWidget(self.auto_pause_checkbox)
        layout.addWidget(gallery_heading)
        layout.addWidget(self.gallery, 1)
        layout.addLayout(controls)

        self.refresh_gallery()

    def refresh_gallery(self) -> None:
        self.gallery.clear()
        self._wallpapers_dir.mkdir(parents=True, exist_ok=True)

        video_paths = (
            path
            for path in self._wallpapers_dir.iterdir()
            if path.is_file() and path.suffix.casefold() in SUPPORTED_VIDEO_EXTENSIONS
        )
        for video_path in sorted(video_paths, key=lambda item: item.name.lower()):
            item = QListWidgetItem(video_path.stem)
            item.setData(Qt.ItemDataRole.UserRole, str(video_path.resolve()))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

            thumbnail = self._find_thumbnail(video_path.stem)
            if thumbnail is not None:
                pixmap = QPixmap(str(thumbnail))
                if not pixmap.isNull():
                    item.setIcon(QIcon(pixmap.scaled(
                        self.gallery.iconSize(),
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation,
                    )))
            if item.icon().isNull():
                item.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
            self.gallery.addItem(item)

        self._update_controls()

    def set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.download_button.setEnabled(not busy)
        self.import_button.setEnabled(not busy)
        self.url_input.setEnabled(not busy)
        self.auto_pause_checkbox.setEnabled(not busy)
        self._update_controls()

    def set_playback_state(self, active: bool, paused: bool) -> None:
        self._wallpaper_active = active
        self._wallpaper_paused = paused
        self._update_controls()

    def show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    def show_warning(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    def set_tray_available(self, available: bool) -> None:
        self._tray_available = available

    def _request_download(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            self.show_warning("URL requerida", "Pega la URL del video que quieres descargar.")
            return
        if not url.lower().startswith(("https://", "http://")):
            self.show_warning("URL no válida", "La URL debe comenzar con http:// o https://.")
            return

        self.set_busy(True)
        self.set_status("Preparando descarga…")
        self.download_requested.emit(url)

    def _open_import_dialog(self) -> None:
        if self._busy:
            return
        dialog_result = QFileDialog.getOpenFileNames(
            self,
            "Importar videos",
            "",
            VIDEO_FILE_FILTER,
        )
        paths = dialog_result[0]
        if paths:
            self._request_import(paths)

    def _request_import(self, paths: list[str]) -> None:
        supported_paths = [path for path in paths if is_supported_video(path)]
        if not supported_paths:
            self.set_status("Selecciona archivos de video compatibles.")
            return
        if self._busy:
            self.set_status("Espera a que termine la tarea actual.")
            return

        self.set_busy(True)
        self.set_status(f"Importando {len(supported_paths)} video(s)…")
        self.import_requested.emit(supported_paths)

    @staticmethod
    def _local_video_paths(mime_data: QMimeData) -> list[str]:
        if not mime_data.hasUrls():
            return []
        paths = []
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if is_supported_video(path):
                paths.append(path)
        return paths

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self._busy and self._local_video_paths(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if not self._busy and self._local_video_paths(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = self._local_video_paths(event.mimeData())
        if not self._busy and paths:
            self._request_import(paths)
            event.acceptProposedAction()
            return
        event.ignore()

    def _play_selected(self, _item: QListWidgetItem | None = None) -> None:
        item = self.gallery.currentItem()
        if item is None:
            self.set_status("Selecciona un video de la galería.")
            return
        self.wallpaper_selected.emit(item.data(Qt.ItemDataRole.UserRole))

    def _delete_selected(self) -> None:
        item = self.gallery.currentItem()
        if item is None:
            self.set_status("Selecciona un video para eliminar.")
            return

        video_path = Path(item.data(Qt.ItemDataRole.UserRole)).resolve()
        if video_path.parent != self._wallpapers_dir.resolve():
            self.show_error("No se pudo eliminar", "El archivo está fuera de la carpeta de wallpapers.")
            return

        answer = QMessageBox.question(
            self,
            "Eliminar video",
            f"¿Eliminar “{video_path.name}” y su miniatura?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.wallpaper_deletion_requested.emit(str(video_path))
        try:
            video_path.unlink(missing_ok=True)
            for thumbnail in self._wallpapers_dir.iterdir():
                if (
                    thumbnail.is_file()
                    and thumbnail.stem == video_path.stem
                    and thumbnail.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
                ):
                    thumbnail.unlink(missing_ok=True)
        except OSError as error:
            self.show_error("No se pudo eliminar", str(error))
            return

        self.refresh_gallery()
        self.set_status("Video eliminado.")

    def _find_thumbnail(self, stem: str) -> Path | None:
        for candidate in self._wallpapers_dir.iterdir():
            if (
                candidate.is_file()
                and candidate.stem == stem
                and candidate.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            ):
                return candidate
        return None

    def _update_controls(self) -> None:
        has_selection = self.gallery.currentItem() is not None
        self.play_button.setEnabled(has_selection and not self._busy)
        self.delete_button.setEnabled(has_selection and not self._busy)
        self.pause_button.setEnabled(
            self._wallpaper_active and not self._busy and not self._wallpaper_paused
        )
        self.resume_button.setEnabled(
            self._wallpaper_active and not self._busy and self._wallpaper_paused
        )
        self.stop_button.setEnabled(not self._busy)
        self.gallery.setEnabled(not self._busy)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._tray_available:
            self.hide()
            event.ignore()
            return
        event.accept()

    def _selection_changed(self, _current, _previous) -> None:
        self._update_controls()
