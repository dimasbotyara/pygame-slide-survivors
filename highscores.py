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

# Each point of a run's maximum combo adds a small score bonus, so a high
# combo helps in the ranking on top of being shown in the statistics menu.
SCORE_PER_COMBO = 2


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


def _combo_value(value):
    """Return a valid non-negative combo as int, or None for missing/invalid data."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, int(value))


def highscore_combo(entry):
    """Maximum combo recorded for an entry, accepting legacy key spellings.

    Older saves have no combo field at all; those return None (the statistics
    menu shows an em dash) instead of pretending the run's combo was zero.
    """
    if not isinstance(entry, dict):
        return None
    for key in ("combo", "max_combo"):
        if key in entry:
            combo = _combo_value(entry[key])
            if combo is not None:
                return combo
    return None


def _resolve_combo(max_combo=0, combo=None):
    """Resolve the ``combo`` keyword alias and invalid values to a safe int."""
    resolved = _combo_value(combo if combo is not None else max_combo)
    return 0 if resolved is None else resolved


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
            cleaned = dict(entry)
            combo = highscore_combo(entry)
            cleaned["combo"] = combo
            if combo is not None:
                cleaned["max_combo"] = combo
            else:
                cleaned.pop("max_combo", None)
            clean.append(cleaned)
    return clean[:MAX_HIGHSCORES]


def summarize_scores(scores):
    """Aggregate leaderboard entries for the statistics summary cards."""
    entries = [entry for entry in (scores or []) if isinstance(entry, dict)]

    def numbers(key):
        return [
            entry[key]
            for entry in entries
            if isinstance(entry.get(key), (int, float)) and not isinstance(entry.get(key), bool)
        ]

    combos = [combo for entry in entries if (combo := highscore_combo(entry)) is not None]
    return {
        "runs": len(entries),
        "total_kills": int(sum(numbers("kills"))),
        "total_time": sum(numbers("time")),
        "best_time": max(numbers("time"), default=0),
        "best_level": max(numbers("level"), default=0),
        "best_score": max(numbers("score"), default=0),
        "best_combo": max(combos, default=0),
        "has_combo": bool(combos),
        "missing_combo": len(combos) != len(entries),
    }


# Descriptive alias for callers that think in terms of the whole leaderboard.
summarize_highscores = summarize_scores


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


def add_highscore(time_survived, level, enemies_killed, max_combo=0, combo=None):
    """Добавить новый рекорд и вернуть позицию (0-based) или -1.

    ``max_combo`` (alias ``combo``) is the run's maximum kill combo; it is
    stored on the entry and adds a small bonus to the score.
    """
    maximum_combo = _resolve_combo(max_combo, combo)
    scores = load_highscores()

    new_entry = {
        "time": time_survived,
        "level": level,
        "kills": enemies_killed,
        "combo": maximum_combo,
        "max_combo": maximum_combo,
        "score": calculate_score(time_survived, level, enemies_killed, maximum_combo)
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


def calculate_score(time_survived, level, enemies_killed, max_combo=0, combo=None):
    """Подсчитать очки (``max_combo``/``combo`` даёт небольшой бонус за комбо)."""
    time_score = int(time_survived) * 10
    level_score = level * 100
    kill_score = enemies_killed * 5
    combo_score = _resolve_combo(max_combo, combo) * SCORE_PER_COMBO
    return time_score + level_score + kill_score + combo_score


def format_time(seconds):
    """Форматировать время"""
    minutes = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{minutes:02d}:{secs:02d}"
