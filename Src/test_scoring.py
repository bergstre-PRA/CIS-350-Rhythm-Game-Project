import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scoring import (
    ACCURACY_SCORES,
    TIMING_RANGES,
    Score,
    get_accuracy,
    get_accuracy_score,
)

EPSILON = 1e-9
JUDGEMENTS = ["perfect", "great", "good", "bad"]  # best to worst
PERFECT = ACCURACY_SCORES["perfect"]


def note_at(hit_time: float):
    """A stand-in note; scoring only reads its hit_time."""
    return SimpleNamespace(hit_time=hit_time)


def make_score(*hits: str) -> Score:
    score = Score()
    for hit in hits:
        score.add_hit(hit)
    return score


class TestTables(unittest.TestCase):
    def test_timing_windows_get_wider_from_perfect_to_bad(self):
        limits = [TIMING_RANGES[name] for name in JUDGEMENTS]
        self.assertEqual(limits, sorted(limits))
        self.assertEqual(len(set(limits)), len(limits))
        self.assertGreater(limits[0], 0)

    def test_every_judgement_has_a_score(self):
        self.assertEqual(set(ACCURACY_SCORES), set(JUDGEMENTS) | {"miss"})

    def test_better_judgements_score_more_and_miss_scores_nothing(self):
        values = [ACCURACY_SCORES[name] for name in JUDGEMENTS + ["miss"]]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(len(set(values)), len(values))
        self.assertEqual(ACCURACY_SCORES["miss"], 0)

    def test_get_accuracy_score_looks_up_the_table(self):
        for name, value in ACCURACY_SCORES.items():
            with self.subTest(name=name):
                self.assertEqual(get_accuracy_score(name), value)

    def test_get_accuracy_score_rejects_unknown_names(self):
        with self.assertRaises(KeyError):
            get_accuracy_score("amazing")


class TestGetAccuracy(unittest.TestCase):
    def test_exact_hit_is_perfect(self):
        self.assertEqual(get_accuracy(note_at(2.0), 2.0), "perfect")

    def test_each_window_is_reached_in_the_middle_of_its_range(self):
        lower = 0.0
        for name in JUDGEMENTS:
            upper = TIMING_RANGES[name]
            offset = (lower + upper) / 2
            with self.subTest(name=name, offset=offset):
                self.assertEqual(get_accuracy(note_at(0.0), offset), name)
            lower = upper

    def test_window_limits_are_inclusive(self):
        for name in JUDGEMENTS:
            with self.subTest(name=name):
                limit = TIMING_RANGES[name]
                self.assertEqual(get_accuracy(note_at(0.0), limit), name)
                self.assertEqual(get_accuracy(note_at(0.0), -limit), name)

    def test_just_past_a_limit_is_the_next_worse_judgement(self):
        worse = JUDGEMENTS[1:] + ["miss"]
        for name, next_name in zip(JUDGEMENTS, worse):
            with self.subTest(name=name):
                offset = TIMING_RANGES[name] + EPSILON
                self.assertEqual(get_accuracy(note_at(0.0), offset), next_name)

    def test_far_away_hits_are_misses(self):
        for offset in (TIMING_RANGES["bad"] + 0.01, 1.0, 100.0):
            with self.subTest(offset=offset):
                self.assertEqual(get_accuracy(note_at(0.0), offset), "miss")
                self.assertEqual(get_accuracy(note_at(0.0), -offset), "miss")

    def test_early_and_late_hits_are_judged_the_same(self):
        lower = 0.0
        for name in JUDGEMENTS:
            offset = (lower + TIMING_RANGES[name]) / 2
            lower = TIMING_RANGES[name]
            with self.subTest(name=name):
                self.assertEqual(
                    get_accuracy(note_at(10.0), 10.0 - offset),
                    get_accuracy(note_at(10.0), 10.0 + offset),
                )

    def test_judges_against_the_notes_own_hit_time(self):
        self.assertEqual(get_accuracy(note_at(10.0), 10.0), "perfect")
        self.assertEqual(get_accuracy(note_at(10.0), 2.0), "miss")


class TestLetterGrades(unittest.TestCase):
    """Grades by percentage (the percentage itself is faked here)."""

    def grade_for(self, percent: float) -> str:
        score = Score()
        with patch.object(score, "_update_grade_percentage", return_value=percent):
            return score._update_letter_grade()

    def test_grade_boundaries(self):
        cases = (
            (0.0, "F"), (0.599, "F"),
            (0.6, "D"), (0.699, "D"),
            (0.7, "C"), (0.799, "C"),
            (0.8, "B"), (0.899, "B"),
            (0.9, "A"), (0.969, "A"),
            (0.97, "S"), (0.999, "S"),
            (1.0, "SS"),
        )
        for percent, expected in cases:
            with self.subTest(percent=percent):
                self.assertEqual(self.grade_for(percent), expected)

    def test_letter_is_stored_on_the_score(self):
        score = Score()
        with patch.object(score, "_update_grade_percentage", return_value=0.75):
            returned = score._update_letter_grade()
        self.assertEqual(returned, "C")
        self.assertEqual(score.letter_grade, "C")


class TestInitialState(unittest.TestCase):
    def test_starts_empty(self):
        score = Score()
        self.assertEqual(score.points, 0)
        self.assertEqual(score.combo, 0)
        self.assertEqual(score.max_combo, 0)
        self.assertEqual(
            score.accuracy,
            {"miss": 0, "bad": 0, "good": 0, "great": 0, "perfect": 0},
        )
        self.assertEqual(score.letter_grade, "F")
        self.assertEqual(score.percent_grade, 1.0)


