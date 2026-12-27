from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.importer import ImportWorker, _find_ffmpeg, import_videos


class ImportVideosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_ffmpeg_prefers_the_executable_directory_then_uses_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            base_dir = Path(temporary_dir)
            bundled_ffmpeg = base_dir / "ffmpeg.exe"
            bundled_ffmpeg.write_bytes(b"ffmpeg")

            with patch("core.importer.shutil.which", return_value="system-ffmpeg") as which:
                self.assertEqual(_find_ffmpeg(base_dir), str(bundled_ffmpeg))
                which.assert_not_called()

            bundled_ffmpeg.unlink()
            with patch("core.importer.shutil.which", return_value="system-ffmpeg") as which:
                self.assertEqual(_find_ffmpeg(base_dir), "system-ffmpeg")
                which.assert_called_once_with("ffmpeg")

    def test_duplicate_names_get_numeric_suffixes_and_failed_thumbnails_are_nonfatal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            first_source = root / "first" / "clip.mp4"
            second_source = root / "second" / "clip.mp4"
            wallpapers = root / "wallpapers"
            first_source.parent.mkdir()
            second_source.parent.mkdir()
            first_source.write_bytes(b"first video")
            second_source.write_bytes(b"second video")

            with patch("core.importer._find_ffmpeg", return_value=None):
                result = import_videos([first_source, second_source], wallpapers)

            self.assertEqual([path.name for path in result.imported], ["clip.mp4", "clip_1.mp4"])
            self.assertEqual(result.imported[0].read_bytes(), b"first video")
            self.assertEqual(result.imported[1].read_bytes(), b"second video")
            self.assertEqual(len(result.thumbnail_warnings), 2)
            self.assertEqual(result.errors, [])

    def test_different_video_extensions_do_not_share_a_thumbnail_stem(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            mp4_source = root / "mp4" / "clip.mp4"
            mkv_source = root / "mkv" / "clip.mkv"
            wallpapers = root / "wallpapers"
            mp4_source.parent.mkdir()
            mkv_source.parent.mkdir()
            mp4_source.write_bytes(b"mp4")
            mkv_source.write_bytes(b"mkv")

            with patch("core.importer._find_ffmpeg", return_value=None):
                result = import_videos([mp4_source, mkv_source], wallpapers)

            self.assertEqual(
                [path.name for path in result.imported],
                ["clip.mp4", "clip_1.mkv"],
            )

    def test_ffmpeg_thumbnail_uses_one_frame_and_keeps_the_video(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            source = root / "source.mov"
            wallpapers = root / "wallpapers"
            source.write_bytes(b"video")

            def create_thumbnail(command, **kwargs):
                self.assertEqual(kwargs["timeout"], 30)
                Path(command[-1]).write_bytes(b"jpeg")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch("core.importer._find_ffmpeg", return_value="ffmpeg.exe"), patch(
                "core.importer.subprocess.run",
                side_effect=create_thumbnail,
            ) as run_ffmpeg:
                result = import_videos([source], wallpapers)

            imported_video = wallpapers / "source.mov"
            self.assertEqual(result.imported, [imported_video])
            self.assertTrue(imported_video.is_file())
            self.assertEqual((wallpapers / "source.jpg").read_bytes(), b"jpeg")
            self.assertIn("-ss", run_ffmpeg.call_args.args[0])
            self.assertIn("00:00:01", run_ffmpeg.call_args.args[0])
            self.assertEqual(result.thumbnail_warnings, [])

    def test_ffmpeg_failure_does_not_discard_imported_video(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            source = root / "source.avi"
            wallpapers = root / "wallpapers"
            source.write_bytes(b"video")

            with patch("core.importer._find_ffmpeg", return_value="ffmpeg.exe"), patch(
                "core.importer.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    ["ffmpeg.exe"],
                    1,
                    "",
                    "unsupported codec",
                ),
            ):
                result = import_videos([source], wallpapers)

            self.assertTrue((wallpapers / "source.avi").is_file())
            self.assertEqual(len(result.imported), 1)
            self.assertEqual(len(result.thumbnail_warnings), 1)
            self.assertFalse((wallpapers / "source.jpg").exists())

    def test_unsupported_file_is_reported_without_stopping_batch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            valid_source = root / "clip.webm"
            invalid_source = root / "notes.txt"
            valid_source.write_bytes(b"video")
            invalid_source.write_text("not a video", encoding="utf-8")

            with patch("core.importer._find_ffmpeg", return_value=None):
                result = import_videos(
                    [invalid_source, valid_source],
                    root / "wallpapers",
                )

            self.assertEqual([path.name for path in result.imported], ["clip.webm"])
            self.assertEqual(len(result.errors), 1)
            self.assertIn("notes.txt", result.errors[0])

    def test_import_worker_finishes_and_emits_its_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            source = root / "clip.mp4"
            source.write_bytes(b"video")
            worker = ImportWorker([source], root / "wallpapers")
            summaries = []
            worker.completed.connect(summaries.append)

            with patch("core.importer._find_ffmpeg", return_value=None):
                worker.start()
                self.assertTrue(worker.wait(5000))
            self.app.processEvents()

            self.assertFalse(worker.isRunning())
            self.assertEqual(len(summaries), 1)
            self.assertEqual([path.name for path in summaries[0].imported], ["clip.mp4"])


if __name__ == "__main__":
    unittest.main()
