# particles.py — Частицы, числа урона, эффекты

import pygame
import random
import math
from settings import *
from typography import TextFont


class Particle:
    """Одна частица"""

    def __init__(self, x, y, vx, vy, color, lifetime=0.5, size=4):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.color = color
        self.max_lifetime = lifetime
        self.lifetime = lifetime
        self.size = size

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt

        # Замедление
        self.vx *= (1.0 - 2.0 * dt)
        self.vy *= (1.0 - 2.0 * dt)

        self.lifetime -= dt

    def draw(self, screen, camera):
        if self.lifetime <= 0:
            return

        sx, sy = camera.apply(self.x, self.y)

        # Прозрачность через размер
        progress = self.lifetime / self.max_lifetime
        current_size = max(1, int(self.size * progress))

        rect = pygame.Rect(
            int(sx - current_size // 2),
            int(sy - current_size // 2),
            current_size, current_size
        )
        pygame.draw.rect(screen, self.color, rect)


class BombExplosion:
    """A short, world-anchored screen-clearing blast (visual only)."""

    duration = 1.15

    def __init__(self, x, y, radius):
        self.x, self.y = float(x), float(y)
        self.radius = radius
        self.lifetime = self.duration
        # Keep the shape stable between frames; drawing must not consume game RNG.
        self.puffs = [(random.uniform(0, math.tau), random.uniform(.35, 1),
                       random.uniform(.7, 1.3)) for _ in range(27)]
        self.rays = [(random.uniform(0, math.tau), random.uniform(.65, 1.0))
                     for _ in range(36)]

    def update(self, dt):
        self.lifetime -= dt

    def detail_counts(self, density, budget):
        """Scale decorative shapes separately from the ordinary particle pool."""
        if density <= 0 or budget <= 0:
            return 0, 0
        detail = min(1.0, budget / 1200) * min(3.0, density) / 2
        return min(len(self.puffs), max(1, round(18 * detail))), min(
            len(self.rays), max(1, round(24 * detail)))

    def draw(self, screen, camera, density=2, budget=2400):
        if self.lifetime <= 0 or density <= 0:
            return
        puff_count, ray_count = self.detail_counts(density, budget)
        age = self.duration - self.lifetime
        sx, sy = camera.apply(self.x, self.y)
        center = (round(sx), round(sy))
        # Allocate at viewport size, not blast size: even an off-screen origin
        # cannot create an enormous temporary surface.
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)

        # Two fast expanding rings make the screen-wide reach of the bomb clear.
        wave = min(1.0, age / .68)
        radius = max(1, round(self.radius * (1 - (1 - wave) ** 2)))
        fade = max(0, 1 - age / .82)
        if fade > 0:
            pygame.draw.circle(overlay, (255, 95, 20, round(80 * fade)), center,
                               radius, max(1, round(22 * fade)))
            pygame.draw.circle(overlay, (255, 224, 150, round(220 * fade)), center,
                               radius, max(1, round(5 * fade)))
            if radius > 28:
                pygame.draw.circle(overlay, (255, 150, 45, round(125 * fade)), center,
                                   max(1, radius - 24), 2)

        # The fireball blooms quickly, then cools into drifting smoke.
        bloom = min(1, age / .16)
        fire_fade = max(0, 1 - age / .66)
        smoke_fade = min(1, age / .15) * max(0, 1 - age / self.duration)
        spread = 22 + min(age / .7, 1) * 115
        for angle, distance, scale in self.puffs[:puff_count]:
            px = round(sx + math.cos(angle) * spread * distance)
            py = round(sy + math.sin(angle) * spread * distance)
            puff_radius = max(1, round((18 + 25 * bloom + age * 14) * scale))
            pygame.draw.circle(overlay, (55, 39, 37, round(125 * smoke_fade)),
                               (px, py), puff_radius)
            if fire_fade > 0:
                pygame.draw.circle(overlay, (255, 78 + round(70 * fire_fade), 12,
                                             round(210 * fire_fade)),
                                   (px, py), max(1, round(puff_radius * .68)))
        if fire_fade > 0:
            core = max(1, round((25 + 70 * bloom) * (.45 + .55 * fire_fade)))
            pygame.draw.circle(overlay, (255, 115, 15, round(210 * fire_fade)), center, core)
            pygame.draw.circle(overlay, (255, 220, 95, round(240 * fire_fade)), center,
                               max(1, round(core * .7)))
            pygame.draw.circle(overlay, (255, 250, 215, round(255 * fire_fade)), center,
                               max(1, round(core * .38)))

        # Streaks shoot out ahead of the smoke, then fade away.
        ray_fade = max(0, 1 - age / .55)
        if ray_fade > 0:
            for angle, length in self.rays[:ray_count]:
                inner = 35 + age * 350 * length
                outer = inner + (35 + 95 * length) * ray_fade
                direction = (math.cos(angle), math.sin(angle))
                start = (round(sx + direction[0] * inner), round(sy + direction[1] * inner))
                end = (round(sx + direction[0] * outer), round(sy + direction[1] * outer))
                pygame.draw.line(overlay, (255, 200, 95, round(230 * ray_fade)),
                                 start, end, max(1, round(3 * ray_fade)))
        screen.blit(overlay, (0, 0))


class BombSmoke:
    """Lingering, visual-only smoke anchored where the pickup exploded."""

    # The smoke emerges during the initial fireball, then lingers about five seconds.
    duration = 5.8
    surface_size = (440, 360)

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.lifetime = self.duration
        self.puffs = [(random.uniform(0, math.tau), random.uniform(.2, 1),
                       random.uniform(.75, 1.3), random.uniform(-1, 1))
                      for _ in range(27)]

    def update(self, dt):
        self.lifetime -= dt

    def draw(self, screen, camera, density=2, budget=2400):
        if self.lifetime <= 0 or density <= 0 or budget <= 0:
            return
        age = self.duration - self.lifetime
        sx, sy = camera.apply(self.x, self.y)
        rect = pygame.Rect(0, 0, *self.surface_size)
        rect.center = (round(sx), round(sy))
        if not rect.colliderect(screen.get_rect()):
            return
        detail = min(1.0, budget / 1200) * min(3.0, density) / 2
        count = min(len(self.puffs), max(1, round(18 * detail)))
        # Gently drift upward and dissipate without hiding the player or HUD.
        fade = min(1.0, age / .5, self.lifetime / 1.8)
        surface = pygame.Surface(self.surface_size, pygame.SRCALPHA)
        cx, cy = self.surface_size[0] // 2, self.surface_size[1] // 2
        spread = 65 + 12 * min(age, 4)
        for angle, distance, scale, drift in self.puffs[:count]:
            px = round(cx + math.cos(angle) * distance * spread + drift * age * 3)
            py = round(cy + math.sin(angle) * distance * spread * .65 - age * 5)
            radius = round((28 + min(age, 4) * 3) * scale)
            pygame.draw.circle(surface, (62, 58, 55, round(85 * fade)), (px, py), radius)
            pygame.draw.circle(surface, (91, 83, 75, round(45 * fade)),
                               (px - radius // 5, py - radius // 5), max(1, radius * 2 // 3))
        screen.blit(surface, rect)


class DamageNumber:
    """Всплывающее число урона"""

    def __init__(self, x, y, damage, is_crit=False, color=None):
        self.x = float(x) + random.uniform(-10, 10)
        self.y = float(y) - 10
        self.damage = int(damage)
        self.is_crit = is_crit
        self.lifetime = DAMAGE_NUMBER_LIFETIME
        self.max_lifetime = DAMAGE_NUMBER_LIFETIME
        self.vy = -DAMAGE_NUMBER_RISE_SPEED
        self.color = color or (RED if is_crit else WHITE)

    def update(self, dt):
        self.y += self.vy * dt
        self.vy *= 0.95  # замедление подъёма
        self.lifetime -= dt

    def draw(self, screen, camera, font_small, font_normal):
        if self.lifetime <= 0:
            return

        sx, sy = camera.apply(self.x, self.y)

        text = f"{self.damage}"
        if self.is_crit:
            text += "!"
            font = font_normal
        else:
            font = font_small

        # Тень и текст
        shadow_surface = font.render(text, True, BLACK)
        text_surface = font.render(text, True, self.color)
        if self.lifetime < 0.3:
            # Затухание через смешивание с фоном
            alpha = max(0, int(255 * (self.lifetime / 0.3)))
            text_surface.set_alpha(alpha)
            shadow_surface.set_alpha(alpha)

        screen.blit(shadow_surface, (int(sx) + 1, int(sy) + 1))
        screen.blit(text_surface, (int(sx), int(sy)))


# Notifications start below the combo HUD (combo text + XP bonus + timer bar
# end around y=150 at max scale), so cards never cover the combo XP strip.
NOTIFICATION_TOP_Y = 175


class GameMessage:
    """Игровое сообщение на экране (например, 'Враги усилились!')"""

    def __init__(self, text, color=YELLOW, duration=MESSAGE_DURATION):
        self.text = text
        self.color = color
        self.lifetime = duration
        self.max_lifetime = duration

    def update(self, dt):
        self.lifetime -= dt

    def draw(self, screen, font, y_offset=0, palette=None):
        if self.lifetime <= 0:
            return

        progress = self.lifetime / self.max_lifetime
        age = self.max_lifetime-self.lifetime
        alpha = round(255*min(1, age/.18, self.lifetime/.4))
        lines, line = [], ''
        for word in self.text.split():
            candidate = (line+' '+word).strip()
            if line and font.size(candidate)[0] > 500:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        height = 24+len(lines)*23
        if isinstance(palette, dict):
            accent = palette.get('accent', self.color)
            panel = palette.get('panel', (15, 24, 37))
            edge = palette.get('edge', (54, 73, 91))
            text_color = palette.get('text', (233, 242, 246))
        else:
            accent, panel, edge, text_color = palette or (self.color, (15, 24, 37), (54, 73, 91), (233, 242, 246))
        card = pygame.Surface((550, height), pygame.SRCALPHA)
        pygame.draw.rect(card, (*panel, 240), card.get_rect(), border_radius=9)
        pygame.draw.rect(card, edge, card.get_rect(), 1, border_radius=9)
        pygame.draw.rect(card, accent, (0, 9, 4, height-18), border_radius=2)
        for i, text in enumerate(lines):
            card.blit(font.render(text, True, text_color), (20, 10+i*23))
        pygame.draw.rect(card, edge, (20, height-7, 510, 2))
        pygame.draw.rect(card, accent, (20, height-7, round(510*progress), 2))
        card.set_alpha(alpha)
        screen.blit(card, (SCREEN_WIDTH//2-275, NOTIFICATION_TOP_Y+y_offset-round(9*max(0, 1-age/.18))))
        return height+8


class ParticleManager:
    """Менеджер всех частиц и эффектов"""

    def __init__(self):
        self.particles = []
        self.bomb_explosions = []
        self.bomb_smoke = []
        self.damage_numbers = []
        self.messages = []
        self.damage_numbers_enabled = True
        self.density = 2
        self.budget = 2400
        self.culling_enabled = True
        self.notifications_enabled = True
        self.message_duration = 2.5
        self.message_font = TextFont('body', 18)
        self.theme_palette = None

    def _count(self, count):
        desired = count*self.density
        amount = int(desired) + int(random.random() < desired-int(desired))
        return min(max(0, self.budget-len(self.particles)), amount)

    def emit(self, particle):
        if self.density > 0 and len(self.particles) < self.budget:
            self.particles.append(particle)

    def update(self, dt):
        # Частицы
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.lifetime > 0]

        for explosion in self.bomb_explosions:
            explosion.update(dt)
        self.bomb_explosions = [e for e in self.bomb_explosions if e.lifetime > 0]

        for smoke in self.bomb_smoke:
            smoke.update(dt)
        self.bomb_smoke = [s for s in self.bomb_smoke if s.lifetime > 0]

        # Числа урона
        for d in self.damage_numbers:
            d.update(dt)
        self.damage_numbers = [d for d in self.damage_numbers if d.lifetime > 0]

        # Сообщения
        for m in self.messages:
            m.update(dt)
        self.messages = [m for m in self.messages if m.lifetime > 0]

    def draw(self, screen, camera, font_small, font_normal):
        for smoke in self.bomb_smoke:
            smoke.draw(screen, camera, self.density, self.budget)
        for explosion in self.bomb_explosions:
            explosion.draw(screen, camera, self.density, self.budget)

        # Частицы
        for p in self.particles:
            sx, sy = camera.apply(p.x, p.y)
            if not self.culling_enabled or (-20 <= sx <= SCREEN_WIDTH+20 and -20 <= sy <= SCREEN_HEIGHT+20):
                p.draw(screen, camera)

        # Числа урона
        for d in self.damage_numbers:
            d.draw(screen, camera, font_small, font_normal)

        # Сообщения (поверх всего, экранные координаты)
        offset = 0
        for m in self.messages[-4:]:
            offset += m.draw(screen, self.message_font, y_offset=offset,
                             palette=self.theme_palette) or 0

    # ================================================================
    # УДОБНЫЕ МЕТОДЫ ДЛЯ СОЗДАНИЯ ЭФФЕКТОВ
    # ================================================================
    def spawn_hit_particles(self, x, y, color=WHITE, count=8):
        """Частицы при попадании"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(50, 200)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.2, 0.5)
            size = random.randint(2, 5)
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_death_particles(self, x, y, color=RED, count=20):
        """Частицы при смерти врага"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(80, 300)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.4, 0.8)
            size = random.randint(3, 7)
            # Варьируем цвет
            pcolor = (
                min(255, max(0, color[0] + random.randint(-30, 30))),
                min(255, max(0, color[1] + random.randint(-30, 30))),
                min(255, max(0, color[2] + random.randint(-30, 30)))
            )
            self.particles.append(Particle(x, y, vx, vy, pcolor, lifetime, size))

    def spawn_xp_particles(self, x, y, count=6):
        """Частицы при сборе опыта"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(30, 100)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.3, 0.6)
            size = random.randint(2, 4)
            self.particles.append(Particle(x, y, vx, vy, YELLOW, lifetime, size))

    def spawn_slide_particles(self, x, y, dir_x, dir_y, count=2):
        """Частицы при скольжении (след)"""
        for _ in range(self._count(count)):
            vx = -dir_x * random.uniform(50, 150) + random.uniform(-30, 30)
            vy = -dir_y * random.uniform(50, 150) + random.uniform(-30, 30)
            lifetime = random.uniform(0.3, 0.6)
            size = random.randint(3, 6)
            self.particles.append(Particle(x, y, vx, vy, CYAN, lifetime, size))

    def spawn_level_up_particles(self, x, y, count=30):
        """Частицы при повышении уровня"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(100, 350)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.6, 1.2)
            size = random.randint(4, 8)
            color = random.choice([YELLOW, GOLD, WHITE, CYAN])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_heal_particles(self, x, y, count=12):
        """Частицы при лечении"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(40, 120)
            vx = math.cos(angle) * speed
            vy = -abs(math.sin(angle) * speed) - 30  # вверх
            lifetime = random.uniform(0.5, 1.0)
            size = random.randint(3, 6)
            self.particles.append(Particle(x, y, vx, vy, GREEN, lifetime, size))

    def spawn_bomb_explosion(self, x, y, camera):
        """Screen-wide pickup effect; ordinary bomb particles remain reusable."""
        if self.density <= 0:
            return
        sx, sy = camera.apply(x, y)
        radius = max(math.hypot(sx - cx, sy - cy)
                     for cx in (0, camera.screen_width)
                     for cy in (0, camera.screen_height)) + 60
        self.bomb_explosions.append(BombExplosion(x, y, radius))
        # Bound the cost if several bombs are collected at once.
        self.bomb_explosions = self.bomb_explosions[-3:]
        self.bomb_smoke.append(BombSmoke(x, y))
        self.bomb_smoke = self.bomb_smoke[-3:]

    def spawn_bomb_particles(self, x, y, count=40):
        """Частицы при взрыве бомбы"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(100, 500)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.5, 1.2)
            size = random.randint(3, 7)
            color = random.choice([RED, ORANGE, YELLOW, WHITE])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def add_damage_number(self, x, y, damage, is_crit=False, color=None):
        """Добавить число урона"""
        if not self.damage_numbers_enabled:
            return
        self.damage_numbers.append(DamageNumber(x, y, damage, is_crit, color))

    def add_message(self, text, color=YELLOW):
        """Добавить сообщение на экран"""
        if not self.notifications_enabled:
            return
        for message in self.messages:
            if message.text == text:
                message.lifetime = message.max_lifetime
                return
        self.messages.append(GameMessage(text, color, self.message_duration))
        self.messages = self.messages[-4:]

    # ================================================================
    # НОВЫЕ ЭФФЕКТЫ
    # ================================================================
    def spawn_crit_particles(self, x, y, count=15):
        """Золотая вспышка при критическом ударе"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(150, 400)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.3, 0.6)
            size = random.randint(4, 8)
            color = random.choice([GOLD, YELLOW, WHITE, (255, 200, 100)])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_mega_hit_particles(self, x, y, count=35):
        """Эпический взрыв при мега-ударе"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(200, 600)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.5, 1.0)
            size = random.randint(5, 10)
            color = random.choice([RED, ORANGE, YELLOW, WHITE, GOLD])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_combo_milestone_particles(self, x, y, combo_count):
        """Праздничное кольцо частиц при комбо 50/100/200"""
        ring_count = self._count(min(60, 20 + combo_count // 5))
        for i in range(ring_count):
            angle = (i / ring_count) * math.pi * 2
            speed = random.uniform(200, 450)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.8, 1.5)
            size = random.randint(5, 9)
            color = random.choice([GOLD, YELLOW, CYAN, WHITE, ORANGE])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_orbital_blade_hit(self, x, y, count=6):
        """Искры при попадании орбитального клинка"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(60, 180)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.15, 0.35)
            size = random.randint(2, 4)
            color = random.choice([CYAN, WHITE, (100, 220, 255)])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_poison_particles(self, x, y, count=5):
        """Ядовитые пузырьки (поднимаются вверх)"""
        for _ in range(self._count(count)):
            vx = random.uniform(-30, 30)
            vy = random.uniform(-120, -40)
            lifetime = random.uniform(0.5, 1.0)
            size = random.randint(3, 6)
            color = random.choice([GREEN, (50, 200, 50), (80, 255, 80), LIME])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_shield_break_particles(self, x, y, count=12):
        """Осколки щита при поглощении урона"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(100, 300)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.3, 0.7)
            size = random.randint(3, 6)
            color = random.choice([CYAN, (100, 180, 255), WHITE, (50, 150, 255)])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_executioner_particles(self, x, y, count=18):
        """Кровавый взрыв при казни"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(150, 400)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.4, 0.8)
            size = random.randint(4, 8)
            color = random.choice([CRIMSON, RED, (180, 20, 20), (220, 50, 50)])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))

    def spawn_electric_particles(self, x, y, count=8):
        """Электрические искры"""
        for _ in range(self._count(count)):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(100, 350)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            lifetime = random.uniform(0.1, 0.3)
            size = random.randint(2, 5)
            color = random.choice([YELLOW, WHITE, CYAN, (255, 255, 180)])
            self.particles.append(Particle(x, y, vx, vy, color, lifetime, size))