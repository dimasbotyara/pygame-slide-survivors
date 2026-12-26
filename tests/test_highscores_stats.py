"""Statistics-menu regressions: maximum combo storage, summary and rendering."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame

import highscores
from highscores import (
    add_highscore, calculate_score, highscore_combo, load_highscores, summarize_scores,
)
from main import Game
from translations import TRANSLATIONS, set_language, t
from ui import (
    HIGHSCORE_COLUMNS_X, HIGHSCORES_PANEL_RECT, highscore_row_rect, highscore_summary_rect,
)


class HighscoreStatsTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'scores.json'
        patcher = patch.object(highscores, 'HIGHSCORES_FILE', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(set_language, 'ru')

    def test_add_highscore_stores_max_combo_and_bonus(self):
        self.assertEqual(add_highscore(90, 3, 10, max_combo=42), 0)
        scores = load_highscores()
        self.assertEqual(len(scores), 1)
        self.assertEqual(scores[0]['combo'], 42)
        self.assertEqual(scores[0]['max_combo'], 42)
        # 90*10 + 3*100 + 10*5 + 42*2
        self.assertEqual(scores[0]['score'], 1334)

    def test_combo_keyword_alias_and_defaults_keep_old_callers_working(self):
        add_highscore(10, 1, 2)
        add_highscore(20, 1, 2, combo=7)
        scores = load_highscores()
        by_combo = {entry['combo'] for entry in scores}
        self.assertEqual(by_combo, {0, 7})
        self.assertEqual(calculate_score(10, 1, 2), 210)

    def test_invalid_combo_values_are_sanitised(self):
        add_highscore(10, 1, 2, max_combo=-5)
        add_highscore(20, 1, 2, max_combo='x25')
        add_highscore(30, 1, 2, max_combo=True)
        self.assertEqual([entry['combo'] for entry in load_highscores()], [0, 0, 0])

    def test_legacy_entry_without_combo_loads_and_shows_as_unknown(self):
        self.path.write_text(json.dumps([
            {'time': 30, 'level': 2, 'kills': 4, 'score': 520},
            {'time': 90, 'level': 5, 'kills': 9, 'score': 900, 'max_combo': 31},
        ]), encoding='utf-8')
        scores = load_highscores()
        self.assertIsNone(highscore_combo(scores[0]))
        self.assertIsNone(scores[0]['combo'])
        self.assertEqual(highscore_combo(scores[1]), 31)

        summary = summarize_scores(scores)
        self.assertEqual(summary['runs'], 2)
        self.assertTrue(summary['missing_combo'])
        self.assertTrue(summary['has_combo'])
        self.assertEqual(summary['best_combo'], 31)
        self.assertEqual(summary['best_time'], 90)
        self.assertEqual(summary['best_level'], 5)
        self.assertEqual(summary['total_kills'], 13)

    def test_summary_of_empty_leaderboard(self):
        summary = summarize_scores([])
        self.assertEqual(
            (summary['runs'], summary['best_combo'], summary['has_combo'],
             summary['missing_combo'], summary['total_kills']),
            (0, 0, False, False, 0),
        )

    def test_combo_translations_exist_in_both_languages(self):
        for strings in TRANSLATIONS.values():
            for key in ('HS_COMBO', 'HS_SUBTITLE', 'HS_BEST_TIME', 'HS_BEST_LEVEL',
                        'HS_TOTAL_KILLS', 'HS_LEGACY_COMBO_NOTE', 'HS_NO_SCORES_HINT'):
                self.assertIn(key, strings)
        for lang in ('ru', 'en'):
            set_language(lang)
            self.assertNotEqual(t('HS_COMBO'), 'HS_COMBO')
        set_language('ru')
        self.assertEqual(t('HS_COMBO'), 'Макс. комбо')

    def test_statistics_layout_fits_the_canvas(self):
        self.assertEqual(len(HIGHSCORE_COLUMNS_X), 6)
        self.assertTrue(all(HIGHSCORES_PANEL_RECT.x < x < HIGHSCORES_PANEL_RECT.right
                            for x in HIGHSCORE_COLUMNS_X))
        self.assertLessEqual(highscore_row_rect(9).bottom, HIGHSCORES_PANEL_RECT.bottom)
        self.assertLessEqual(highscore_summary_rect(3).right, HIGHSCORES_PANEL_RECT.right)
        self.assertLess(highscore_summary_rect(0).bottom, 720)

    def test_statistics_screen_renders_combo_in_both_languages(self):
        add_highscore(90, 3, 10, max_combo=42)
        add_highscore(30, 2, 4)  # a much weaker run, ranked second
        with patch('settings_manager.SETTINGS_FILE',
                   Path(self.folder.name) / 'settings.json'):
            game = Game()
            try:
                for lang in ('ru', 'en'):
                    set_language(lang)
                    game.state = 'highscores'
                    game.draw_highscores()
            finally:
                pygame.display.quit()

    def test_finish_run_records_player_max_combo(self):
        settings_path = Path(self.folder.name) / 'settings.json'
        with patch('settings_manager.SETTINGS_FILE', settings_path):
            game = Game()
            game.start_new_game()
            game.state = 'playing'
            game.game_time = 52
            game.player.enemies_killed = 8
            game.player.combo_count = 3
            game.player.combo_max_reached = 17
            game.finish_run(surrendered=True)
            try:
                scores = load_highscores()
                self.assertEqual(len(scores), 1)
                self.assertEqual(scores[0]['combo'], 17)
                self.assertEqual(scores[0]['max_combo'], 17)
                game.draw_game_over()
            finally:
                pygame.display.quit()


if __name__ == '__main__':
    unittest.main()
