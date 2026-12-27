"""Import local videos and create gallery thumbnails."""

from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from PySide6.QtCore import QThread, Signal

from core.paths import get_base_dir

logger = logging.getLogger(__name__)

SUPPORTED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mkv", ".webm", ".mov", ".avi"})
VIDEO_FILE_FILTER = "Videos (*.mp4 *.mkv *.webm *.mov *.avi)"
_THUMBNAIL_EXTENSIONS = frozenset({".jpg", ".jpeg", ".webp"})
_COPY_CHUNK_SIZE = 1024 * 1024
_THUMBNAIL_TIMEOUT_SECONDS = 30

ProgressCallback = Callable[[str], None]


@dataclass
class ImportSummary:
    imported: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    thumbnail_warnings: list[str] = field(default_factory=list)
    cancelled: bool = False


def is_supported_video(path: str | Path) -> bool:
    return Path(path).suffix.casefold() in SUPPORTED_VIDEO_EXTENSIONS


def import_videos(
    video_paths: Iterable[str | Path],
    wallpapers_dir: Path | None = None,
    progress_callback: ProgressCallback | None = None,
) -> ImportSummary:
    target_dir = wallpapers_dir or Path(get_base_dir()) / "wallpapers"
    target_dir.mkdir(parents=True, exist_ok=True)
    sources = list(video_paths)
    summary = ImportSummary()

    for index, video_path in enumerate(sources, start=1):
        if QThread.currentThread().isInterruptionRequested():
            summary.cancelled = True
            break

        source = Path(video_path).expanduser()
        if progress_callback is not None:
            progress_callback(f"Importando video {index}/{len(sources)}: {source.name}")

        try:
            imported_path, thumbnail_path, thumbnail_warning = import_video(
                source,
                target_dir,
            )
        except InterruptedError:
            summary.cancelled = True
            break
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            logger.warning("No se pudo importar el video %s: %s", source, error)
            summary.errors.append(f"{source.name}: {error}")
            continue

        summary.imported.append(imported_path)
        if thumbnail_warning:
            summary.thumbnail_warnings.append(
                f"{imported_path.name}: {thumbnail_warning}"
            )
        elif thumbnail_path is None:
            logger.debug("Video importado sin miniatura: %s", imported_path)

    return summary


def import_video(
    source_path: str | Path,
    wallpapers_dir: Path | None = None,
) -> tuple[Path, Path | None, str | None]:
    source = Path(source_path).expanduser()
    if not is_supported_video(source):
        raise ValueError(
            f"Formato no admitido. Extensiones válidas: "
            f"{', '.join(sorted(SUPPORTED_VIDEO_EXTENSIONS))}."
        )
    if not source.is_file():
        raise FileNotFoundError(f"No se encontró el archivo: {source}")

    source = source.resolve()
    base_dir = Path(get_base_dir())
    target_dir = wallpapers_dir or base_dir / "wallpapers"
    target_dir.mkdir(parents=True, exist_ok=True)
    target_dir = target_dir.resolve()

    if source.parent == target_dir:
        imported_path = source
    else:
        imported_path = _copy_to_unique_destination(source, target_dir)

    thumbnail_path, thumbnail_warning = _create_thumbnail(imported_path, base_dir)
    return imported_path, thumbnail_path, thumbnail_warning


def _copy_to_unique_destination(source: Path, target_dir: Path) -> Path:
    index = 0
    while True:
        suffix = f"_{index}" if index else ""
        destination = target_dir / f"{source.stem}{suffix}{source.suffix}"
        if _has_stem_conflict(destination.stem, target_dir):
            index += 1
            continue
        try:
            output_file = destination.open("xb")
        except FileExistsError:
            index += 1
            continue

        try:
            with output_file:
                with source.open("rb") as input_file:
                    while chunk := input_file.read(_COPY_CHUNK_SIZE):
                        if QThread.currentThread().isInterruptionRequested():
                            raise InterruptedError("Importación cancelada.")
                        output_file.write(chunk)
            shutil.copystat(source, destination)
        except Exception:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                logger.warning("No se pudo eliminar una copia incompleta: %s", destination)
            raise

        return destination


def _has_stem_conflict(stem: str, target_dir: Path) -> bool:
    relevant_extensions = SUPPORTED_VIDEO_EXTENSIONS | _THUMBNAIL_EXTENSIONS
    return any(
        path.is_file()
        and path.stem.casefold() == stem.casefold()
        and path.suffix.casefold() in relevant_extensions
        for path in target_dir.iterdir()
    )


def _create_thumbnail(
    video_path: Path,
    base_dir: Path,
) -> tuple[Path | None, str | None]:
    for extension in _THUMBNAIL_EXTENSIONS:
        existing_thumbnail = video_path.with_suffix(extension)
        try:
            if existing_thumbnail.is_file() and existing_thumbnail.stat().st_size > 0:
                return existing_thumbnail, None
        except OSError as error:
            logger.warning("No se pudo leer la miniatura %s: %s", existing_thumbnail, error)
            return None, f"No se pudo leer la miniatura: {error}"

    ffmpeg = _find_ffmpeg(base_dir)
    if ffmpeg is None:
        return None, "FFmpeg no está disponible; se usará el icono de video."

    thumbnail_path = video_path.with_suffix(".jpg")
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-ss",
        "00:00:01",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "3",
        "-an",
        "-n",
        str(thumbnail_path),
    ]

    try:
        result = subprocess.run(
            command,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_THUMBNAIL_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as error:
        _remove_partial_thumbnail(thumbnail_path)
        logger.warning("No se pudo generar miniatura para %s: %s", video_path, error)
        return None, f"No se pudo generar la miniatura: {error}"

    try:
        thumbnail_created = (
            thumbnail_path.is_file() and thumbnail_path.stat().st_size > 0
        )
    except OSError as error:
        thumbnail_created = False
        detail = str(error)
    else:
        detail = result.stderr.strip() or "FFmpeg no produjo una imagen."

    if result.returncode != 0 or not thumbnail_created:
        _remove_partial_thumbnail(thumbnail_path)
        logger.warning("FFmpeg no generó miniatura para %s: %s", video_path, detail)
        return None, f"No se pudo generar la miniatura: {detail}"

    return thumbnail_path, None


def _find_ffmpeg(base_dir: Path) -> str | None:
    bundled_ffmpeg = base_dir / "ffmpeg.exe"
    if bundled_ffmpeg.is_file():
        return str(bundled_ffmpeg)
    return shutil.which("ffmpeg")


def _remove_partial_thumbnail(thumbnail_path: Path) -> None:
    try:
        thumbnail_path.unlink(missing_ok=True)
    except OSError:
        logger.warning("No se pudo limpiar la miniatura parcial: %s", thumbnail_path)


class ImportWorker(QThread):
    progress = Signal(str)
    completed = Signal(object)

    def __init__(
        self,
        video_paths: Iterable[str | Path],
        wallpapers_dir: Path,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._video_paths = list(video_paths)
        self._wallpapers_dir = wallpapers_dir

    def run(self) -> None:
        try:
            summary = import_videos(
                self._video_paths,
                self._wallpapers_dir,
                self.progress.emit,
            )
        except Exception as error:
            logger.exception("Falló la importación de videos.")
            summary = ImportSummary(errors=[str(error) or error.__class__.__name__])
        self.completed.emit(summary)
