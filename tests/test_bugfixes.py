"""Regression tests for gameplay, rendering, upgrade, and trainer bug fixes."""
import json
import math
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

import pygame

import achievements
import cheat_launcher
from camera import Camera
from enemies import Boss, Enemy, EnemyProjectile
from heroes import HEROES, HERO_KEYS
from items import DroppedItem, XPOrb
from main import Game
from particles import DamageNumber, GameMessage
from player import Player
from settings import (
    FIST_BASE_DAMAGE, FIST_BASE_RANGE, HEAL_AMOUNT, RED,
    SHOCKWAVE_DAMAGE_MULTIPLIER, SLIDE_COOLDOWN, SLIDE_INITIAL_SPEED_MULTIPLIER,
    XP_ORB_MAX_SPEED,
)
from translations import set_language, t
from typography import TextFont, face

ROOT = Path(__file__).resolve().parents[1]


class BugfixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(set_language, 'ru')
        base = Path(self.tmp.name)
        for target, name in (
            ('settings_manager.SETTINGS_FILE', 'settings.json'),
            ('achievements.ACHIEVEMENTS_FILE', 'achievements.json'),
            ('highscores.HIGHSCORES_FILE', 'highscores.json'),
        ):
            patcher = patch(target, base / name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.game = Game(world_seed=42)
        self.game.start_new_game()

    def test_hero_base_stats_and_multipliers_persist_across_updates(self):
        keys = defaultdict(bool)
        camera = Camera(1280, 720)
        for hero_id in HERO_KEYS:
            h = HEROES[hero_id]
            p = Player(0, 0, hero_id=hero_id)
            with self.subTest(hero=hero_id):
                self.assertEqual(p.max_hp, h['base_hp'])
                self.assertEqual(p.hp, h['base_hp'])
                self.assertEqual(p.slide_max_charges, h['slide_charges'])
                self.assertEqual(p.slide_charges, h['slide_charges'])
                # Updating on frame 1 must not clobber hero base HP or speed.
                p.update(0.016, keys, (640, 360), camera)
                self.assertEqual(p.max_hp, h['base_hp'])
                self.assertEqual(p.hp, h['base_hp'])
                self.assertAlmostEqual(p.get_move_speed(), h['base_speed'])
                self.assertAlmostEqual(p.get_fist_damage(), FIST_BASE_DAMAGE * h['fist_damage_mult'])
                self.assertAlmostEqual(
                    p.get_slide_initial_speed(),
                    h['base_speed'] * SLIDE_INITIAL_SPEED_MULTIPLIER * h['slide_speed_mult'],
                )
                self.assertAlmostEqual(
                    p.get_slide_cooldown(),
                    SLIDE_COOLDOWN * h['slide_cooldown_mult'],
                )
                self.assertAlmostEqual(p.get_crit_multiplier(), h['crit_mult'] / 100)
        brawler = Player(0, 0, hero_id='brawler')
        self.assertEqual(brawler.stats['fist_arc_bonus'], 30)

    def test_camera_shake_resets_intensity_and_preserves_stronger_duration(self):
        cam = Camera(1280, 720)
        cam.add_shake(12, 0.3)
        cam.update(0, 0, 0.5)
        self.assertEqual(cam.shake_timer, 0)
        self.assertEqual(cam.shake_intensity, 0)
        cam.add_shake(2, 0.2)
        self.assertEqual(cam.shake_intensity, 2)

        cam.add_shake(10, 0.4)
        cam.add_shake(2, 0.05)
        self.assertEqual(cam.shake_intensity, 10)
        self.assertAlmostEqual(cam.shake_timer, 0.4)

    def test_xp_orb_and_dropped_item_collect_without_overshoot_at_low_fps(self):
        orb = XPOrb(20, 0, 10)
        orb.being_collected = True
        orb.fly_time = 10.0  # hits XP_ORB_MAX_SPEED (1500 px/s -> 50 px/frame at 30 FPS)
        self.assertTrue(orb.update(1 / 30, 0, 0, 50))
        self.assertFalse(orb.alive)
        self.assertEqual(orb.speed, XP_ORB_MAX_SPEED)

        item = DroppedItem(30, 0, 'heal')
        item.pulled = True
        self.assertEqual(item.update(0.05, 0, 0), 'heal')
        self.assertFalse(item.alive)

    def test_ghost_flash_expires_and_shielder_block_uses_short_flash(self):
        ghost = Enemy(100, 0, 'ghost')
        ghost.take_damage(1)
        self.assertGreater(ghost.flash_timer, 0)
        ghost.update(0.2, 0, 0, [ghost])
        self.assertEqual(ghost.flash_timer, 0.0)

        surface = pygame.Surface((200, 200))
        cam = Camera(200, 200)
        cam.offset_x = 0
        cam.offset_y = 0
        ghost.x, ghost.y = 100, 100
        ghost._draw_ghost(surface, 100, 100, ghost.color)
        normal_pixel = surface.get_at((100, 100))[:3]
        self.assertEqual(normal_pixel, (171, 224, 229))

        shielder = Enemy(100, 0, 'shielder')
        shielder.shield_angle = 0.0
        hp_before = shielder.hp
        shielder.take_damage(10, from_angle=0.0)
        self.assertAlmostEqual(hp_before - shielder.hp, 2.0)
        self.assertAlmostEqual(shielder.flash_timer, 0.05)

        hp_before = shielder.hp
        shielder.take_damage(10, from_angle=math.pi)
        self.assertAlmostEqual(hp_before - shielder.hp, 10.0)
        self.assertAlmostEqual(shielder.flash_timer, 0.15)

    def test_damage_number_shadow_fades_with_alpha(self):
        dn = DamageNumber(50, 50, 88)
        dn.lifetime = 0.05  # alpha = int(255 * 0.05 / 0.3) = 42
        cam = Camera(200, 200)
        cam.offset_x = cam.offset_y = 0
        surf = pygame.Surface((200, 200))
        surf.fill((255, 255, 255))
        dn.draw(surf, cam, self.game.ui.font_small, self.game.ui.font)
        # No pixel should be solid black (0, 0, 0) since the shadow alpha is ~42.
        darkest = min(
            surf.get_at((x, y))[0]
            for x in range(45, 90)
            for y in range(45, 85)
        )
        self.assertGreater(darkest, 150)

    def test_ui_apply_theme_sets_tuple_palette_and_game_message_draws(self):
        g = self.game
        g.ui.game = g
        g.ui.apply_theme(0)
        self.assertIsInstance(g.particle_manager.theme_palette, tuple)
        self.assertEqual(len(g.particle_manager.theme_palette), 4)
        msg = GameMessage('Theme check', duration=2.0)
        msg.lifetime = 1.0
        msg.draw(g.screen, g.particle_manager.message_font, palette=g.particle_manager.theme_palette)
        # Dict palette fallback must also not crash.
        msg.draw(g.screen, g.particle_manager.message_font, palette=g.ui.theme_palette)

    def test_minimap_player_arrow_tracks_velocity_and_facing(self):
        g = self.game
        def render_radar():
            g.screen.fill((0, 0, 0))
            g.ui.draw_minimap(g.screen, g.player, [], [], [], False, g.world, 1.0)
            return pygame.image.tobytes(g.screen, 'RGB')

        g.player.velocity_x, g.player.velocity_y = 200.0, 0.0
        right = render_radar()
        g.player.velocity_x, g.player.velocity_y = -200.0, 0.0
        left = render_radar()
        self.assertNotEqual(right, left)

        g.player.velocity_x = g.player.velocity_y = 0.0
        g.player.facing_angle = 0.0
        face_right = render_radar()
        g.player.facing_angle = math.pi
        face_left = render_radar()
        self.assertNotEqual(face_right, face_left)

    def test_comet_wax_icon_renders_emoji_not_tofu(self):
        tf = TextFont('body', 18)
        runs = list(tf.runs('☄'))
        self.assertEqual(runs, [(face('emoji', 18), '☄')])
        comet_bytes = pygame.image.tobytes(tf.render('☄', True, (255, 255, 255)), 'RGBA')
        tofu_bytes = pygame.image.tobytes(face('body', 18).render('\uFFFF', True, (255, 255, 255)), 'RGBA')
        self.assertNotEqual(comet_bytes, tofu_bytes)

    def test_world_chunk_decorations_are_deterministic_across_hash_seeds(self):
        snippet = (
            "import json, sys; sys.path.insert(0, sys.argv[1]); "
            "from world import World; "
            "decos = [(d.x, d.y, d.deco_type, round(d.size, 4)) "
            "for d in World(42).get_decorations_for_chunk(2, -3)]; "
            "print(json.dumps(decos))"
        )
        outputs = []
        for seed in ('1', '2'):
            env = os.environ.copy()
            env['PYTHONHASHSEED'] = seed
            proc = subprocess.run(
                [sys.executable, '-c', snippet, str(ROOT)],
                env=env, capture_output=True, text=True, check=True, timeout=30,
            )
            outputs.append(json.loads(proc.stdout))
        self.assertEqual(outputs[0], outputs[1])
        self.assertGreaterEqual(len(outputs[0]), 28)

    def test_stop_slide_shockwave_uses_pre_stop_speed_and_hits_enemy_once(self):
        g = self.game
        p = g.player
        p.stats['slide_shockwave'] = 1
        p.slide_current_speed = 0.0
        zero_speed_dmg = p.get_slide_knockback_damage() * SHOCKWAVE_DAMAGE_MULTIPLIER

        p.start_slide()
        self.assertTrue(p.is_slide_knockback_active())
        p.stop_slide()
        self.assertEqual(len(p.shockwaves), 1)
        self.assertGreater(p.shockwaves[0][4], zero_speed_dmg)

        enemy = Enemy(40, 0, 'tank')
        enemy.max_hp = enemy.hp = 5000
        g.enemies = [enemy]
        hits = 0
        for _ in range(30):
            hp_before = enemy.hp
            g.check_shockwave_damage()
            if enemy.hp < hp_before:
                hits += 1
            p.update(0.016, defaultdict(bool), (640, 360), g.camera)
        self.assertEqual(hits, 1)
        self.assertFalse(p.shockwaves)
        self.assertFalse(p.shockwave_hits)

    def test_frost_aura_and_time_warp_slow_enemy_movement(self):
        def travel_distance(aura_slow=0, time_warp=0):
            g = Game(world_seed=42)
            g.start_new_game()
            g.player.stats['aura_slow'] = aura_slow
            g.player.stats['time_warp'] = time_warp
            enemy = Enemy(80, 0, 'zombie')
            g.enemies = [enemy]
            start_x = enemy.x
            for _ in range(10):
                g.apply_aura_slow(0.016)
                g.update_enemies(0.016)
            return start_x - enemy.x

        baseline = travel_distance()
        frost = travel_distance(aura_slow=50)
        warp = travel_distance(time_warp=1)
        self.assertGreater(baseline, 0)
        self.assertAlmostEqual(frost, baseline * 0.5, places=3)
        self.assertAlmostEqual(warp, baseline * 0.75, places=3)

    def test_previously_unwired_general_upgrades_work(self):
        g = self.game
        p = g.player

        # 1. Giant growth adds +40 Max HP and +20% punch range per level
        base_hp = p.get_max_hp()
        base_range = p.get_fist_range()
        p.stats['giant_growth'] = 2
        self.assertEqual(p.get_max_hp(), base_hp + 80)
        self.assertAlmostEqual(p.get_fist_range(), base_range * 1.4)
        p.stats['giant_growth'] = 0

        # 2. Orbital blades damage enemies on contact and respect cooldown
        p.stats['orbital_blade_count'] = 1
        p.orbital_blades_angle = 0.0
        orbit_r = p.size + 28
        target = Enemy(orbit_r, 0, 'tank')
        target.max_hp = target.hp = 500
        g.enemies = [target]
        g.check_orbital_blades()
        self.assertLess(target.hp, 500)
        hp_after_first = target.hp
        g.check_orbital_blades()
        self.assertEqual(target.hp, hp_after_first)

        # 3. Executioner executes low-HP non-bosses, never bosses
        p.stats['executioner_chance'] = 15
        mob = Enemy(200, 0, 'tank')
        mob.max_hp = 100
        mob.hp = 14
        g.deal_damage_to_enemy(mob, 1, can_crit=False)
        self.assertFalse(mob.alive)

        boss = Boss(300, 0)
        boss.max_hp = 1000
        boss.hp = 50
        g.deal_damage_to_enemy(boss, 1, can_crit=False)
        self.assertTrue(boss.alive)
        p.stats['executioner_chance'] = 0

        # 4. Double impact repeats fist strikes
        p.stats['double_impact_chance'] = 100
        p.stats['crit_chance'] = 0
        dummy = Enemy(40, 0, 'tank')
        dummy.max_hp = dummy.hp = 1000
        g.enemies = [dummy]
        p.update_fist_attack(0.016)
        single = p.get_fist_attack_area()['damage']
        g.check_fist_attacks()
        self.assertAlmostEqual(1000 - dummy.hp, single * 2, places=3)

        # 5. Gold fever heals every 50 kills
        p.stats['heal_on_kills'] = 15
        p.hp = 40
        p.enemies_killed = 49
        g.on_enemy_killed(Enemy(0, 0, 'ghoul'))
        self.assertEqual(p.hp, 55)

        # 6. Shield wall absorbs hit, grants i-frames, and tracks break
        p.stats['shield_max'] = 30
        p.shield_hp = 30
        p.hp = 50
        p.invincible_timer = 0
        p.take_damage(10)
        self.assertEqual(p.hp, 50)
        self.assertEqual(p.shield_hp, 20)
        self.assertGreater(p.invincible_timer, 0)
        self.assertTrue(p.shield_absorbed)
        self.assertFalse(p.shield_broken)
        # Immediate second hit during i-frames must not drain shield
        p.take_damage(10)
        self.assertEqual(p.shield_hp, 20)

    def test_heal_item_does_not_double_apply_heal_effectiveness(self):
        g = self.game
        g.player.stats['max_hp'] = 100
        g.player.max_hp = g.player.get_max_hp()
        g.player.stats['heal_effectiveness'] = 100  # 2x healing
        g.player.hp = 10
        g.apply_item_effect('heal')
        self.assertAlmostEqual(g.player.hp, 10 + HEAL_AMOUNT * 2)

    def test_bomb_killing_boss_triggers_on_enemy_killed(self):
        g = self.game
        boss = Boss(40, 0)
        boss.hp = boss.max_hp * 0.05
        g.enemies = [boss]
        g.apply_item_effect('bomb')
        self.assertFalse(boss.alive)
        self.assertEqual(g.bosses_killed_run, 1)
        self.assertEqual(g.player.enemies_killed, 1)
        self.assertEqual(len(g.xp_orbs), 1)

    def test_boss_spawn_english_and_phase_2_notifications(self):
        g = self.game
        set_language('en')
        g.spawner.boss_timer = 999
        g.camera.shake_timer = 0
        g.particle_manager.messages.clear()
        with patch.object(g.achievement_manager, 'save'):
            g.update_playing(0.016, [])
        boss_msgs = [m for m in g.particle_manager.messages if m.text == t('MSG_BOSS_SPAWNED')]
        self.assertEqual(len(boss_msgs), 1)
        self.assertEqual(boss_msgs[0].color, RED)
        self.assertGreater(g.camera.shake_timer, 0)

        boss = g.active_bosses[0]
        boss.hp = boss.max_hp * 0.4
        g.particle_manager.messages.clear()
        g.update_enemies(0.016)
        self.assertTrue(any(m.text == t('BOSS_PHASE_2') for m in g.particle_manager.messages))

    def test_invincible_player_gets_no_fake_damage_numbers_or_shake(self):
        g = self.game
        g.player.invincible_timer = 1.0
        g.camera.shake_timer = 0
        g.particle_manager.damage_numbers.clear()

        g.enemy_projectiles = [EnemyProjectile(0, 0, 1, 0, 100, 25)]
        g.update_enemy_projectiles(0.016)
        self.assertFalse(g.particle_manager.damage_numbers)
        self.assertEqual(g.camera.shake_timer, 0)

        exploder = Enemy(5, 0, 'exploder')
        g.handle_explosion(exploder)
        self.assertFalse(g.particle_manager.damage_numbers)

    def test_wasd_navigation_in_upgrading_and_game_over(self):
        g = self.game
        g.upgrade_manager.generate_choices(3, 0, hero_id='slider')
        g.upgrade_manager.selected_index = 0
        g.update_upgrading([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d)])
        self.assertEqual(g.upgrade_manager.selected_index, 1)
        g.update_upgrading([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a)])
        self.assertEqual(g.upgrade_manager.selected_index, 0)

        g.game_over_selection = 0
        g.update_game_over([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s)])
        self.assertEqual(g.game_over_selection, 1)
        g.update_game_over([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w)])
        self.assertEqual(g.game_over_selection, 0)

    def test_cheat_launcher_hooks_scroll_clamp_and_achievement_reset(self):
        g = self.game
        tr = cheat_launcher.Trainer(g)
        cheat_launcher._TRAINER = tr
        self.addCleanup(setattr, cheat_launcher, '_TRAINER', None)

        # Verify patched hooks accept arena and magnetize_xp kwargs
        with patch.dict(cheat_launcher._ORIG, {
            'EnemySpawner.update': g.spawner.__class__.update,
            'Game.deal_damage_to_enemy': g.__class__.deal_damage_to_enemy,
        }):
            cheat_launcher._s_update(g.spawner, 0.016, 0, 0, g.enemies, [], arena=(0, 0, 1200))
            mob = Enemy(50, 0, 'ghoul')
            g.enemies = [mob]
            cheat_launcher._g_deal_damage(g, mob, 1000, magnetize_xp=True)
            self.assertFalse(mob.alive)
            self.assertTrue(g.xp_orbs and g.xp_orbs[-1].being_collected)

        # Reset achievements must store a dict (not a set) and keep is_unlocked working
        g.achievement_manager.unlock('first_kill')
        tr.act_reset_achievements()
        self.assertIsInstance(g.achievement_manager.unlocked, dict)
        self.assertFalse(g.achievement_manager.is_unlocked('first_kill'))
        self.assertFalse(achievements.AchievementManager().is_unlocked('first_kill'))

        # Scrolling down past the end must clamp and render cleanly
        tr.visible = True
        for _ in range(100):
            tr._on_mouse(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=5, pos=(50, 50)))
        tr._draw_menu(g.screen)

        # Switching hero updates hero_data and base stats
        tr.act_switch_hero('brawler')
        self.assertEqual(g.player.hero_id, 'brawler')
        self.assertEqual(g.player.hero_data, HEROES['brawler'])
        self.assertEqual(g.player.get_max_hp(), HEROES['brawler']['base_hp'])

    def test_dead_player_stays_dead_despite_passive_regen(self):
        # A killing blow floors hp to 0. Passive regen (1 HP/s base) must not
        # resurrect the player, otherwise the end-of-frame death check can be
        # skipped (e.g. pausing on the very frame of death) and the run never
        # finishes.
        p = self.game.player
        p.take_damage(p.hp + p.shield_hp + 10**6)
        self.assertEqual(p.hp, 0)
        self.assertFalse(p.is_alive())

        p.update(1.0, pygame.key.get_pressed(), (0, 0), self.game.camera)
        self.assertEqual(p.hp, 0)
        self.assertFalse(p.is_alive())

        # A full frame after death must still finish the run.
        self.game.update_playing(1 / 60, [])
        self.assertEqual(self.game.state, 'game_over')


if __name__ == '__main__':
    unittest.main()
