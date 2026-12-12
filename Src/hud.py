"""Heads-up display shown while a song is playing."""
# pylint: disable=no-member
from __future__ import annotations

import time

import pygame

from scoring import Score

_GRADE_COLORS = {
    "SS": (255, 215, 0),
    "S": (255, 170, 60),
    "A": (80, 220, 120),
    "B": (80, 160, 255),
    "C": (170, 120, 255),
    "D": (255, 140, 60),
    "F": (230, 70, 70),
}

_JUDGEMENT_COLORS = {
    "perfect": (120, 220, 255),
    "great": (120, 255, 150),
    "good": (255, 230, 100),
    "bad": (255, 150, 80),
    "miss": (230, 70, 70),
}

_NO_GRADE_COLOR = (200, 200, 200)


class ScoreHUD:
    """Top-right panel showing score, grade, accuracy, and combo."""

    WIDTH = 320
    HEIGHT = 130
    MARGIN = 20
    POP_TIME = 0.3
    JUDGEMENT_TIME = 0.6

    def __init__(self, screen: pygame.Surface):
        """Create fonts and position the panel in the top-right corner."""
        self.__screen = screen
        self.__rect = pygame.Rect(
            screen.get_width() - self.WIDTH - self.MARGIN,
            self.MARGIN,
            self.WIDTH,
            self.HEIGHT,
        )

        self.__font_grade = pygame.font.Font(None, 80)
        self.__font_grade_small = pygame.font.Font(None, 62)  # for "SS"
        self.__font_score = pygame.font.Font(None, 48)
        self.__font_label = pygame.font.Font(None, 22)
        self.__font_small = pygame.font.Font(None, 28)
        self.__font_judge = pygame.font.Font(None, 40)

        self.__displayed_score = 0.0
        self.__last_grade = "-"
        self.__grade_changed_at = -10.0
        self.__last_counts: dict[str, int] = {}
        self.__judgement = ""
        self.__judgement_at = -10.0

    @staticmethod
    def __grade(score: Score) -> str:
        """Current grade, or "-" before the first note is judged."""
        if sum(score.accuracy.values()) == 0:
            return "-"
        return score.letter_grade

    def __update(self, score: Score, now: float):
        """Advance animations and detect grade / judgement changes."""
        # Rolling score counter
        diff = score.points - self.__displayed_score
        if abs(diff) < 1:
            self.__displayed_score = float(score.points)
        else:
            self.__displayed_score += diff * 0.2

        # Grade change -> trigger the pop
        grade = self.__grade(score)
        if grade != self.__last_grade:
            self.__last_grade = grade
            self.__grade_changed_at = now

        # New hit -> show its judgement
        for name, count in score.accuracy.items():
            if count > self.__last_counts.get(name, 0):
                self.__judgement = name
                self.__judgement_at = now
        self.__last_counts = dict(score.accuracy)

    def draw(self, score: Score):
        """Draw the HUD. Call once per frame, after drawing the notes."""
        now = time.perf_counter()
        self.__update(score, now)

        grade = self.__last_grade
        color = _GRADE_COLORS.get(grade, _NO_GRADE_COLOR)
        has_hits = grade != "-"
        w, h = self.WIDTH, self.HEIGHT

        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(
            panel,
            (15, 15, 25, 200),
            panel.get_rect(),
            border_radius=16,
        )
        pygame.draw.rect(
            panel,
            (*color, 255),
            panel.get_rect(),
            2,
            border_radius=16,
        )

        # Grade badge (glow, ring, letter)
        badge_center = (62, 65)
        pygame.draw.circle(panel, (*color, 45), badge_center, 46)
        pygame.draw.circle(panel, (*color, 220), badge_center, 46, 2)

        font = self.__font_grade_small if len(grade) > 1 else self.__font_grade
        letter = font.render(grade, True, color)
        t = now - self.__grade_changed_at
        if t < self.POP_TIME:
            scale = 1 + 0.5 * (1 - t / self.POP_TIME)
            letter = pygame.transform.rotozoom(letter, 0, scale)
        panel.blit(letter, letter.get_rect(center=badge_center))

        # Score
        right = w - 20
        label = self.__font_label.render("SCORE", True, (150, 150, 165))
        panel.blit(label, label.get_rect(topright=(right, 12)))
        score_text = self.__font_score.render(
            f"{int(self.__displayed_score):08d}", True, (255, 255, 255)
        )
        panel.blit(score_text, score_text.get_rect(topright=(right, 30)))

        # Accuracy and combo
        percent = score.percent_grade if has_hits else 0.0
        acc_text = f"{percent * 100:.2f}%" if has_hits else "--"
        acc = self.__font_small.render(acc_text, True, (210, 210, 220))
        panel.blit(acc, (122, 78))

        combo_color = color if score.combo > 0 else (110, 110, 125)
        combo = self.__font_small.render(f"{score.combo}x", True, combo_color)
        panel.blit(combo, combo.get_rect(topright=(right, 78)))

        # Accuracy bar
        bar_x, bar_y, bar_h = 122, 108, 6
        bar_w = right - bar_x
        pygame.draw.rect(
            panel,
            (60, 60, 75, 255),
            (bar_x, bar_y, bar_w, bar_h),
            border_radius=3,
        )
        fill_w = int(bar_w * max(0.0, min(1.0, percent)))
        if fill_w > 0:
            pygame.draw.rect(
                panel,
                (*color, 255),
                (bar_x, bar_y, fill_w, bar_h),
                border_radius=3,
            )

        self.__screen.blit(panel, self.__rect.topleft)

        # Fading judgement text under the panel
        jt = now - self.__judgement_at
        if self.__judgement and jt < self.JUDGEMENT_TIME:
            jcolor = _JUDGEMENT_COLORS.get(self.__judgement, (255, 255, 255))
            surf = self.__font_judge.render(
                self.__judgement.upper(),
                True,
                jcolor,
            )
            surf.set_alpha(int(255 * (1 - jt / self.JUDGEMENT_TIME)))
            y = self.__rect.bottom + 12 + int(jt * 15)
            rect = surf.get_rect(midtop=(self.__rect.centerx, y))
            self.__screen.blit(surf, rect)
