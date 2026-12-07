"""A small, self-contained icon for the game window and desktop bundles."""
import pygame


def make_icon(size=64):
    scale = size / 64

    def n(value):
        return max(1, round(value * scale))

    def xy(x, y):
        return round(x * scale), round(y * scale)

    icon = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(icon, (15, 27, 39), (*xy(2, 2), n(60), n(60)), border_radius=n(15))
    pygame.draw.rect(icon, (71, 220, 210), (*xy(2, 2), n(60), n(60)), n(3), border_radius=n(15))
    for x, y, length in ((9, 42, 21), (8, 48, 15), (12, 54, 12)):
        pygame.draw.line(icon, (51, 131, 146), xy(x, y), xy(x + length, y - 5), n(3))
    pygame.draw.circle(icon, (46, 187, 203), xy(37, 30), n(17))
    pygame.draw.circle(icon, (178, 255, 239), xy(37, 30), n(17), n(2))
    pygame.draw.circle(icon, (255, 255, 255), xy(39, 25), n(3))
    pygame.draw.circle(icon, (255, 255, 255), xy(47, 29), n(3))
    pygame.draw.polygon(icon, (255, 207, 97), [
        xy(34, 46), xy(42, 36), xy(40, 44), xy(49, 41), xy(36, 56), xy(39, 47)
    ])
    return icon
