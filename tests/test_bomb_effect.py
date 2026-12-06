"""Bomb pickup visuals remain independent of combat and user preferences."""
import math
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame

from camera import Camera
from enemies import Boss, Enemy
from main import Game
from particles import BombExplosion, BombSmoke, ParticleManager


class BombEffectTests(unittest.TestCase):
    def setUp(self):
        self.game = Game()
        self.game.start_new_game()
        self.game.camera.update(self.game.player.x, self.game.player.y)

    def test_pickup_keeps_combat_rules_and_creates_effect(self):
        game = self.game
        x, y = game.player.x, game.player.y
        near = Enemy(x + 20, y, 'ghoul')
        far = Enemy(x + 5000, y, 'ghoul')
        boss = Boss(x + 40, y)
        game.enemies = [near, far, boss]
        hp = boss.hp
        game.apply_item_effect('bomb')
        self.assertFalse(near.alive)
        self.assertTrue(far.alive)
        self.assertTrue(boss.alive)
        self.assertAlmostEqual(boss.hp, hp - boss.max_hp * .1)
        self.assertEqual(game.player.enemies_killed, 1)
        self.assertEqual(len(game.xp_orbs), 1)
        effect, = game.particle_manager.bomb_explosions
        self.assertEqual((effect.x, effect.y), (x, y))
        self.assertGreater(game.camera.shake_timer, 0)
        self.assertGreater(game.camera.flash_timer, 0)

    def test_effect_draws_moves_with_camera_and_expires(self):
        pm = ParticleManager()
        camera = Camera(400, 300)
        pm.spawn_bomb_explosion(100, 100, camera)
        effect = pm.bomb_explosions[0]
        self.assertGreater(effect.radius, math.hypot(300, 200))
        pm.update(.12)
        surface = pygame.Surface((400, 300))
        effect.draw(surface, camera)
        self.assertNotEqual(surface.get_at((100, 100))[:3], (0, 0, 0))
        camera.offset_x = 50
        shifted = pygame.Surface((400, 300))
        effect.draw(shifted, camera)
        self.assertEqual(surface.get_at((100, 100)), shifted.get_at((50, 100)))
        pm.update(BombExplosion.duration)
        self.assertFalse(pm.bomb_explosions)

    def test_effect_is_bounded_and_respects_preferences(self):
        game = self.game
        pm = game.particle_manager
        for _ in range(5):
            game.apply_item_effect('bomb')
        self.assertEqual(len(pm.bomb_explosions), 3)
        self.assertEqual(len(pm.bomb_smoke), 3)
        game.settings_manager.settings.update(particle_density=0, screen_flashes=False,
                                               screen_shake=False)
        game.apply_runtime_settings()
        self.assertFalse(pm.bomb_explosions)
        self.assertFalse(pm.bomb_smoke)
        game.camera.flash_timer = 0
        game.apply_item_effect('bomb')
        self.assertFalse(pm.bomb_explosions)
        self.assertFalse(pm.particles)
        self.assertEqual(game.camera.flash_timer, 0)
        self.assertEqual(game.camera.shake_timer, 0)

    def test_density_and_budget_change_live_render_detail(self):
        pm = self.game.particle_manager
        pm.spawn_bomb_explosion(self.game.player.x, self.game.player.y, self.game.camera)
        pm.update(.12)
        surface = pygame.Surface((1280, 720))
        effect = pm.bomb_explosions[0]
        actual_draw_line = pygame.draw.line

        def rendered_rays(density, budget):
            self.game.settings_manager.settings.update(particle_density=density,
                                                       particle_budget=budget)
            self.game.apply_runtime_settings()
            with patch('pygame.draw.line', wraps=actual_draw_line) as draw_line:
                pm.draw(surface, self.game.camera, None, None)
            return draw_line.call_count

        self.assertEqual(rendered_rays(.5, 2400), effect.detail_counts(.5, 2400)[1])
        low = rendered_rays(1, 300)
        medium = rendered_rays(1, 1200)
        high = rendered_rays(3, 2400)
        self.assertLess(low, medium)
        self.assertLess(medium, high)
        self.assertEqual(high, 36)
        self.assertIs(pm.bomb_explosions[0], effect)  # no respawn on settings change

    def test_flash_and_shake_switches_are_independent(self):
        game = self.game
        game.settings_manager.settings.update(particle_density=2, screen_flashes=False,
                                              screen_shake=True)
        game.apply_runtime_settings()
        game.apply_item_effect('bomb')
        self.assertEqual(game.camera.flash_timer, 0)
        self.assertGreater(game.camera.shake_timer, 0)
        self.assertTrue(game.particle_manager.bomb_explosions)
        game.settings_manager.settings.update(screen_flashes=True, screen_shake=False)
        game.apply_runtime_settings()
        game.apply_item_effect('bomb')
        self.assertGreater(game.camera.flash_timer, 0)
        self.assertEqual(game.camera.shake_timer, 0)
        game.settings_manager.settings['screen_flashes'] = False
        game.apply_runtime_settings()
        self.assertEqual(game.camera.flash_timer, 0)
        self.assertEqual(game.camera.flash_alpha, 0)

    def test_smoke_lingers_fades_and_is_world_anchored(self):
        pm = ParticleManager()
        camera = Camera(440, 360)
        pm.spawn_bomb_explosion(220, 180, camera)
        smoke, = pm.bomb_smoke
        pm.update(2.0)
        self.assertFalse(pm.bomb_explosions)
        self.assertEqual(pm.bomb_smoke, [smoke])
        first = pygame.Surface((440, 360))
        first.fill((120, 120, 120))
        smoke.draw(first, camera)
        self.assertNotEqual(first.get_at((220, 180))[:3], (120, 120, 120))
        camera.offset_x = 25
        shifted = pygame.Surface((440, 360))
        shifted.fill((120, 120, 120))
        smoke.draw(shifted, camera)
        self.assertEqual(first.get_at((220, 180)), shifted.get_at((195, 180)))
        pm.update(3.0)
        self.assertTrue(pm.bomb_smoke)  # still visible five seconds after detonation
        pm.update(BombSmoke.duration)
        self.assertFalse(pm.bomb_smoke)

    def test_smoke_detail_and_offscreen_culling(self):
        smoke = BombSmoke(220, 180)
        smoke.update(1)
        surface = pygame.Surface((440, 360))
        camera = Camera(440, 360)
        actual_draw_circle = pygame.draw.circle
        def circles(density, budget):
            with patch('pygame.draw.circle', wraps=actual_draw_circle) as draw_circle:
                smoke.draw(surface, camera, density, budget)
            return draw_circle.call_count
        self.assertLess(circles(.5, 300), circles(2, 1200))
        self.assertLess(circles(2, 1200), circles(3, 2400))
        self.assertEqual(circles(0, 2400), 0)
        camera.offset_x = 2000
        self.assertEqual(circles(2, 2400), 0)

    def test_effect_survives_full_particle_budget(self):
        pm = self.game.particle_manager
        pm.budget = 0
        self.game.apply_item_effect('bomb')
        self.assertFalse(pm.particles)
        self.assertEqual(len(pm.bomb_explosions), 1)


if __name__ == '__main__':
    unittest.main()
