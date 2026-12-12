import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from unittest.mock import patch

import pygame

import hud
from hud import GRADE_COLORS, NO_GRADE_COLOR, ScoreHUD
from scoring import Score

BLACK = (0, 0, 0)


def make_score(*hits: str) -> Score:
    """Build a Score with the given hits, e.g. make_score("perfect", "miss")."""
    score = Score()
    for hit in hits:
        score.add_hit(hit)
    return score


class HudTestCase(unittest.TestCase):
    """Gives each test a black 1200x900 surface and a fresh HUD."""

    @classmethod
    def setUpClass(cls):
        pygame.init()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.screen = pygame.Surface((1200, 900))
        self.screen.fill(BLACK)
        self.hud = ScoreHUD(self.screen)

    def draw_at(self, score: Score, now: float):
        """Draw the HUD as if the clock read `now` seconds."""
        with patch.object(hud.time, "perf_counter", return_value=now):
            self.hud.draw(score)

    def region_is_black(self, rect: pygame.Rect) -> bool:
        return pygame.transform.average_color(self.screen, rect)[:3] == BLACK


class TestInit(HudTestCase):
    def test_panel_is_in_the_top_right_corner(self):
        expected = pygame.Rect(1200 - 320 - 20, 20, 320, 130)
        self.assertEqual(self.hud.rect, expected)

    def test_panel_follows_the_screen_width(self):
        small = ScoreHUD(pygame.Surface((800, 600)))
        self.assertEqual(small.rect.right, 800 - ScoreHUD.MARGIN)

    def test_starts_with_no_score_grade_or_judgement(self):
        self.assertEqual(self.hud.displayed_score, 0.0)
        self.assertEqual(self.hud.last_grade, "-")
        self.assertEqual(self.hud.judgement, "")


class TestGrade(HudTestCase):
    def test_no_grade_before_the_first_hit(self):
        self.assertEqual(ScoreHUD._grade(Score()), "-")

    def test_perfect_hit_gives_ss(self):
        self.assertEqual(ScoreHUD._grade(make_score("perfect")), "SS")

    def test_miss_gives_f(self):
        self.assertEqual(ScoreHUD._grade(make_score("miss")), "F")


class TestUpdate(HudTestCase):
    def test_score_counts_up_instead_of_jumping(self):
        score = make_score("perfect")  # 300 points
        self.hud._update(score, now=1.0)
        self.assertAlmostEqual(self.hud.displayed_score, 60.0)  # 20% of the way

    def test_score_eventually_reaches_the_real_value_exactly(self):
        score = make_score("perfect")
        for _ in range(100):
            self.hud._update(score, now=1.0)
        self.assertEqual(self.hud.displayed_score, 300.0)

    def test_grade_change_is_recorded_with_its_time(self):
        self.hud._update(make_score("perfect"), now=5.0)
        self.assertEqual(self.hud.last_grade, "SS")
        self.assertEqual(self.hud.grade_changed_at, 5.0)

    def test_unchanged_grade_keeps_the_old_change_time(self):
        score = make_score("perfect")
        self.hud._update(score, now=5.0)
        self.hud._update(score, now=6.0)
        self.assertEqual(self.hud.grade_changed_at, 5.0)

    def test_no_hits_means_no_judgement(self):
        self.hud._update(Score(), now=1.0)
        self.assertEqual(self.hud.judgement, "")

    def test_new_hit_sets_the_judgement_and_its_time(self):
        score = make_score("great")
        self.hud._update(score, now=2.0)
        self.assertEqual(self.hud.judgement, "great")
        self.assertEqual(self.hud.judgement_at, 2.0)

    def test_judgement_is_not_refreshed_without_a_new_hit(self):
        score = make_score("great")
        self.hud._update(score, now=2.0)
        self.hud._update(score, now=3.0)
        self.assertEqual(self.hud.judgement_at, 2.0)

    def test_next_hit_replaces_the_judgement(self):
        score = make_score("great")
        self.hud._update(score, now=2.0)
        score.add_hit("miss")
        self.hud._update(score, now=3.0)
        self.assertEqual(self.hud.judgement, "miss")
        self.assertEqual(self.hud.judgement_at, 3.0)


class TestDraw(HudTestCase):
    def test_draws_without_errors_for_every_grade(self):
        hits_for_grade = {
            "SS": ["perfect"],
            "F": ["miss"],
            "A": ["perfect"] * 9 + ["great"],
            "C": ["perfect"] * 3 + ["great"],
        }
        for grade, hits in hits_for_grade.items():
            with self.subTest(grade=grade):
                score = make_score(*hits)
                self.draw_at(score, now=100.0)

    def test_draws_before_any_hit(self):
        self.draw_at(Score(), now=100.0)
        self.assertFalse(self.region_is_black(self.hud.rect))

    def test_only_draws_inside_the_panel_when_no_judgement_is_showing(self):
        self.draw_at(Score(), now=100.0)
        self.assertEqual(self.screen.get_at((0, 0))[:3], BLACK)
        self.assertEqual(self.screen.get_at((600, 450))[:3], BLACK)
        below = pygame.Rect(self.hud.rect.left, self.hud.rect.bottom + 5, 320, 60)
        self.assertTrue(self.region_is_black(below))

    def test_border_has_no_grade_color_before_the_first_hit(self):
        self.draw_at(Score(), now=100.0)
        edge = (self.hud.rect.centerx, self.hud.rect.top)
        self.assertEqual(self.screen.get_at(edge)[:3], NO_GRADE_COLOR)

    def test_border_takes_the_grade_color(self):
        edge = (self.hud.rect.centerx, self.hud.rect.top)

        self.draw_at(make_score("perfect"), now=100.0)
        self.assertEqual(self.screen.get_at(edge)[:3], GRADE_COLORS["SS"])

        self.hud = ScoreHUD(self.screen)
        self.draw_at(make_score("miss"), now=100.0)
        self.assertEqual(self.screen.get_at(edge)[:3], GRADE_COLORS["F"])

    def test_judgement_text_appears_under_the_panel_after_a_hit(self):
        below = pygame.Rect(self.hud.rect.left, self.hud.rect.bottom + 5, 320, 60)
        self.draw_at(make_score("perfect"), now=100.0)
        self.assertFalse(self.region_is_black(below))

    def test_judgement_text_disappears_after_its_time_is_up(self):
        score = make_score("perfect")
        below = pygame.Rect(self.hud.rect.left, self.hud.rect.bottom + 5, 320, 60)

        self.draw_at(score, now=100.0)  # hit registered, text shown
        self.screen.fill(BLACK)
        self.draw_at(score, now=100.0 + ScoreHUD.JUDGEMENT_TIME + 1)

        self.assertTrue(self.region_is_black(below))


if __name__ == "__main__":
    unittest.main()