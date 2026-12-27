"""Complete bilingual guide, real previews, navigation and live data regressions."""
import math
import os
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import pygame

from bestiary import (Bestiary, ENTRY_KEYS, FILTERS, PAGE_SIZE, TABS, TEMPORARY_KEYS,
                      PERMANENT_KEYS, HERO_UPGRADE_KEYS, ABILITY_KEYS, base_enemy, category,
                      facts, guide_rect, back_rect, filter_rect, filter_button_rect,
                      tab_rect, row_rect, page_rect, name)
from enemies import Enemy, Boss, BOSS_KEYS
from main import Game
from settings import ENEMY_TYPES
from translations import TRANSLATIONS, set_language, t
from ui import word_lines
from wildlife import RESIDENTS


def press(key, **kwargs):
    return pygame.event.Event(pygame.KEYDOWN, key=key, **kwargs)


def click(rect):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)


class BestiaryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        setting_file = patch('settings_manager.SETTINGS_FILE', Path(temp.name)/'settings.json')
        setting_file.start()
        self.addCleanup(setting_file.stop)
        self.addCleanup(set_language, 'ru')
        self.game = Game(42)
        self.game.state = 'menu'
        self.guide = Bestiary()

    def test_every_spawnable_type_is_covered_once_and_translated(self):
        self.assertEqual(set(ENTRY_KEYS), set(ENEMY_TYPES) | set(RESIDENTS) | set(BOSS_KEYS))
        self.assertEqual(len(ENTRY_KEYS), len(set(ENTRY_KEYS)))
        for lang in ('ru', 'en'):
            set_language(lang)
            for key in ENTRY_KEYS:
                e = self.guide.enemy(key)
                self.assertIn('MOB_'+key, TRANSLATIONS[lang])
                desc = 'GUIDE_BEHAVIOR_'+(key if key in BOSS_KEYS else e.archetype)
                self.assertIn(desc, TRANSLATIONS[lang])
                self.assertNotIn('GUIDE_', ' '.join(facts(key, e)))
                if e.home_biome:
                    self.assertIn(t('BIOME_'+e.home_biome), ' '.join(facts(key, e)))
                else:
                    self.assertIn(t('GUIDE_ANY_BIOME'), facts(key, e))

    def test_opening_and_browsing_does_not_start_run_or_change_rng(self):
        g = self.game
        self.assertIsNone(g.bestiary)
        state = random.getstate()
        g.update_menu([click(guide_rect())])
        self.assertEqual(g.state, 'bestiary')
        g.draw_bestiary()
        self.assertEqual(random.getstate(), state)
        self.assertIsNone(g.player)
        g.update_bestiary([press(pygame.K_ESCAPE)])
        self.assertEqual(g.state, 'menu')
        g.update_menu([press(pygame.K_b)])
        g.update_bestiary([click(back_rect())])
        g.update_menu([press(pygame.K_KP8)])
        self.assertEqual(g.state, 'bestiary')
        self.assertEqual(g.selected_hero_index, 0)
        self.assertEqual(g.game_time, 0)

    def test_filters_pages_mouse_wheel_and_boundary_navigation(self):
        b = self.guide
        b.handle([press(pygame.K_PAGEDOWN)])
        self.assertEqual(b.cursor, PAGE_SIZE)
        b.handle([click(row_rect(2))])
        self.assertEqual(b.cursor, PAGE_SIZE+2)
        b.handle([click(page_rect(1))])
        self.assertEqual(b.cursor, 2*PAGE_SIZE+2)
        b.handle([press(pygame.K_END), press(pygame.K_DOWN)])
        self.assertEqual(b.cursor, len(ENTRY_KEYS)-1)
        b.handle([pygame.event.Event(pygame.MOUSEWHEEL, y=1)])
        self.assertEqual(b.cursor, len(ENTRY_KEYS)-2)
        # The enemy filter is one separate button that cycles (click or F).
        self.assertEqual(filter_rect(0), filter_button_rect())
        for group in FILTERS:
            self.assertTrue(all(group == 'all' or category(key) == group for key in b.entries))
            b.handle([click(filter_button_rect())])
            self.assertEqual(b.cursor, 0)
        self.assertEqual(b.filter, 0)
        b.handle([press(pygame.K_f)])
        self.assertEqual(b.filter, 1)
        self.assertEqual(set(b.entries), set(ENEMY_TYPES))
        b.handle([press(pygame.K_f)])
        self.assertEqual(set(b.entries), set(RESIDENTS))
        b.handle([press(pygame.K_f)])
        self.assertEqual(set(b.entries), set(BOSS_KEYS))
        b.handle([press(pygame.K_f)])
        self.assertEqual(b.filter, 0)
        # Tabs replace the old filter row: 1-5 / Tab / click select a tab.
        for i, expected in enumerate((TEMPORARY_KEYS, PERMANENT_KEYS, ABILITY_KEYS, HERO_UPGRADE_KEYS)):
            b.handle([click(tab_rect(i + 1))])
            self.assertEqual((b.tab, b.cursor), (i + 1, 0))
            self.assertEqual(tuple(b.entries), tuple(expected))
        b.handle([press(pygame.K_1)])
        self.assertEqual(b.tab, 0)
        b.handle([press(pygame.K_TAB)])
        self.assertEqual(b.tab, 1)
        b.handle([press(pygame.K_TAB, mod=pygame.KMOD_SHIFT)])
        self.assertEqual(b.tab, 0)
        b.handle([press(pygame.K_KP2)])
        self.assertEqual(b.tab, 1)
        # Filters also work outside the enemies tab.
        before = b.filter
        b.handle([press(pygame.K_f)])
        self.assertNotEqual(b.filter, before)

    def test_stats_follow_actual_game_objects_and_resident_overrides(self):
        for key in ENTRY_KEYS:
            e = self.guide.enemy(key)
            actual = base_enemy(key)
            for attr in ('max_hp', 'damage', 'base_speed', 'shoot_range', 'shot_offsets',
                         'explode_damage', 'explode_radius', 'windup_duration', 'attack_cooldown', 'home_biome'):
                self.assertEqual(getattr(e, attr), getattr(actual, attr), (key, attr))
        with patch.dict(ENEMY_TYPES['zombie'], hp=987, damage=321):
            e = base_enemy('zombie')
            self.assertIn('987', facts('zombie', e)[0])
            self.assertIn('321', facts('zombie', e)[1])
        crab = base_enemy('tide_crab')
        self.assertEqual(crab.damage, RESIDENTS['tide_crab'].traits['damage'])
        bat = base_enemy('echo_bat')
        self.assertEqual(len(bat.shot_offsets), 2)
        self.assertIn('2', ' '.join(facts('echo_bat', bat)))

    def test_every_image_and_detail_page_renders_and_fits_in_both_languages(self):
        ui = self.game.ui
        b = self.guide
        for lang in ('ru', 'en'):
            set_language(lang)
            for index, key in enumerate(ENTRY_KEYS):
                b.filter, b.cursor = 0, index
                b.draw(self.game.screen, ui)
                image = b.image(key)
                self.assertGreater(image.get_bounding_rect().w, 0)
                self.assertIs(b.icon(key), b.icon(key))
                self.assertLessEqual(b.icon(key).get_width(), 40)
                self.assertLess(ui.font_medium.size(name(key))[0], 746)
                e = b.enemy(key)
                desc = t('GUIDE_BEHAVIOR_'+(key if key in BOSS_KEYS else e.archetype))
                self.assertLessEqual(484+24*len(list(word_lines(ui.body, desc, 746))), 628)
                self.assertLessEqual(len(facts(key, e)), 8)
                self.assertLessEqual(593+21*len(list(word_lines(ui.font_small, t('GUIDE_NATIVE_RULE'), 746))), 646)
            self.assertLess(ui.mono.size(t('GUIDE_HINT'))[0], 1140)
            self.assertLess(ui.font_small.size(t('GUIDE_BASE_NOTE'))[0], 1140)

    def test_new_tabs_cover_temporary_permanent_abilities_and_hero_upgrades(self):
        from consumables import TONICS
        from heroes import HEROES
        from upgrades import create_all_upgrades
        ui = self.game.ui
        b = self.guide
        all_upgrades = {u.upgrade_id: u for u in create_all_upgrades()}
        # Tabs partition the real game data exactly once.
        self.assertEqual(set(PERMANENT_KEYS) | set(HERO_UPGRADE_KEYS), set(all_upgrades))
        self.assertFalse(set(PERMANENT_KEYS) & set(HERO_UPGRADE_KEYS))
        self.assertTrue(all(all_upgrades[k].category == 'hero' for k in HERO_UPGRADE_KEYS))
        self.assertTrue(all(all_upgrades[k].category != 'hero' for k in PERMANENT_KEYS))
        self.assertEqual(set(ABILITY_KEYS), set(HEROES))
        self.assertTrue(set(TONICS) <= set(TEMPORARY_KEYS))
        for hero_id, hero in HEROES.items():
            exclusive = {u.upgrade_id for u in all_upgrades.values()
                         if u.hero_id == hero_id}
            self.assertEqual(set(hero['hero_upgrades']), exclusive)
            self.assertEqual(len(exclusive), 5)
        for lang in ('ru', 'en'):
            set_language(lang)
            for upgrade in all_upgrades.values():
                if upgrade.category != 'hero':
                    continue
                self.assertIn(f'upgrade_{upgrade.upgrade_id}_name', TRANSLATIONS[lang])
                self.assertIn(f'upgrade_{upgrade.upgrade_id}_desc', TRANSLATIONS[lang])
            for tab in TABS:
                self.assertNotEqual(t('GUIDE_TAB_' + tab), 'GUIDE_TAB_' + tab)
            for index, tab in enumerate(TABS):
                b.tab, b.filter = index, 0
                for cursor, key in enumerate(b.entries):
                    b.cursor = cursor
                    b.draw(self.game.screen, ui)
                    self.assertNotIn('GUIDE_', b.entry_name(key))
                    self.assertNotIn('GUIDE_', b.entry_subtitle(key))
                    self.assertNotIn('GUIDE_', b.entry_description(key))
                    self.assertNotIn('GUIDE_', ' '.join(b.entry_facts(key)))
                    self.assertLessEqual(len(b.entry_facts(key)), 8)
                    self.assertLessEqual(b.entry_icon(key).get_width(), 40)
                    self.assertGreater(b.entry_preview(key).get_bounding_rect().w, 0)
                    desc = b.entry_description(key)
                    self.assertLessEqual(484 + 24 * len(list(word_lines(ui.body, desc, 746))), 628)
                    self.assertLess(ui.font_medium.size(b.entry_name(key))[0], 1200)
            self.assertLess(ui.mono.size(t('GUIDE_HINT'))[0], 1140)

    def test_temporary_entries_render_exact_in_game_pickup_sprites(self):
        from consumables import TONICS
        from items import DroppedItem
        from settings import BLUE, RED, YELLOW

        b = self.guide
        b.tab = TABS.index('temporary')
        rng_before = random.getstate()

        for key in TEMPORARY_KEYS:
            with self.subTest(key=key):
                icon = b.entry_icon(key)
                self.assertIs(icon, b.entry_icon(key))
                self.assertEqual(icon.get_size(), (40, 40))
                self.assertGreater(icon.get_bounding_rect().w, 0)

                preview_0 = b.entry_preview(key, seconds=0.0)
                preview_1 = b.entry_preview(key, seconds=0.5)
                self.assertEqual(preview_0.get_size(), (192, 192))
                # Live bobbing animation moves the sprite between t=0 and t=0.5.
                self.assertNotEqual(
                    pygame.image.tobytes(preview_0, 'RGBA'),
                    pygame.image.tobytes(preview_1, 'RGBA'),
                )

                # Preview must match a live DroppedItem rendered at the same scale.
                expected = pygame.Surface((192, 192), pygame.SRCALPHA)
                item = DroppedItem(96, 96, key)
                item.y = 96.0 + (12.0 if key == 'bomb' else 4.0 if key == 'magnet' else 0.0)
                item.anim_timer = 0.0
                item.draw(expected, b.camera, scale=4.0)
                self.assertEqual(
                    pygame.image.tobytes(preview_0, 'RGBA'),
                    pygame.image.tobytes(expected, 'RGBA'),
                )

                if key in TONICS:
                    # Tonics render the dark (27, 29, 44) disc with colored ring & emoji.
                    self.assertEqual(preview_0.get_at((96, 48))[:3], TONICS[key].color)

        # Classic pickups show their distinct in-game details (magnet prongs, bomb spark).
        magnet = b.entry_preview('magnet', seconds=0.0)
        magnet_colors = {
            magnet.get_at((x, y))[:3]
            for x in range(60, 136, 4)
            for y in range(96, 130, 4)
            if magnet.get_at((x, y))[3] > 0
        }
        self.assertIn(RED, magnet_colors)
        self.assertIn(BLUE, magnet_colors)

        bomb_spark = b.entry_preview('bomb', seconds=1 / 8)
        self.assertEqual(bomb_spark.get_at((96 + 24, 108 - 48 + round(math.sin(3 / 8) * 12)))[:3], YELLOW)
        self.assertEqual(random.getstate(), rng_before)

    def test_lobby_button_click_is_mapped_at_1440_by_900(self):
        g = self.game
        g.settings_manager.settings['resolution'] = (1440, 900)
        g.display.apply()
        rect = g.display.viewport
        x, y = guide_rect().center
        physical = rect.x+x*rect.w/1280, rect.y+y*rect.h/720
        events = g.prepare_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=physical)])
        g.update_menu(events)
        self.assertEqual(g.state, 'bestiary')
