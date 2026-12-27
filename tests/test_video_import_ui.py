from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


class VideoImportUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary_dir = tempfile.TemporaryDirectory()
        self.wallpapers_dir = Path(self.temporary_dir.name)
        self.window = MainWindow(self.wallpapers_dir)

    def tearDown(self) -> None:
        self.window.close()
        self.temporary_dir.cleanup()

    def _mime_data(self, path: Path) -> QMimeData:
        mime_data = QMimeData()
        mime_data.setUrls([QUrl.fromLocalFile(str(path))])
        return mime_data

    def test_import_button_opens_filtered_multiselect_dialog(self) -> None:
        video = self.wallpapers_dir / "selected.mkv"
        requested: list[list[str]] = []
        self.window.import_requested.connect(requested.append)
        with patch(
            "ui.main_window.QFileDialog.getOpenFileNames",
            return_value=([str(video)], "Videos"),
        ) as open_dialog:
            self.window.import_button.click()

        self.assertEqual([[Path(path) for path in batch] for batch in requested], [[video]])
        self.assertIn("*.mkv", open_dialog.call_args.args[3])

    def test_gallery_includes_all_supported_video_formats(self) -> None:
        (self.wallpapers_dir / "movie.mkv").write_bytes(b"video")
        (self.wallpapers_dir / "clip.webm").write_bytes(b"video")

        self.window.refresh_gallery()

        self.assertEqual(self.window.gallery.count(), 2)

    def test_drag_and_drop_accepts_only_local_supported_video_urls(self) -> None:
        video = self.wallpapers_dir / "dragged.webm"
        mime_data = self._mime_data(video)
        requested: list[list[str]] = []
        self.window.import_requested.connect(requested.append)

        enter_event = QDragEnterEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move_event = QDragMoveEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        drop_event = QDropEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        self.window.dragEnterEvent(enter_event)
        self.window.dragMoveEvent(move_event)
        self.window.dropEvent(drop_event)

        self.assertTrue(enter_event.isAccepted())
        self.assertTrue(move_event.isAccepted())
        self.assertTrue(drop_event.isAccepted())
        self.assertEqual([[Path(path) for path in batch] for batch in requested], [[video]])

    def test_drag_rejects_non_video_and_remote_urls(self) -> None:
        mime_data = QMimeData()
        mime_data.setUrls(
            [
                QUrl.fromLocalFile(str(self.wallpapers_dir / "notes.txt")),
                QUrl("https://example.test/video.mp4"),
            ]
        )
        event = QDragEnterEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        self.window.dragEnterEvent(event)

        self.assertFalse(event.isAccepted())

    def test_drop_on_central_content_reaches_main_window_handler(self) -> None:
        video = self.wallpapers_dir / "dropped.avi"
        mime_data = self._mime_data(video)
        requested: list[list[str]] = []
        self.window.import_requested.connect(requested.append)
        enter_event = QDragEnterEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        drop_event = QDropEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        QCoreApplication.sendEvent(self.window.centralWidget(), enter_event)
        QCoreApplication.sendEvent(self.window.centralWidget(), drop_event)

        self.assertTrue(enter_event.isAccepted())
        self.assertTrue(drop_event.isAccepted())
        self.assertEqual(
            [[Path(path) for path in batch] for batch in requested],
            [[video]],
        )


if __name__ == "__main__":
    unittest.main()
