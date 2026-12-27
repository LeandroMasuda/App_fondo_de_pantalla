"""Windows desktop integration for placing a native window behind the icons."""

from __future__ import annotations

import ctypes

import win32api
import win32con
import win32gui


class DesktopHook:
    """Find the desktop WorkerW window and parent a wallpaper window to it."""

    _PROGRAM_MANAGER_MESSAGE = 0x052C

    def find_worker_window(self) -> int:
        progman = win32gui.FindWindow("Progman", None)
        if not progman:
            raise RuntimeError("No se encontró la ventana Progman del escritorio.")

        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            progman,
            self._PROGRAM_MANAGER_MESSAGE,
            0,
            0,
            0x0002,
            1000,
            ctypes.byref(result),
        )

        desktop_host = 0

        def find_desktop_view(hwnd: int, _extra: object) -> bool:
            nonlocal desktop_host
            view = win32gui.FindWindowEx(hwnd, 0, "SHELLDLL_DefView", None)
            if view:
                desktop_host = hwnd
                return False
            return True

        win32gui.EnumWindows(find_desktop_view, None)
        if not desktop_host:
            raise RuntimeError("No se encontró la vista de iconos del escritorio.")

        worker = win32gui.FindWindowEx(0, desktop_host, "WorkerW", None)
        if not worker:
            raise RuntimeError("No se encontró una ventana WorkerW para el fondo animado.")
        return worker

    def attach_window(self, hwnd: int) -> None:
        worker = self.find_worker_window()
        win32gui.SetParent(hwnd, worker)

        style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        style = (style & ~win32con.WS_POPUP) | win32con.WS_CHILD
        win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style)

        width = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
        height = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
        win32gui.SetWindowPos(
            hwnd,
            win32con.HWND_BOTTOM,
            0,
            0,
            width,
            height,
            win32con.SWP_NOACTIVATE
            | win32con.SWP_FRAMECHANGED
            | win32con.SWP_SHOWWINDOW,
        )

    def detach_window(self, hwnd: int) -> None:
        if win32gui.IsWindow(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
            win32gui.SetParent(hwnd, 0)
