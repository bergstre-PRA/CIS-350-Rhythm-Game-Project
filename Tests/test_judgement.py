import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import unittest

import pygame

from judgement import JudgementLine

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


def pixel(surface: pygame.Surface, pos) -> tuple[int, int, int]:
    """Color of one pixel, without the alpha value."""
    return tuple(surface.get_at(pos))[:3]  # type: ignore[return-value]


class TestJudgementLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()

    def test_is_a_pygame_sprite(self):
        line = JudgementLine(WHITE, 100, 10, 50, 50)
        group = pygame.sprite.Group(line)
        self.assertIsInstance(line, pygame.sprite.Sprite)
        self.assertIn(line, group)

    def test_image_has_the_given_size(self):
        for width, height in ((1200, 10), (720, 4), (1, 1)):
            with self.subTest(size=(width, height)):
                line = JudgementLine(WHITE, width, height, 0, 0)
                self.assertEqual(line.image.get_size(), (width, height))

    def test_rect_matches_the_image_size(self):
        line = JudgementLine(WHITE, 600, 10, 300, 100)
        self.assertEqual(line.rect.size, (600, 10))

    def test_rect_is_centered_on_the_given_position(self):
        line = JudgementLine(WHITE, 600, 10, 300, 720)
        self.assertEqual(line.rect.center, (300, 720))

    def test_rect_edges_for_a_known_position(self):
        line = JudgementLine(WHITE, 200, 10, 200, 240)
        self.assertEqual(
            (line.rect.left, line.rect.right, line.rect.top, line.rect.bottom),
            (100, 300, 235, 245),
        )

    def test_position_can_be_off_screen(self):
        line = JudgementLine(WHITE, 100, 10, -50, -20)
        self.assertEqual(line.rect.center, (-50, -20))

    def test_image_is_filled_with_the_given_color(self):
        for color in (WHITE, (0, 0, 0), (255, 0, 128)):
            with self.subTest(color=color):
                line = JudgementLine(color, 100, 10, 0, 0)
                for pos in ((0, 0), (99, 0), (0, 9), (99, 9), (50, 5)):
                    self.assertEqual(pixel(line.image, pos), color)

    def test_moving_the_rect_moves_the_line(self):
        line = JudgementLine(WHITE, 100, 10, 50, 50)
        line.rect.center = (200, 300)
        self.assertEqual(line.rect.center, (200, 300))
        self.assertEqual(line.rect.size, (100, 10))

    def test_each_line_has_its_own_image_and_rect(self):
        a = JudgementLine(WHITE, 100, 10, 0, 0)
        b = JudgementLine((255, 0, 0), 100, 10, 0, 0)
        self.assertIsNot(a.image, b.image)
        self.assertIsNot(a.rect, b.rect)
        self.assertEqual(pixel(a.image, (0, 0)), WHITE)

    def test_negative_size_raises(self):
        with self.assertRaises(pygame.error):
            JudgementLine(WHITE, -5, 10, 0, 0)

    def test_draws_in_the_right_place_on_a_screen(self):
        screen = pygame.Surface((400, 300))
        screen.fill(BLACK)
        line = JudgementLine(WHITE, 200, 10, 200, 240)

        screen.blit(line.image, line.rect)

        # Inside the line: the four corners and the middle
        for pos in ((100, 235), (299, 235), (100, 244), (299, 244), (200, 240)):
            self.assertEqual(pixel(screen, pos), WHITE)
        # Just outside on every side
        for pos in ((99, 240), (300, 240), (200, 234), (200, 245)):
            self.assertEqual(pixel(screen, pos), BLACK)

    def test_group_draw_draws_the_line(self):
        screen = pygame.Surface((400, 300))
        screen.fill(BLACK)
        group = pygame.sprite.Group(JudgementLine(WHITE, 200, 10, 200, 240))
        group.draw(screen)
        self.assertEqual(pixel(screen, (200, 240)), WHITE)