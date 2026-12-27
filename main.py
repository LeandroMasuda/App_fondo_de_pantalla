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
from core.importer import ImportWorker, ImportSummary
from core.monitor_watcher import MonitorWatcher
from core.paths import CONFIG_PATH, WALLPAPERS_DIR, configure_dll_search_path
from ui.main_window import MainWindow

DEFAULT_CONFIG = {
    "last_wallpaper": None,
    "autoplay_last_wallpaper": True,
    "pause_on_fullscreen": True,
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
        if not isinstance(config["pause_on_fullscreen"], bool):
            raise ValueError("pause_on_fullscreen debe ser true o false.")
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
    configure_dll_search_path()
    from core.player import WallpaperPlayer

    app = QApplication(sys.argv)
    app.setApplicationName("WinLiveWall")
    app.setQuitOnLastWindowClosed(False)

    WALLPAPERS_DIR.mkdir(parents=True, exist_ok=True)
    config, config_warning = load_config()
    player = WallpaperPlayer()
    window = MainWindow(WALLPAPERS_DIR, config["pause_on_fullscreen"])
    monitor_watcher = MonitorWatcher(window)

    worker: DownloadWorker | ImportWorker | None = None
    exiting = False
    wallpaper_active = False
    manual_paused = False
    auto_paused = False
    pause_action: QAction | None = None
    resume_action: QAction | None = None

    def persist_config() -> None:
        try:
            save_config(config)
        except OSError as error:
            logger.exception("No se pudo guardar la configuración")
            window.show_warning(
                "No se pudo guardar la configuración",
                f"El fondo funciona, pero no se pudo guardar la configuración:\n{error}",
            )

    def update_playback_controls() -> None:
        paused = manual_paused or auto_paused
        window.set_playback_state(wallpaper_active, paused)
        if pause_action is not None:
            pause_action.setEnabled(wallpaper_active and not manual_paused)
        if resume_action is not None:
            resume_action.setEnabled(wallpaper_active and paused)

    def update_config(last_wallpaper: str | None) -> None:
        config["last_wallpaper"] = last_wallpaper
        persist_config()

    def start_wallpaper(path: str) -> None:
        nonlocal wallpaper_active, manual_paused, auto_paused
        try:
            player.play(path)
        except Exception as error:
            logger.exception("No se pudo establecer el fondo")
            window.set_status("No se pudo establecer el fondo.")
            window.show_error("Error al reproducir", str(error))
            return

        wallpaper_active = True
        manual_paused = False
        auto_paused = False
        update_config(path)
        if monitor_watcher.is_obstructed:
            foreground_obstruction_changed(True)
        else:
            window.set_status(f"Fondo activo: {Path(path).name}")
            update_playback_controls()

    def stop_wallpaper() -> None:
        nonlocal wallpaper_active, manual_paused, auto_paused
        try:
            player.stop()
        except Exception as error:
            logger.exception("No se pudo detener el reproductor")
            window.show_error("Error al detener", str(error))
            return

        wallpaper_active = False
        manual_paused = False
        auto_paused = False
        update_config(None)
        update_playback_controls()
        window.set_status("Fondo animado detenido.")

    def set_manual_pause(paused: bool) -> None:
        nonlocal manual_paused, auto_paused
        if not wallpaper_active:
            return

        should_remain_auto_paused = not paused and monitor_watcher.is_obstructed
        try:
            if paused or should_remain_auto_paused:
                player.pause()
            else:
                player.resume()
        except Exception as error:
            logger.exception("No se pudo cambiar el estado de pausa")
            window.show_error("Error de reproducción", str(error))
            return

        manual_paused = paused
        auto_paused = should_remain_auto_paused
        update_playback_controls()
        if paused:
            window.set_status("Fondo pausado manualmente.")
        elif should_remain_auto_paused:
            window.set_status("Fondo pausado mientras otra ventana ocupa la pantalla.")
        else:
            window.set_status("Fondo animado reanudado.")

    def foreground_obstruction_changed(obstructed: bool) -> None:
        nonlocal auto_paused
        if not wallpaper_active:
            return

        if obstructed and not manual_paused and not auto_paused:
            try:
                player.pause()
            except Exception as error:
                logger.exception("No se pudo pausar automáticamente el fondo")
                window.show_error("Error de reproducción", str(error))
                return
            auto_paused = True
            window.set_status("Fondo pausado mientras otra ventana ocupa la pantalla.")
        elif not obstructed and auto_paused and not manual_paused:
            try:
                player.resume()
            except Exception as error:
                logger.exception("No se pudo reanudar automáticamente el fondo")
                window.show_error("Error de reproducción", str(error))
                return
            auto_paused = False
            window.set_status("Fondo animado reanudado.")

        update_playback_controls()

    def set_auto_pause_enabled(enabled: bool) -> None:
        config["pause_on_fullscreen"] = enabled
        monitor_watcher.set_enabled(enabled)
        persist_config()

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

    def begin_import(paths: list[str]) -> None:
        nonlocal worker
        if worker is not None and worker.isRunning():
            window.set_status("Espera a que termine la tarea actual.")
            return

        worker = ImportWorker(paths, WALLPAPERS_DIR, window)
        current_worker = worker

        def import_completed(summary: ImportSummary) -> None:
            window.set_busy(False)
            window.refresh_gallery()

            messages = []
            if summary.imported:
                messages.append(f"Se importaron {len(summary.imported)} video(s).")
            if summary.thumbnail_warnings:
                messages.append(
                    f"{len(summary.thumbnail_warnings)} sin miniatura."
                )
            if summary.errors:
                messages.append(f"{len(summary.errors)} no se pudieron importar.")
            if summary.cancelled:
                messages.append("Importación cancelada.")
            window.set_status(" ".join(messages) or "No se importaron videos.")

            if summary.errors:
                details = "\n".join(summary.errors[:10])
                window.show_warning("Importación incompleta", details)

        def release_worker() -> None:
            nonlocal worker
            if worker is current_worker:
                worker = None

        current_worker.progress.connect(window.set_status)
        current_worker.completed.connect(import_completed)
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
    pause_action = QAction("Pausar fondo", tray_menu)
    pause_action.triggered.connect(lambda: set_manual_pause(True))
    resume_action = QAction("Reanudar fondo", tray_menu)
    resume_action.triggered.connect(lambda: set_manual_pause(False))
    quit_action = QAction("Salir", tray_menu)
    quit_action.triggered.connect(app.quit)
    tray_menu.addAction(show_action)
    tray_menu.addAction(pause_action)
    tray_menu.addAction(resume_action)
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
    window.import_requested.connect(begin_import)
    window.wallpaper_selected.connect(start_wallpaper)
    window.wallpaper_stopped.connect(stop_wallpaper)
    window.wallpaper_pause_requested.connect(lambda: set_manual_pause(True))
    window.wallpaper_resume_requested.connect(lambda: set_manual_pause(False))
    window.auto_pause_changed.connect(set_auto_pause_enabled)
    window.wallpaper_deletion_requested.connect(wallpaper_deletion_requested)
    monitor_watcher.obstruction_changed.connect(foreground_obstruction_changed)
    update_playback_controls()

    def shutdown() -> None:
        nonlocal exiting
        if exiting:
            return
        exiting = True
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            worker.wait()
        monitor_watcher.stop()
        try:
            player.stop()
        except Exception:
            logger.exception("Error al cerrar el reproductor")
        tray_icon.hide()

    app.aboutToQuit.connect(shutdown)

    window.show()
    if config_warning:
        QMessageBox.warning(window, "Configuración", config_warning)

    monitor_watcher.set_enabled(config["pause_on_fullscreen"])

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
