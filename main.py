"""WinLiveWall application entry point."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QStyle, QSystemTrayIcon

from core.downloader import DownloadWorker
from core.player import WallpaperPlayer
from ui.main_window import MainWindow

APP_DIR = Path(__file__).resolve().parent
WALLPAPERS_DIR = APP_DIR / "wallpapers"
CONFIG_PATH = APP_DIR / "config.json"
DEFAULT_CONFIG = {
    "last_wallpaper": None,
    "autoplay_last_wallpaper": True,
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("winlivewall")


def load_config() -> tuple[dict, str | None]:
    if not CONFIG_PATH.is_file():
        return DEFAULT_CONFIG.copy(), None

    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
            stored = json.load(config_file)
        if not isinstance(stored, dict):
            raise ValueError("La raíz de config.json debe ser un objeto JSON.")
        config = {**DEFAULT_CONFIG, **stored}
        if not isinstance(config["autoplay_last_wallpaper"], bool):
            raise ValueError("autoplay_last_wallpaper debe ser true o false.")
        if config["last_wallpaper"] is not None and not isinstance(config["last_wallpaper"], str):
            raise ValueError("last_wallpaper debe ser una ruta o null.")
        return config, None
    except (OSError, json.JSONDecodeError, ValueError) as error:
        logger.exception("No se pudo leer la configuración")
        return DEFAULT_CONFIG.copy(), f"No se pudo leer config.json; se usarán los valores predeterminados.\n\n{error}"


def save_config(config: dict) -> None:
    temporary_path = CONFIG_PATH.with_suffix(".json.tmp")
    with temporary_path.open("w", encoding="utf-8") as config_file:
        json.dump(config, config_file, indent=2, ensure_ascii=False)
        config_file.write("\n")
    temporary_path.replace(CONFIG_PATH)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("WinLiveWall")
    app.setQuitOnLastWindowClosed(False)

    WALLPAPERS_DIR.mkdir(parents=True, exist_ok=True)
    config, config_warning = load_config()
    player = WallpaperPlayer()
    window = MainWindow(WALLPAPERS_DIR)

    worker: DownloadWorker | None = None
    exiting = False

    def update_config(last_wallpaper: str | None) -> None:
        config["last_wallpaper"] = last_wallpaper
        try:
            save_config(config)
        except OSError as error:
            logger.exception("No se pudo guardar config.json")
            window.show_warning(
                "No se pudo guardar la configuración",
                f"El fondo funciona, pero no se pudo guardar la configuración:\n{error}",
            )

    def start_wallpaper(path: str) -> None:
        try:
            player.play(path)
        except Exception as error:
            logger.exception("No se pudo establecer el fondo")
            window.set_status("No se pudo establecer el fondo.")
            window.show_error("Error al reproducir", str(error))
            return

        update_config(path)
        window.set_status(f"Fondo activo: {Path(path).name}")

    def stop_wallpaper() -> None:
        try:
            player.stop()
        except Exception as error:
            logger.exception("No se pudo detener el reproductor")
            window.show_error("Error al detener", str(error))
            return

        update_config(None)
        window.set_status("Fondo animado detenido.")

    def begin_download(url: str) -> None:
        nonlocal worker
        if worker is not None and worker.isRunning():
            window.set_status("Ya hay una descarga en curso.")
            return

        worker = DownloadWorker(url, WALLPAPERS_DIR, window)
        current_worker = worker

        def download_completed(video_path: str, _thumbnail_path: str) -> None:
            window.set_busy(False)
            window.refresh_gallery()
            window.set_status(f"Descarga completada: {Path(video_path).name}")
            window.url_input.clear()

        def download_failed(message: str) -> None:
            window.set_busy(False)
            window.set_status("La descarga falló.")
            window.show_error("Error de descarga", message)

        def release_worker() -> None:
            nonlocal worker
            if worker is current_worker:
                worker = None

        current_worker.progress.connect(window.set_status)
        current_worker.completed.connect(download_completed)
        current_worker.failed.connect(download_failed)
        current_worker.finished.connect(release_worker)
        current_worker.finished.connect(current_worker.deleteLater)
        current_worker.start()

    def wallpaper_deletion_requested(path: str) -> None:
        active_wallpaper = config.get("last_wallpaper")
        if active_wallpaper and Path(active_wallpaper).resolve() == Path(path).resolve():
            stop_wallpaper()

    def show_window() -> None:
        window.show()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    tray_icon = QSystemTrayIcon(
        app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),
        app,
    )
    tray_icon.setToolTip("WinLiveWall")
    tray_menu = QMenu()
    show_action = QAction("Abrir WinLiveWall", tray_menu)
    show_action.triggered.connect(show_window)
    quit_action = QAction("Salir", tray_menu)
    quit_action.triggered.connect(app.quit)
    tray_menu.addAction(show_action)
    tray_menu.addSeparator()
    tray_menu.addAction(quit_action)
    tray_icon.setContextMenu(tray_menu)
    tray_icon.activated.connect(
        lambda reason: show_window()
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick
        else None
    )

    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    window.set_tray_available(tray_available)
    app.setQuitOnLastWindowClosed(not tray_available)
    if tray_available:
        tray_icon.show()
    else:
        logger.warning("La bandeja del sistema no está disponible; cerrar la ventana terminará la aplicación.")

    window.download_requested.connect(begin_download)
    window.wallpaper_selected.connect(start_wallpaper)
    window.wallpaper_stopped.connect(stop_wallpaper)
    window.wallpaper_deletion_requested.connect(wallpaper_deletion_requested)

    def shutdown() -> None:
        nonlocal exiting
        if exiting:
            return
        exiting = True
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            worker.wait()
        try:
            player.stop()
        except Exception:
            logger.exception("Error al cerrar el reproductor")

    app.aboutToQuit.connect(shutdown)

    window.show()
    if config_warning:
        QMessageBox.warning(window, "Configuración", config_warning)

    last_wallpaper = config.get("last_wallpaper")
    if config.get("autoplay_last_wallpaper") and last_wallpaper:
        saved_path = Path(last_wallpaper)
        if saved_path.is_file():
            QTimer.singleShot(0, lambda: start_wallpaper(str(saved_path)))
        else:
            window.set_status("El último fondo guardado ya no existe.")

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
