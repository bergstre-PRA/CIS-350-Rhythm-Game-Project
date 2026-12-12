import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from unittest.mock import MagicMock, patch

import pygame

from button import Button

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
BASE_COLOR = (50, 100, 150)
HOVER_COLOR = (200, 50, 50)
BACKGROUND = (10, 20, 30)


def make_click(pos, button=1, event_type=pygame.MOUSEBUTTONDOWN):
    return pygame.event.Event(event_type, pos=pos, button=button)


class ButtonTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((400, 300))
        cls.font = pygame.font.Font(None, 36)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.button = Button(
            50, 50, 200, 100, "X", BASE_COLOR, HOVER_COLOR, self.font
        )
        self.surface = pygame.Surface((400, 300))
        self.surface.fill(BACKGROUND)

    def draw_with_mouse_at(self, pos):
        with patch("pygame.mouse.get_pos", return_value=pos):
            self.button.draw(self.surface)


class TestInit(ButtonTestCase):

    def test_rect_matches_position_and_size(self):
        self.assertEqual(self.button.rect, pygame.Rect(50, 50, 200, 100))

    def test_stores_text_colors_and_font(self):
        self.assertEqual(self.button.text, "X")
        self.assertEqual(self.button.color, BASE_COLOR)
        self.assertEqual(self.button.hover_color, HOVER_COLOR)
        self.assertIs(self.button.font, self.font)


class TestIsClicked(ButtonTestCase):

    def test_left_click_inside_returns_true(self):
        self.assertTrue(self.button.is_clicked(make_click((150, 100))))

    def test_left_click_outside_returns_false(self):
        self.assertFalse(self.button.is_clicked(make_click((10, 10))))

    def test_right_click_inside_returns_false(self):
        self.assertFalse(self.button.is_clicked(make_click((150, 100), button=3)))

    def test_middle_click_inside_returns_false(self):
        self.assertFalse(self.button.is_clicked(make_click((150, 100), button=2)))

    def test_scroll_wheel_buttons_inside_return_false(self):
        for wheel_button in (4, 5):
            with self.subTest(button=wheel_button):
                event = make_click((150, 100), button=wheel_button)
                self.assertFalse(self.button.is_clicked(event))

    def test_mouse_release_inside_returns_false(self):
        event = make_click((150, 100), event_type=pygame.MOUSEBUTTONUP)
        self.assertFalse(self.button.is_clicked(event))

    def test_mouse_motion_returns_false(self):
        event = pygame.event.Event(
            pygame.MOUSEMOTION, pos=(150, 100), rel=(0, 0), buttons=(0, 0, 0)
        )
        self.assertFalse(self.button.is_clicked(event))

    def test_keyboard_event_returns_false(self):
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)
        self.assertFalse(self.button.is_clicked(event))

    def test_top_left_corner_is_inside(self):
        self.assertTrue(self.button.is_clicked(make_click((50, 50))))

    def test_bottom_right_pixel_is_inside(self):
        self.assertTrue(self.button.is_clicked(make_click((249, 149))))

    def test_right_and_bottom_edges_are_outside(self):
        # pygame.Rect excludes its right/bottom edge
        self.assertFalse(self.button.is_clicked(make_click((250, 100))))
        self.assertFalse(self.button.is_clicked(make_click((150, 150))))

    def test_just_outside_each_side_returns_false(self):
        for pos in ((49, 100), (150, 49), (250, 100), (150, 150)):
            with self.subTest(pos=pos):
                self.assertFalse(self.button.is_clicked(make_click(pos)))

    def test_follows_rect_when_button_is_moved(self):
        self.button.rect.x = 300
        self.assertFalse(self.button.is_clicked(make_click((150, 100))))
        self.assertTrue(self.button.is_clicked(make_click((350, 100))))

    def test_returns_real_bool(self):
        self.assertIs(self.button.is_clicked(make_click((150, 100))), True)
        self.assertIs(self.button.is_clicked(make_click((0, 0))), False)


