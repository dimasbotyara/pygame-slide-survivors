# settings_manager.py — Validated settings in the per-user OS configuration directory.

from pathlib import Path

from app_paths import (
    config_file,
    legacy_candidates,
    legacy_source_file,
    read_json_or_legacy,
    write_json_atomic,
)
from preferences import BINDINGS, DEFAULTS, valid_value
from translations import set_language

DEFAULT_SETTINGS_FILE = config_file("settings.json")
SETTINGS_FILE = DEFAULT_SETTINGS_FILE
DEFAULT_LEGACY_SETTINGS_FILES = (legacy_source_file("settings.json"),)
LEGACY_SETTINGS_FILES = DEFAULT_LEGACY_SETTINGS_FILES

DEFAULT_SETTINGS = DEFAULTS


def _legacy_files(target=None):
    target = SETTINGS_FILE if target is None else target
    return legacy_candidates(
        Path(target),
        DEFAULT_SETTINGS_FILE,
        LEGACY_SETTINGS_FILES,
        DEFAULT_LEGACY_SETTINGS_FILES,
    )


def managed_files():
    """Files owned by settings storage, including applicable pre-migration files."""
    return (Path(SETTINGS_FILE), *_legacy_files())


class SettingsManager:
    def __init__(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        target = Path(SETTINGS_FILE)
        loaded_from_legacy = False
        found_file = False
        try:
            data, source = read_json_or_legacy(target, _legacy_files(target))
            if source is not None:
                found_file = True
                loaded_from_legacy = source != target
            if isinstance(data, dict):
                self.settings.update({
                    key: tuple(value) if key == "resolution" else value
                    for key, value in data.items()
                    if valid_value(key, value)
                })
        except (OSError, ValueError, TypeError) as exc:
            print(f"Error loading settings: {exc}")

        if not found_file:
            self.settings["first_launch"] = True

        # Reject duplicate or malformed key maps rather than trapping a player.
        keys = [self.settings[key] for key in BINDINGS]
        if len(set(keys)) != len(keys):
            self.settings.update(BINDINGS)
        set_language(self.settings.get("language", "ru"))

        if loaded_from_legacy:
            # Keep the old file as a backup; managed_files() also removes it on an in-game reset.
            self.save()

    def save(self):
        try:
            write_json_atomic(Path(SETTINGS_FILE), self.settings, indent=4)
            return True
        except (OSError, TypeError, ValueError) as exc:
            print(f"Error saving settings: {exc}")
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        if key == "language":
            set_language(value)
        self.save()
