"""libmpv-backed wallpaper playback."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from core.desktop_hook import DesktopHook


class WallpaperPlayer:
    def __init__(self) -> None:
        self._hook = DesktopHook()
        self._host: QWidget | None = None
        self._mpv = None

    def play(self, video_path: str | Path) -> None:
        path = Path(video_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"No se encontró el video: {path}")

        self.stop()

        host = QWidget(None, Qt.WindowType.FramelessWindowHint)
        host.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        host.setGeometry(
            0,
            0,
            self._screen_width(),
            self._screen_height(),
        )
        hwnd = int(host.winId())
        try:
            self._hook.attach_window(hwnd)
        except Exception:
            host.close()
            raise

        try:
            import mpv
        except (ImportError, OSError) as error:
            self._hook.detach_window(hwnd)
            host.close()
            raise RuntimeError(
                "No se pudo cargar python-mpv/libmpv. Instala una versión "
                "compatible de libmpv y agrega su carpeta al PATH de Windows."
            ) from error

        try:
            player = mpv.MPV(
                wid=hwnd,
                loop_file="inf",
                mute="yes",
                panscan=1.0,
                hwdec="auto-safe",
                vo="gpu",
                input_default_bindings=False,
                input_vo_keyboard=False,
                osc=False,
            )
            player.play(str(path))
        except Exception:
            self._hook.detach_window(hwnd)
            host.close()
            raise

        host.show()
        self._host = host
        self._mpv = player

    def stop(self) -> None:
        player, self._mpv = self._mpv, None
        host, self._host = self._host, None

        try:
            if player is not None:
                player.terminate()
        finally:
            if host is not None:
                hwnd = int(host.winId())
                self._hook.detach_window(hwnd)
                host.close()

    @staticmethod
    def _screen_width() -> int:
        import win32api
        import win32con

        return win32api.GetSystemMetrics(win32con.SM_CXSCREEN)

    @staticmethod
    def _screen_height() -> int:
        import win32api
        import win32con

        return win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
