# items.py — Опыт и предметы на земле

import pygame
import math
import random
from settings import *
from consumables import TONICS, TONIC_IDS, tonic_icon


class XPOrb:
    """Сфера опыта"""
    def __init__(self, x, y, xp_amount):
        self.x = float(x)
        self.y = float(y)
        self.xp = xp_amount
        self.size = XP_ORB_SIZE
        self.alive = True
        self.being_collected = False
        self.speed = 0.0
        self.fly_time = 0.0
        self.anim_timer = random.random() * 10

        # Небольшой разброс при появлении
        self.x += random.uniform(-15, 15)
        self.y += random.uniform(-15, 15)

        # Определить размер и цвет по кол-ву опыта
        if xp_amount >= 50:
            self.size = 8
            self.color = ORANGE
            self.glow_color = YELLOW
        elif xp_amount >= 25:
            self.size = 6
            self.color = YELLOW
            self.glow_color = WHITE
        else:
            self.size = XP_ORB_SIZE
            self.color = XP_ORB_COLOR
            self.glow_color = (255, 255, 150)

    def update(self, dt, player_x, player_y, pickup_radius):
        if not self.alive:
            return False

        self.anim_timer += dt

        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)

        # Проверка радиуса сбора
        if dist < pickup_radius:
            self.being_collected = True

        if self.being_collected:
            # Лететь к игроку: чем дольше сфера летит, тем быстрее она летит
            self.fly_time += dt
            self.speed = min(
                XP_ORB_MAX_SPEED,
                XP_ORB_SPEED + XP_ORB_ACCELERATION * self.fly_time
            )
            step = self.speed * dt
            if dist < 15 or step >= dist - 15:
                self.x = player_x
                self.y = player_y
                self.alive = False
                return True  # собрано
            if dist > 0:
                self.x += (dx / dist) * step
                self.y += (dy / dist) * step

        return False

    def draw(self, screen, camera):
        if not self.alive:
            return

        sx, sy = camera.apply(self.x, self.y)
        sx, sy = int(sx), int(sy)

        if getattr(camera, "culling_enabled", True) and (sx < -20 or sx > SCREEN_WIDTH + 20 or sy < -20 or sy > SCREEN_HEIGHT + 20):
            return

        # Пульсация
        pulse = 1.0 + math.sin(self.anim_timer * 5) * 0.2
        draw_size = max(2, int(self.size * pulse))

        # Свечение
        glow_size = draw_size + 2
        pygame.draw.circle(screen, self.glow_color, (sx, sy), glow_size)
        pygame.draw.circle(screen, self.color, (sx, sy), draw_size)


