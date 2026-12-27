"""Application paths and native DLL search setup."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return str(Path(__file__).resolve().parent.parent)


BASE_DIR = Path(get_base_dir())
WALLPAPERS_DIR = BASE_DIR / "wallpapers"
CONFIG_PATH = BASE_DIR / "config.json"

_DLL_DIRECTORY_HANDLES: list[object] = []
_REGISTERED_DLL_DIRECTORIES: set[str] = set()


def configure_dll_search_path() -> None:
    base_dir = get_base_dir()
    normalized_base = os.path.normcase(os.path.abspath(base_dir))
    path_entries = os.environ.get("PATH", "").split(os.pathsep)
    remaining_entries = [
        entry
        for entry in path_entries
        if not entry
        or os.path.normcase(os.path.abspath(entry)) != normalized_base
    ]
    os.environ["PATH"] = os.pathsep.join([base_dir, *remaining_entries])

    if hasattr(os, "add_dll_directory") and normalized_base not in _REGISTERED_DLL_DIRECTORIES:
        _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(base_dir))
        _REGISTERED_DLL_DIRECTORIES.add(normalized_base)
