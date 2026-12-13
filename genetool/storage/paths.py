"""Windows-compliant filesystem paths with long-path, OneDrive, and non-ASCII support."""

from __future__ import annotations
import os
import sys
from pathlib import Path


def normalize_long_path(path: Union[str, Path]) -> Path:
    """Ensures long paths (>260 characters) on Windows are prefixed with \\\\?\\ if absolute."""
    p_str = str(path)
    if sys.platform == "win32":
        # Check if already extended
        if not p_str.startswith("\\\\?\\") and len(p_str) > 240 and os.path.isabs(p_str):
            p_str = "\\\\?\\" + os.path.abspath(p_str)
    return Path(p_str)


def get_appdata_dir() -> Path:
    """Returns %APPDATA%\\GeneTool for persistent settings."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        appdata = str(Path.home() / "AppData" / "Roaming")
    p = Path(appdata) / "GeneTool"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_local_appdata_dir() -> Path:
    """Returns %LOCALAPPDATA%\\GeneTool for cache, temp, and logs."""
    local_appdata = os.environ.get("LOCALAPPDATA")
    if not local_appdata:
        local_appdata = str(Path.home() / "AppData" / "Local")
    p = Path(local_appdata) / "GeneTool"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_default_projects_dir() -> Path:
    """Returns default project folder in Documents\\GeneTool Projects."""
    # Check OneDrive Documents first if present
    onedrive = os.environ.get("OneDrive")
    if onedrive and (Path(onedrive) / "Documents").exists():
        docs = Path(onedrive) / "Documents"
    else:
        user_profile = os.environ.get("USERPROFILE", str(Path.home()))
        docs = Path(user_profile) / "Documents"

    p = docs / "GeneTool Projects"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        # Fallback to local appdata if user documents is restricted
        p = get_local_appdata_dir() / "Projects"
        p.mkdir(parents=True, exist_ok=True)
    return p


def get_logs_dir() -> Path:
    p = get_local_appdata_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_cache_dir() -> Path:
    p = get_local_appdata_dir() / "cache"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_global_library_dir() -> Path:
    """Returns default shared library directory."""
    p = get_local_appdata_dir() / "library"
    p.mkdir(parents=True, exist_ok=True)
    return p
