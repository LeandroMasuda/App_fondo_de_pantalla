"""Windows desktop integration for placing a native window behind the icons."""

from __future__ import annotations

import ctypes
import time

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

        for attempt in range(3):
            for w_param, l_param in ((0xD, 0x1), (0, 0)):
                result = ctypes.c_ulong()
                ctypes.windll.user32.SendMessageTimeoutW(
                    progman,
                    self._PROGRAM_MANAGER_MESSAGE,
                    w_param,
                    l_param,
                    0x0002,
                    1000,
                    ctypes.byref(result),
                )

            worker = self._find_classic_worker()
            if worker:
                return worker

            worker = self._find_child_worker(progman)
            if worker:
                return worker

            if attempt < 2:
                time.sleep(0.05)

        # Some Explorer configurations do not expose a separate WorkerW host.
        # Parenting to Progman is preferable to preventing the wallpaper from starting.
        return progman

    @staticmethod
    def _find_classic_worker() -> int:
        desktop_host = 0

        def find_desktop_view(hwnd: int, _extra: object) -> bool:
            nonlocal desktop_host
            if win32gui.FindWindowEx(hwnd, 0, "SHELLDLL_DefView", None):
                desktop_host = hwnd
                return False
            return True

        win32gui.EnumWindows(find_desktop_view, None)
        if not desktop_host:
            return 0
        return win32gui.FindWindowEx(0, desktop_host, "WorkerW", None)

    @staticmethod
    def _find_child_worker(progman: int) -> int:
        worker = win32gui.FindWindowEx(progman, 0, "WorkerW", None)
        if worker:
            return worker

        child_worker = 0

        def find_worker(hwnd: int, _extra: object) -> bool:
            nonlocal child_worker
            if win32gui.GetClassName(hwnd) == "WorkerW" and win32gui.GetParent(hwnd) == progman:
                child_worker = hwnd
                return False
            return True

        win32gui.EnumChildWindows(progman, find_worker, None)
        return child_worker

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
