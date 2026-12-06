"""Focused FPS audit: steady walking and timers, not a whole-combat equivalence test."""
import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
from camera import Camera
from player import Player


class PressedKeys:
    def __getitem__(self, key):
        return key == pygame.K_d


class FPSTimingTests(unittest.TestCase):
    def simulate_walking(self, fps, seconds=1, clamp=False):
        player = Player(0, 0)
        player.ult_cooldown_timer = 5
        camera = Camera(1280, 720)
        for _ in range(fps * seconds):
            dt = 1 / fps
            player.update(min(dt, .05) if clamp else dt, PressedKeys(), (640, 360), camera)
        return player.x, player.ult_cooldown_timer, player.time_alive

    def test_steady_walking_and_timer_are_time_based_above_twenty_fps(self):
        baseline = self.simulate_walking(60, clamp=True)
        for fps in (30, 120, 240):
            for actual, expected in zip(self.simulate_walking(fps, clamp=True), baseline):
                self.assertAlmostEqual(actual, expected, places=5)

    def test_low_fps_clamp_discards_elapsed_time(self):
        normal = self.simulate_walking(60, clamp=True)
        slow = self.simulate_walking(10, clamp=True)
        self.assertAlmostEqual(slow[0], normal[0] / 2)
        self.assertAlmostEqual(slow[2], .5)
        self.assertAlmostEqual(slow[1], 4.5)


if __name__ == '__main__':
    unittest.main()