class DroppedItem:
    """Предмет на земле (хилка, магнит, бомба, ускорение)"""
    def __init__(self, x, y, item_type):
        self.x = float(x)
        self.y = float(y)
        self.item_type = item_type
        self.alive = True
        self.pulled = False  # примагничен к игроку (пассивка Спарка)
        self.lifetime = ITEM_LIFETIME
        self.size = ITEM_SIZE
        self.anim_timer = 0.0

        # Цвета и описание
        if item_type in TONICS:
            self.color = TONICS[item_type].color
        elif item_type == "heal":
            self.color = GREEN
            self.secondary_color = WHITE
        elif item_type == "magnet":
            self.color = PURPLE
            self.secondary_color = CYAN
        elif item_type == "bomb":
            self.color = RED
            self.secondary_color = ORANGE
        elif item_type == "speed_boost":
            self.color = CYAN
            self.secondary_color = WHITE

    def update(self, dt, player_x, player_y, pull=False):
        if not self.alive:
            return None

        self.anim_timer += dt
        self.lifetime -= dt

        if self.lifetime <= 0:
            self.alive = False
            return None

        # Проверка подбора
        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)

        # Подтягивание к игроку: примагниченный предмет летит отовсюду,
        # а во время ульта Слайдера подтягивается всё ближнее
        if (self.pulled or (pull and dist < 340)) and dist > 25 and dist > 0:
            pull_speed = 640
            step = min(dist, pull_speed * dt)
            self.x += (dx / dist) * step
            self.y += (dy / dist) * step
            dist -= step

        if dist < 25:
            self.alive = False
            return self.item_type

        return None

    def draw(self, screen, camera, scale=1.0):
        if not self.alive:
            return

        sx, sy = camera.apply(self.x, self.y)
        sx, sy = int(sx), int(sy)

        margin = max(20, int(round(20 * scale)))
        if getattr(camera, "culling_enabled", True) and (sx < -margin or sx > SCREEN_WIDTH + margin or sy < -margin or sy > SCREEN_HEIGHT + margin):
            return

        # Мигание перед исчезновением
        if self.lifetime < 3.0:
            if int(self.anim_timer * 5) % 2 == 0:
                return

        # Подпрыгивание
        bob = math.sin(self.anim_timer * 3) * 3 * scale

        # Рисуем предмет в зависимости от типа
        if self.item_type in TONICS:
            center = sx, int(sy + bob)
            radius = max(1, round(12 * scale))
            border = max(1, round(2 * scale))
            pygame.draw.circle(screen, (27, 29, 44), center, radius)
            pygame.draw.circle(screen, self.color, center, radius, border)
            icon = tonic_icon(self.item_type, max(8, round(16 * scale)))
            screen.blit(icon, icon.get_rect(center=center))
        elif self.item_type == "heal":
            # Крестик
            border = max(1, round(scale))
            vert = (sx - round(3 * scale), int(sy - round(8 * scale) + bob),
                    round(6 * scale), round(16 * scale))
            horiz = (sx - round(8 * scale), int(sy - round(3 * scale) + bob),
                     round(16 * scale), round(6 * scale))
            pygame.draw.rect(screen, self.color, vert)
            pygame.draw.rect(screen, self.color, horiz)
            pygame.draw.rect(screen, self.secondary_color, vert, border)
            pygame.draw.rect(screen, self.secondary_color, horiz, border)

        elif self.item_type == "magnet":
            # U-образный магнит
            r = max(1, round(8 * scale))
            lw = max(1, round(3 * scale))
            cy = int(sy + bob)
            pygame.draw.circle(screen, self.color, (sx, cy), r, lw,
                               draw_top_left=True, draw_top_right=True)
            prong_len = max(1, round(6 * scale))
            pygame.draw.rect(screen, RED, (sx - r, cy, lw, prong_len))
            pygame.draw.rect(screen, BLUE, (sx + r - lw, cy, lw, prong_len))

        elif self.item_type == "bomb":
            # Бомба (круг + фитиль)
            r = max(1, round(8 * scale))
            bw = max(1, round(2 * scale))
            cy = int(sy + bob)
            pygame.draw.circle(screen, self.color, (sx, cy), r)
            pygame.draw.circle(screen, self.secondary_color, (sx, cy), r, bw)
            spark = int(self.anim_timer * 8) % 2
            spark_color = YELLOW if spark else ORANGE
            fuse_start = (sx + round(3 * scale), cy - round(7 * scale))
            fuse_end = (sx + round(6 * scale), cy - round(12 * scale))
            pygame.draw.line(screen, DARK_GRAY, fuse_start, fuse_end, bw)
            pygame.draw.circle(screen, spark_color, fuse_end, max(1, round(3 * scale)))

        elif self.item_type == "speed_boost":
            # Молния
            points = [
                (sx + round(px * scale), int(sy + round(py * scale) + bob))
                for px, py in (
                    (-4, -10),
                    (2, -2),
                    (-1, -2),
                    (4, 10),
                    (-2, 2),
                    (1, 2),
                )
            ]
            pygame.draw.polygon(screen, self.color, points)
            pygame.draw.polygon(screen, self.secondary_color, points, max(1, round(scale * 0.75)))


def roll_drop(player_luck_bonus=0):
    """Определить, что выпадет при убийстве врага"""
    luck_mult = 1.0 + player_luck_bonus / 100

    cumulative = 0

    drops = [
        ("heal", DROP_CHANCE_HEAL * luck_mult),
        ("speed_boost", DROP_CHANCE_SPEED_BOOST * luck_mult),
        ("magnet", DROP_CHANCE_MAGNET * luck_mult),
        ("bomb", DROP_CHANCE_BOMB * luck_mult),
    ]

    tonic_chance = DROP_CHANCE_TONIC * luck_mult
    total = sum(chance for _, chance in drops) + tonic_chance
    # At very high drop bonuses, keep every item reachable, still at most one per kill.
    roll = random.random() * max(1.0, total)
    for item_type, chance in drops:
        cumulative += chance
        if roll < cumulative:
            return item_type

    # One extra pool, not a separate roll for every tonic; old item odds stay intact.
    if roll < cumulative + tonic_chance:
        return random.choice(TONIC_IDS)
    return None