class TestDraw(ButtonTestCase):

    FILL_POINT = (65, 65)

    def test_uses_base_color_when_mouse_is_away(self):
        self.draw_with_mouse_at((0, 0))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], BASE_COLOR)

    def test_uses_hover_color_when_mouse_is_over_button(self):
        self.draw_with_mouse_at((150, 100))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], HOVER_COLOR)

    def test_hover_applies_on_top_left_corner(self):
        self.draw_with_mouse_at((50, 50))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], HOVER_COLOR)

    def test_no_hover_just_outside_button(self):
        self.draw_with_mouse_at((250, 100))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], BASE_COLOR)

    def test_changing_color_attributes_changes_drawing(self):
        # The editor swaps these at runtime to show "selected" buttons
        self.button.color = (1, 2, 3)
        self.button.hover_color = (4, 5, 6)

        self.draw_with_mouse_at((0, 0))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], (1, 2, 3))

        self.draw_with_mouse_at((150, 100))
        self.assertEqual(self.surface.get_at(self.FILL_POINT)[:3], (4, 5, 6))

    def test_draws_black_border(self):
        self.draw_with_mouse_at((0, 0))
        top_edge_middle = (self.button.rect.centerx, self.button.rect.top)
        self.assertEqual(self.surface.get_at(top_edge_middle)[:3], BLACK)

    def test_border_is_drawn_when_hovered_too(self):
        self.draw_with_mouse_at((150, 100))
        top_edge_middle = (self.button.rect.centerx, self.button.rect.top)
        self.assertEqual(self.surface.get_at(top_edge_middle)[:3], BLACK)

    def test_text_is_drawn_in_the_middle(self):
        self.draw_with_mouse_at((0, 0))
        center = pygame.Rect(0, 0, 30, 30)
        center.center = self.button.rect.center
        pixels = {
            tuple(self.surface.get_at((x, y))[:3])
            for x in range(center.left, center.right)
            for y in range(center.top, center.bottom)
        }
        # Something other than the plain button color was drawn
        self.assertGreater(len(pixels - {BASE_COLOR}), 0)
        self.assertIn(WHITE, pixels)

    def test_does_not_draw_outside_the_button(self):
        self.draw_with_mouse_at((0, 0))
        for pos in ((0, 0), (49, 49), (251, 151), (399, 299)):
            with self.subTest(pos=pos):
                self.assertEqual(self.surface.get_at(pos)[:3], BACKGROUND)

    def test_renders_text_in_white_with_antialiasing(self):
        mock_font = MagicMock()
        mock_font.render.return_value = pygame.Surface((20, 10))
        button = Button(
            50, 50, 200, 100, "Play", BASE_COLOR, HOVER_COLOR, mock_font
        )
        with patch("pygame.mouse.get_pos", return_value=(0, 0)):
            button.draw(self.surface)
        mock_font.render.assert_called_once_with("Play", True, WHITE)

    def test_draws_current_text_value(self):
        mock_font = MagicMock()
        mock_font.render.return_value = pygame.Surface((20, 10))
        button = Button(
            50, 50, 200, 100, "Old", BASE_COLOR, HOVER_COLOR, mock_font
        )
        button.text = "New"
        with patch("pygame.mouse.get_pos", return_value=(0, 0)):
            button.draw(self.surface)
        mock_font.render.assert_called_once_with("New", True, WHITE)

    def test_text_is_centered_on_the_button(self):
        text_surface = pygame.Surface((40, 20))
        text_surface.fill((255, 0, 255))
        mock_font = MagicMock()
        mock_font.render.return_value = text_surface
        button = Button(
            50, 50, 200, 100, "Hi", BASE_COLOR, HOVER_COLOR, mock_font
        )
        with patch("pygame.mouse.get_pos", return_value=(0, 0)):
            button.draw(self.surface)

        expected = text_surface.get_rect(center=button.rect.center)
        self.assertEqual(self.surface.get_at(expected.topleft)[:3], (255, 0, 255))
        self.assertEqual(
            self.surface.get_at((expected.right - 1, expected.bottom - 1))[:3],
            (255, 0, 255),
        )
        # one pixel outside the text keeps the button color
        self.assertEqual(
            self.surface.get_at((expected.left - 1, expected.top))[:3], BASE_COLOR
        )

    def test_draw_returns_none(self):
        with patch("pygame.mouse.get_pos", return_value=(0, 0)):
            self.assertIsNone(self.button.draw(self.surface))


if __name__ == "__main__":
    unittest.main()