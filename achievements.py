# achievements.py — Persistent achievement catalogue in the per-user OS data directory.

from pathlib import Path

from app_paths import (
    data_file,
    legacy_candidates,
    legacy_home_dir,
    legacy_source_file,
    read_json_or_legacy,
    write_json_atomic,
)
from translations import t

DEFAULT_ACHIEVEMENTS_FILE = data_file("achievements.json")
ACHIEVEMENTS_FILE = DEFAULT_ACHIEVEMENTS_FILE
DEFAULT_LEGACY_ACHIEVEMENTS_FILES = (
    legacy_source_file("achievements.json"),
    legacy_home_dir() / "achievements.json",
)
LEGACY_ACHIEVEMENTS_FILES = DEFAULT_LEGACY_ACHIEVEMENTS_FILES

# IDs are intentionally stable: saved unlocks survive catalogue additions.
ACHIEVEMENTS_LIST = [
    "first_kill", "kills_10", "kills_50", "kills_100", "kills_500", "kills_1000",
    "slide_10", "slide_master", "slide_250", "slide_1000",
    "combo_25", "combo_50", "combo_100",
    "level_5", "level_10", "level_20",
    "survive_1min", "survive_5min", "survive_10min",
    "ult_used", "ult_10", "ult_25",
    "boss_slayer", "boss_5", "boss_10",
    "slider_path", "brawler_path", "spark_path", "shadow_path",
]


def _legacy_files(target=None):
    target = ACHIEVEMENTS_FILE if target is None else target
    return legacy_candidates(
        Path(target),
        DEFAULT_ACHIEVEMENTS_FILE,
        LEGACY_ACHIEVEMENTS_FILES,
        DEFAULT_LEGACY_ACHIEVEMENTS_FILES,
    )


def managed_files():
    return (Path(ACHIEVEMENTS_FILE), *_legacy_files())


class AchievementManager:
    def __init__(self):
        self.unlocked = {}
        self.load()

    def load(self):
        target = Path(ACHIEVEMENTS_FILE)
        self.unlocked = {}
        loaded_from_legacy = False
        try:
            data, source = read_json_or_legacy(target, _legacy_files(target))
            if isinstance(data, dict):
                self.unlocked = {
                    key: value for key, value in data.items()
                    if isinstance(key, str) and type(value) is bool
                }
                loaded_from_legacy = source is not None and source != target
        except (OSError, ValueError, TypeError) as exc:
            print(f"Error loading achievements: {exc}")

        if loaded_from_legacy:
            self.save()

    def save(self):
        try:
            write_json_atomic(Path(ACHIEVEMENTS_FILE), self.unlocked, indent=4)
            return True
        except (OSError, TypeError, ValueError) as exc:
            print(f"Error saving achievements: {exc}")
            return False

    def is_unlocked(self, ach_id):
        return self.unlocked.get(ach_id, False) is True

    def unlock(self, ach_id, particle_manager=None):
        if ach_id not in ACHIEVEMENTS_LIST or self.is_unlocked(ach_id):
            return False
        self.unlocked[ach_id] = True
        self.save()
        title = t(f"ach_{ach_id}_title")
        if particle_manager:
            particle_manager.add_message(f"🏆 {t('ACH_UNLOCKED')}: {title}", (255, 215, 0))
        return True
