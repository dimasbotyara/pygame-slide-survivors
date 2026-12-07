"""Portable resource lookup and per-user OS configuration/data locations."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Iterable

from platformdirs import PlatformDirs

from app_version import APP_ID

CONFIG_DIR_ENV = "SLIDE_SURVIVORS_CONFIG_DIR"
DATA_DIR_ENV = "SLIDE_SURVIVORS_DATA_DIR"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) or getattr(sys, "_MEIPASS", None))


def source_root() -> Path:
    """Directory containing the source modules (never the process working directory)."""
    return Path(__file__).resolve().parent


def resource_root() -> Path:
    """Read-only bundle root in PyInstaller builds, source root otherwise."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle)
    return source_root()


def resource_path(*parts: str) -> Path:
    return resource_root().joinpath(*parts)


def legacy_source_file(name: str) -> Path | None:
    """Old builds wrote next to main.py; a frozen temp extraction dir is never a save location."""
    if is_frozen():
        return None
    return source_root() / name


def legacy_home_dir() -> Path:
    return Path.home() / ".slide_survivors"


def user_config_dir() -> Path:
    override = os.environ.get(CONFIG_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    # Roaming AppData on Windows, XDG_CONFIG_HOME on Linux, Application Support on macOS.
    return Path(PlatformDirs(APP_ID, appauthor=False, roaming=True).user_config_dir)


def user_data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    # Local AppData on Windows, XDG_DATA_HOME on Linux, Application Support on macOS.
    return Path(PlatformDirs(APP_ID, appauthor=False).user_data_dir)


def config_file(name: str) -> Path:
    return user_config_dir() / name


def data_file(name: str) -> Path:
    return user_data_dir() / name


def legacy_candidates(
    primary: Path,
    default_primary: Path,
    legacy: Iterable[Path | None],
    default_legacy: tuple[Path | None, ...],
) -> tuple[Path, ...]:
    """Return legacy files only for the real default target (or an explicitly patched test setup).

    Tests that redirect only ``primary`` into a temporary directory must never import or delete a
    developer's real legacy files.
    """
    legacy_tuple = tuple(legacy)
    if Path(primary) != Path(default_primary) and legacy_tuple == default_legacy:
        return ()
    primary_abs = Path(os.path.abspath(os.fspath(primary)))
    seen = {primary_abs}
    result = []
    for item in legacy_tuple:
        if item is None:
            continue
        candidate = Path(item)
        key = Path(os.path.abspath(os.fspath(candidate)))
        if key not in seen:
            seen.add(key)
            result.append(candidate)
    return tuple(result)


def read_json_or_legacy(
    primary: Path, legacy: Iterable[Path] = ()
) -> tuple[Any | None, Path | None]:
    """Read ``primary``; only when it is absent, try each legacy path in order.

    Returns ``(payload, loaded_path)``. A present but corrupt primary file raises instead of
    silently reviving an older legacy save.
    """
    target = Path(primary)
    if target.exists():
        with target.open("r", encoding="utf-8") as handle:
            return json.load(handle), target
    for candidate in legacy:
        path = Path(candidate)
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle), path
    return None, None


def write_json_atomic(path: Path, payload: Any, *, indent: int = 4) -> None:
    """Create parent directories and replace ``path`` atomically; never leave partial JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=os.fspath(target.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=indent)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
