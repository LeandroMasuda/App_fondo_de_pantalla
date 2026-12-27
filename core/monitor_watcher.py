"""Low-frequency monitor for fullscreen or maximized foreground windows."""

from __future__ import annotations

import logging

import win32api
import win32con
import win32gui
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QWidget

logger = logging.getLogger(__name__)

_IGNORED_WINDOW_CLASSES = {
    "progman",
    "workerw",
    "shell_traywnd",
    "shell_secondarytraywnd",
}
_RECT_TOLERANCE = 2


class MonitorWatcher(QObject):
    """Emit state changes when another app occupies the primary monitor."""

    obstruction_changed = Signal(bool)

    def __init__(self, main_window: QWidget, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._main_window = main_window
        self._enabled = False
        self._obstructed = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._check_foreground)

    @property
    def is_obstructed(self) -> bool:
        return self._obstructed

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self._enabled:
            return
        self._enabled = enabled

        if enabled:
            self._timer.start()
            self._check_foreground()
        else:
            self._timer.stop()
            self._set_obstructed(False)

    def stop(self) -> None:
        self._timer.stop()
        self._enabled = False
        self._set_obstructed(False)

    def _check_foreground(self) -> None:
        if not self._enabled:
            return
        try:
            obstructed = self._has_obstructing_foreground_window()
        except (win32api.error, win32gui.error):
            logger.debug("La ventana activa cambió durante la comprobación.", exc_info=True)
            obstructed = False
        self._set_obstructed(obstructed)

    def _has_obstructing_foreground_window(self) -> bool:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return False

        root = win32gui.GetAncestor(hwnd, win32con.GA_ROOT) or hwnd
        if root == int(self._main_window.winId()):
            return False

        window_class = win32gui.GetClassName(root).casefold()
        if window_class in _IGNORED_WINDOW_CLASSES:
            return False

        primary_monitor = win32api.MonitorFromPoint(
            (0, 0),
            win32con.MONITOR_DEFAULTTOPRIMARY,
        )
        if win32api.MonitorFromWindow(
            root,
            win32con.MONITOR_DEFAULTTONEAREST,
        ) != primary_monitor:
            return False

        monitor_rect = win32api.GetMonitorInfo(primary_monitor)["Monitor"]
        left, top, right, bottom = win32gui.GetWindowRect(root)
        if win32gui.GetWindowPlacement(root)[1] == win32con.SW_SHOWMAXIMIZED:
            return True

        monitor_left, monitor_top, monitor_right, monitor_bottom = monitor_rect
        return (
            abs(left - monitor_left) <= _RECT_TOLERANCE
            and abs(top - monitor_top) <= _RECT_TOLERANCE
            and abs(right - monitor_right) <= _RECT_TOLERANCE
            and abs(bottom - monitor_bottom) <= _RECT_TOLERANCE
        )

    def _set_obstructed(self, obstructed: bool) -> None:
        if obstructed == self._obstructed:
            return
        self._obstructed = obstructed
        self.obstruction_changed.emit(obstructed)
