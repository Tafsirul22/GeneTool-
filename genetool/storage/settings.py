"""Persistent application settings backed by Qt QSettings."""

from __future__ import annotations
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import QByteArray, QSettings

logger = logging.getLogger(__name__)

_ORG_NAME = "GeneTool"
_APP_NAME = "GeneTool Workstation"


def get_qsettings() -> QSettings:
    """Returns the application QSettings instance."""
    return QSettings(_ORG_NAME, _APP_NAME)


def get_setting(key: str, default: Any = None, value_type: Optional[type] = None) -> Any:
    """Reads a setting value safely."""
    qs = get_qsettings()
    if value_type is not None:
        return qs.value(key, default, type=value_type)
    val = qs.value(key, default)
    return default if val is None else val


def set_setting(key: str, value: Any) -> None:
    """Writes a setting value and syncs."""
    qs = get_qsettings()
    qs.setValue(key, value)
    qs.sync()


def get_last_dir(scope: str = "default", fallback: Optional[str] = None) -> str:
    """Returns the last-used directory for a given dialog scope."""
    val = get_setting(f"paths/last_dir_{scope}", fallback or "")
    if val and Path(str(val)).exists():
        return str(val)
    return fallback or str(Path.home())


def set_last_dir(scope: str, path: str | Path) -> None:
    """Persists the directory of a selected file or folder."""
    p = Path(path)
    directory = str(p if p.is_dir() else p.parent)
    set_setting(f"paths/last_dir_{scope}", directory)


def get_engine_custom_paths() -> Dict[str, str]:
    """Loads all persisted custom engine executable paths."""
    qs = get_qsettings()
    qs.beginGroup("engines")
    paths: Dict[str, str] = {}
    for k in qs.childKeys():
        val = qs.value(k, "")
        if val:
            paths[k] = str(val)
    qs.endGroup()
    return paths


def set_engine_custom_path(engine_type: str, path: str) -> None:
    """Persists or clears a custom engine executable path."""
    qs = get_qsettings()
    if path:
        qs.setValue(f"engines/{engine_type}", path)
    else:
        qs.remove(f"engines/{engine_type}")
    qs.sync()


def save_window_geometry(geometry: QByteArray) -> None:
    """Saves main window geometry."""
    set_setting("window/geometry", geometry)


def load_window_geometry() -> Optional[QByteArray]:
    """Loads saved main window geometry if available."""
    val = get_qsettings().value("window/geometry")
    if isinstance(val, QByteArray) and not val.isEmpty():
        return val
    return None