class TestCombo(unittest.TestCase):
    def test_good_or_better_hits_grow_the_combo(self):
        score = make_score("perfect", "great", "good")
        self.assertEqual(score.combo, 3)

    def test_bad_hits_and_misses_reset_the_combo(self):
        for breaker in ("bad", "miss"):
            with self.subTest(breaker=breaker):
                score = make_score("perfect", "perfect", breaker)
                self.assertEqual(score.combo, 0)

    def test_max_combo_remembers_the_best_streak(self):
        score = make_score("perfect", "perfect", "perfect", "miss", "perfect")
        self.assertEqual(score.combo, 1)
        self.assertEqual(score.max_combo, 3)

    def test_update_combo_can_grow_by_more_than_one(self):
        score = Score()
        score._update_combo(5)
        self.assertEqual((score.combo, score.max_combo), (5, 5))


class TestPoints(unittest.TestCase):
    def test_first_hit_scores_its_base_value(self):
        for name, value in ACCURACY_SCORES.items():
            with self.subTest(name=name):
                self.assertEqual(make_score(name).points, value)

    def test_points_are_multiplied_by_the_combo(self):
        score = make_score("perfect", "perfect", "perfect")
        self.assertEqual(score.points, PERFECT * (1 + 2 + 3))

    def test_multiplier_is_capped_at_10(self):
        score = make_score(*["perfect"] * 12)
        expected = sum(PERFECT * min(10, n) for n in range(1, 13))
        self.assertEqual(score.points, expected)

    def test_the_hit_that_reaches_combo_10_already_gets_the_cap(self):
        before = make_score(*["perfect"] * 9).points
        after = make_score(*["perfect"] * 10).points
        self.assertEqual(after - before, PERFECT * 10)

    def test_bad_hit_scores_at_x1_and_resets_the_multiplier(self):
        score = make_score("perfect", "perfect", "perfect", "bad")
        self.assertEqual(
            score.points, PERFECT * (1 + 2 + 3) + ACCURACY_SCORES["bad"]
        )
        score.add_hit("perfect")  # combo starts again at 1
        self.assertEqual(
            score.points,
            PERFECT * (1 + 2 + 3) + ACCURACY_SCORES["bad"] + PERFECT,
        )

    def test_miss_adds_no_points_and_resets_the_multiplier(self):
        score = make_score("perfect", "perfect", "miss")
        self.assertEqual(score.points, PERFECT * (1 + 2))
        score.add_hit("great")
        self.assertEqual(
            score.points, PERFECT * (1 + 2) + ACCURACY_SCORES["great"]
        )

    def test_points_stay_whole_numbers(self):
        score = make_score("perfect", "great", "good", "bad", "miss")
        self.assertIsInstance(score.points, int)


class TestAccuracyCountsAndGrade(unittest.TestCase):
    def test_add_hit_counts_each_judgement(self):
        score = make_score("perfect", "perfect", "great", "miss")
        self.assertEqual(score.accuracy["perfect"], 2)
        self.assertEqual(score.accuracy["great"], 1)
        self.assertEqual(score.accuracy["miss"], 1)
        self.assertEqual(score.accuracy["good"], 0)

    def test_unknown_judgement_raises(self):
        with self.assertRaises(KeyError):
            Score().add_hit("amazing")

    def test_all_perfect_is_100_percent_and_ss(self):
        score = make_score("perfect")
        self.assertEqual(score.percent_grade, 1.0)
        self.assertEqual(score.letter_grade, "SS")

    def test_only_misses_is_0_percent_and_f(self):
        score = make_score("miss", "miss")
        self.assertEqual(score.percent_grade, 0.0)
        self.assertEqual(score.letter_grade, "F")

    def test_percentage_is_points_earned_over_points_possible(self):
        score = make_score("perfect", "great")
        expected = (PERFECT + ACCURACY_SCORES["great"]) / (2 * PERFECT)
        self.assertAlmostEqual(score.percent_grade, expected)

    def test_a_miss_lowers_the_percentage(self):
        score = make_score("perfect", "miss")
        self.assertAlmostEqual(score.percent_grade, 0.5)

    def test_percentage_ignores_the_combo_multiplier(self):
        score = make_score(*["perfect"] * 15)
        self.assertEqual(score.percent_grade, 1.0)

    def test_grade_drops_as_misses_pile_up(self):
        score = make_score(*["perfect"] * 10)
        self.assertEqual(score.letter_grade, "SS")
        score.add_hit("miss")  # 10 of 11 = 90.9%
        self.assertEqual(score.letter_grade, "A")
        for _ in range(10):
            score.add_hit("miss")  # 10 of 21 = 47.6%
        self.assertEqual(score.letter_grade, "F")


class TestScoreHit(unittest.TestCase):
    def test_on_time_hit_counts_as_perfect_and_scores(self):
        score = Score()
        score.score_hit(note_at(3.0), 3.0)
        self.assertEqual(score.accuracy["perfect"], 1)
        self.assertEqual(score.points, PERFECT)

    def test_late_hit_is_judged_by_its_timing(self):
        score = Score()
        offset = (TIMING_RANGES["perfect"] + TIMING_RANGES["great"]) / 2
        score.score_hit(note_at(3.0), 3.0 + offset)
        self.assertEqual(score.accuracy["great"], 1)

    def test_hit_far_off_counts_as_a_miss(self):
        score = Score()
        score.score_hit(note_at(3.0), 9.0)
        self.assertEqual(score.accuracy["miss"], 1)
        self.assertEqual(score.points, 0)

    def test_consecutive_hits_build_the_combo(self):
        score = Score()
        score.score_hit(note_at(1.0), 1.0)
        score.score_hit(note_at(2.0), 2.0)
        self.assertEqual(score.combo, 2)
        self.assertEqual(score.points, PERFECT * (1 + 2))