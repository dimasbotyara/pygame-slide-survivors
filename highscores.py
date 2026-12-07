# highscores.py — Cross-platform local leaderboard in the per-user OS data directory.

from pathlib import Path

from app_paths import (
    legacy_candidates,
    legacy_home_dir,
    legacy_source_file,
    read_json_or_legacy,
    write_json_atomic,
)
from settings import HIGHSCORES_FILE as DEFAULT_HIGHSCORES_FILE
from settings import MAX_HIGHSCORES, SAVE_DIR

HIGHSCORES_FILE = DEFAULT_HIGHSCORES_FILE
DEFAULT_LEGACY_HIGHSCORES_FILES = (
    legacy_home_dir() / "highscores.json",
    legacy_source_file("highscores.json"),
)
LEGACY_HIGHSCORES_FILES = DEFAULT_LEGACY_HIGHSCORES_FILES


def _legacy_files(target=None):
    target = HIGHSCORES_FILE if target is None else target
    return legacy_candidates(
        Path(target),
        DEFAULT_HIGHSCORES_FILE,
        LEGACY_HIGHSCORES_FILES,
        DEFAULT_LEGACY_HIGHSCORES_FILES,
    )


def managed_files():
    return (Path(HIGHSCORES_FILE), *_legacy_files())


def ensure_save_dir():
    """Create the parent of the active high-score file (also honours test/custom paths)."""
    try:
        Path(HIGHSCORES_FILE).parent.mkdir(parents=True, exist_ok=True)
        return True
    except OSError as exc:
        print(f"Не удалось создать директорию сохранений: {exc}")
        return False


def _clean_scores(data):
    if not isinstance(data, list):
        return []
    clean = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        if all(
            isinstance(entry.get(key), (int, float)) and not isinstance(entry.get(key), bool)
            for key in ("time", "level", "kills", "score")
        ):
            clean.append(entry)
    return clean[:MAX_HIGHSCORES]


def load_highscores():
    """Load scores, importing the old ~/.slide_survivors file once when needed."""
    target = Path(HIGHSCORES_FILE)
    try:
        data, source = read_json_or_legacy(target, _legacy_files(target))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Ошибка загрузки рекордов: {exc}")
        return []

    scores = _clean_scores(data)
    if source is not None and source != target:
        save_highscores(scores)
    return scores


def save_highscores(scores):
    """Atomically save scores without touching the project or executable directory."""
    try:
        write_json_atomic(
            Path(HIGHSCORES_FILE), list(scores)[:MAX_HIGHSCORES], indent=2
        )
        return True
    except (OSError, TypeError, ValueError) as exc:
        print(f"Ошибка сохранения рекордов: {exc}")
        return False


def add_highscore(time_survived, level, enemies_killed):
    """Добавить новый рекорд и вернуть позицию (0-based) или -1"""
    scores = load_highscores()

    new_entry = {
        "time": time_survived,
        "level": level,
        "kills": enemies_killed,
        "score": calculate_score(time_survived, level, enemies_killed)
    }

    scores.append(new_entry)
    scores.sort(key=lambda x: x["score"], reverse=True)
    scores = scores[:MAX_HIGHSCORES]

    save_highscores(scores)

    # Найти позицию нового рекорда
    for i, s in enumerate(scores):
        if s is new_entry:
            return i

    return -1


def calculate_score(time_survived, level, enemies_killed):
    """Подсчитать очки"""
    time_score = int(time_survived) * 10
    level_score = level * 100
    kill_score = enemies_killed * 5
    return time_score + level_score + kill_score


def format_time(seconds):
    """Форматировать время"""
    minutes = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{minutes:02d}:{secs:02d}"
