"""Background video downloading using yt-dlp."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal
from yt_dlp import YoutubeDL

from core.paths import BASE_DIR

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str], None]
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def download_video(
    url: str,
    output_dir: Path,
    progress_callback: ProgressCallback | None = None,
) -> tuple[Path, Path | None]:
    output_dir.mkdir(parents=True, exist_ok=True)

    options = {
        "format": (
            "best[ext=mp4]/"
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
            "best[ext=mp4]"
        ),
        "outtmpl": str(output_dir / "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "writethumbnail": True,
        "socket_timeout": 15,
        "retries": 1,
        "fragment_retries": 1,
        "extractor_retries": 1,
        "quiet": True,
        "no_warnings": False,
    }
    bundled_ffmpeg = BASE_DIR / "ffmpeg.exe"
    if bundled_ffmpeg.is_file():
        options["ffmpeg_location"] = str(bundled_ffmpeg)

    if progress_callback is not None:
        def report_progress(data: dict) -> None:
            if QThread.currentThread().isInterruptionRequested():
                raise InterruptedError("Descarga cancelada.")
            if data.get("status") == "downloading":
                percent = data.get("_percent_str", "").strip()
                if percent:
                    progress_callback(f"Descargando video… {percent}")
            elif data.get("status") == "finished":
                progress_callback("Procesando video y miniatura…")

        options["progress_hooks"] = [report_progress]

    with YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=True)
        if QThread.currentThread().isInterruptionRequested():
            raise InterruptedError("Descarga cancelada.")
        if not info:
            raise RuntimeError("yt-dlp no devolvió información del video.")

        candidates: list[Path] = []
        for key in ("filepath", "_filename"):
            value = info.get(key)
            if value:
                candidates.append(Path(value))

        try:
            candidates.append(Path(downloader.prepare_filename(info)))
        except (KeyError, TypeError, ValueError):
            logger.debug("yt-dlp no pudo calcular el nombre de archivo final", exc_info=True)

        requested_downloads = info.get("requested_downloads") or []
        for requested in requested_downloads:
            value = requested.get("filepath")
            if value:
                candidates.append(Path(value))

    output_root = output_dir.resolve()
    video_path = next(
        (
            candidate.resolve()
            for candidate in candidates
            if candidate.is_file()
            and candidate.resolve().parent == output_root
            and candidate.suffix.lower() == ".mp4"
        ),
        None,
    )

    if video_path is None:
        video_id = str(info.get("id", ""))
        if video_id:
            video_path = next(
                (
                    candidate.resolve()
                    for candidate in output_dir.iterdir()
                    if candidate.is_file()
                    and candidate.stem == video_id
                    and candidate.suffix.lower() == ".mp4"
                ),
                None,
            )

    if video_path is None:
        raise FileNotFoundError(
            "La descarga terminó, pero no se encontró el archivo MP4 resultante. "
            "Verifica que FFmpeg esté instalado."
        )

    video_id = str(info.get("id", video_path.stem))
    thumbnail = next(
        (
            candidate
            for candidate in output_dir.iterdir()
            if candidate.is_file()
            and candidate.stem == video_id
            and candidate.suffix.lower() in _IMAGE_EXTENSIONS
        ),
        None,
    )
    return video_path, thumbnail


class DownloadWorker(QThread):
    progress = Signal(str)
    completed = Signal(str, str)
    failed = Signal(str)

    def __init__(self, url: str, output_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self._url = url
        self._output_dir = output_dir

    def run(self) -> None:
        try:
            video_path, thumbnail_path = download_video(
                self._url,
                self._output_dir,
                self.progress.emit,
            )
        except InterruptedError:
            logger.info("Descarga cancelada: %s", self._url)
            self.failed.emit("Descarga cancelada.")
            return
        except Exception as error:
            logger.exception("Falló la descarga de %s", self._url)
            self.failed.emit(str(error) or error.__class__.__name__)
            return

        self.completed.emit(
            str(video_path),
            str(thumbnail_path) if thumbnail_path else "",
        )
