import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from unittest.mock import MagicMock

import pygame

from charts import beat_to_seconds
from note import APPROACH_TIME, NOTE_RESIZED, Note

JUDGEMENT_LINE_Y = 810


def make_note(lane=0, beat=5, length=0, bpm=120, speed=5, line_y=JUDGEMENT_LINE_Y,
              screen=None) -> Note:
    """Build a note. Beat 5 at 120 BPM is hit exactly 2.0 seconds in."""
    if screen is None:
        screen = pygame.Surface((1200, 900))
    return Note(lane, beat, length, bpm, screen, speed, line_y)


class TestApproachTime(unittest.TestCase):
    def test_has_a_time_for_each_speed_from_1_to_10(self):
        self.assertEqual(sorted(APPROACH_TIME, key=int), [str(i) for i in range(1, 11)])

    def test_higher_speed_means_a_shorter_approach(self):
        times = [APPROACH_TIME[str(i)] for i in range(1, 11)]
        self.assertEqual(times, sorted(times, reverse=True))


class TestInit(unittest.TestCase):
    def test_stores_the_given_values(self):
        note = make_note(lane=2, beat=7, length=1.5, bpm=140)
        self.assertEqual(note.lane, 2)
        self.assertEqual(note.beat, 7)
        self.assertEqual(note.length, 1.5)
        self.assertEqual(note.bpm, 140)

    def test_hit_time_comes_from_beat_and_bpm(self):
        note = make_note(beat=5, bpm=120)
        self.assertEqual(note.hit_time, beat_to_seconds(5, 120))
        self.assertEqual(note.hit_time, 2.0)

    def test_starts_inactive(self):
        self.assertFalse(make_note().active)

    def test_uses_the_resized_note_image(self):
        note = make_note()
        self.assertIs(note.image, NOTE_RESIZED)
        self.assertEqual(note.image.get_size(), (100, 100))

    def test_starts_at_the_spawn_height_in_its_lane(self):
        for lane in range(4):
            with self.subTest(lane=lane):
                note = make_note(lane=lane)
                x = note.lane_locations[lane]
                self.assertEqual(note.start_pos, (x, Note.SPAWN_Y))
                self.assertEqual(note.rect.center, (x, Note.SPAWN_Y))
                self.assertEqual(note.world_position, Note.SPAWN_Y)

    def test_end_position_is_on_the_judgement_line(self):
        note = make_note(lane=1, line_y=700)
        self.assertEqual(note.end_pos, (note.lane_locations[1], 700))

    def test_lanes_go_left_to_right(self):
        xs = make_note().lane_locations
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len(set(xs)), 4)

    def test_is_a_pygame_sprite(self):
        note = make_note()
        group = pygame.sprite.Group(note)
        self.assertIsInstance(note, pygame.sprite.Sprite)
        self.assertIn(note, group)

    def test_invalid_lane_raises(self):
        with self.assertRaises(IndexError):
            make_note(lane=4)


class TestSpeed(unittest.TestCase):
    def test_speed_covers_the_fall_distance_in_the_approach_time(self):
        for speed in range(1, 11):
            with self.subTest(speed=speed):
                note = make_note(speed=speed)
                distance = JUDGEMENT_LINE_Y - Note.SPAWN_Y
                self.assertAlmostEqual(
                    note.speed * APPROACH_TIME[str(speed)], distance
                )

    def test_default_speed_is_5(self):
        note = Note(0, 5, 0, 120, pygame.Surface((1200, 900)))
        self.assertEqual(note._approach_time, APPROACH_TIME["5"])

    def test_out_of_range_speeds_fall_back_to_speed_5(self):
        for speed in (0, -3, 11, 99):
            with self.subTest(speed=speed):
                note = make_note(speed=speed)
                self.assertEqual(note._approach_time, APPROACH_TIME["5"])

    def test_set_speed_changes_an_existing_note(self):
        note = make_note(speed=1)
        slow = note.speed
        note._set_speed(10)
        self.assertGreater(note.speed, slow)

    def test_higher_line_means_shorter_fall_and_lower_speed(self):
        near = make_note(line_y=400)
        far = make_note(line_y=800)
        self.assertLess(near.speed, far.speed)


class TestSetBpmAndBeat(unittest.TestCase):
    def test_set_bpm_updates_bpm_and_hit_time(self):
        note = make_note(beat=5, bpm=120)
        note._set_bpm(60)
        self.assertEqual(note.bpm, 60)
        self.assertEqual(note.hit_time, 4.0)

    def test_set_beat_updates_beat_and_hit_time(self):
        note = make_note(beat=5, bpm=120)
        note._set_beat(9)
        self.assertEqual(note.beat, 9)
        self.assertEqual(note.hit_time, 4.0)


class TestMovement(unittest.TestCase):
    def test_reaches_the_judgement_line_at_its_hit_time(self):
        note = make_note(beat=5, bpm=120)
        note.update_pos(note.hit_time)
        self.assertAlmostEqual(note.world_position, JUDGEMENT_LINE_Y)
        self.assertEqual(note.rect.centery, JUDGEMENT_LINE_Y)

    def test_spawns_one_approach_time_before_its_hit_time(self):
        note = make_note(beat=9, bpm=120, speed=5)
        note.update_pos(note.hit_time - APPROACH_TIME["5"])
        self.assertAlmostEqual(note.world_position, Note.SPAWN_Y)

    def test_falls_down_the_screen_over_time(self):
        note = make_note(beat=9, bpm=120)
        ys = []
        for t in (1.0, 2.0, 3.0, 4.0):
            note.update_pos(t)
            ys.append(note.rect.centery)
        self.assertEqual(ys, sorted(ys))
        self.assertEqual(len(set(ys)), 4)

    def test_is_above_the_line_before_and_below_it_after(self):
        note = make_note(beat=5, bpm=120)
        note.update_pos(note.hit_time - 0.5)
        self.assertLess(note.rect.centery, JUDGEMENT_LINE_Y)
        note.update_pos(note.hit_time + 0.5)
        self.assertGreater(note.rect.centery, JUDGEMENT_LINE_Y)

    def test_stays_in_its_lane_while_moving(self):
        for lane in range(4):
            with self.subTest(lane=lane):
                note = make_note(lane=lane)
                note.update_pos(1.0)
                self.assertEqual(note.rect.centerx, note.lane_locations[lane])

    def test_get_new_position_returns_the_whole_pixel_position(self):
        note = make_note(beat=5, bpm=120)
        y = note._get_new_position(1.0)
        self.assertIsInstance(y, int)
        self.assertEqual(y, int(note.world_position))

    def test_faster_notes_are_further_from_the_line_at_the_same_moment(self):
        slow = make_note(speed=1)
        fast = make_note(speed=10)
        slow.update_pos(slow.hit_time - 1.0)
        fast.update_pos(fast.hit_time - 1.0)
        self.assertLess(fast.world_position, slow.world_position)

    def test_fall_speed_does_not_depend_on_bpm(self):
        # Both notes are hit at 4.0 seconds; one second earlier they
        # should be the same distance above the line.
        slow_bpm = make_note(beat=5, bpm=60)
        fast_bpm = make_note(beat=17, bpm=240)
        self.assertEqual(slow_bpm.hit_time, fast_bpm.hit_time)
        slow_bpm.update_pos(3.0)
        fast_bpm.update_pos(3.0)
        self.assertAlmostEqual(slow_bpm.world_position, fast_bpm.world_position)

    def test_changing_the_bpm_moves_the_hit_moment(self):
        note = make_note(beat=5, bpm=120)
        note._set_bpm(60)
        note.update_pos(4.0)  # the new hit time
        self.assertAlmostEqual(note.world_position, JUDGEMENT_LINE_Y)


class TestDraw(unittest.TestCase):
    def test_inactive_note_is_not_drawn(self):
        screen = MagicMock()
        note = make_note(screen=screen)
        note.draw()
        screen.blit.assert_not_called()

    def test_active_note_is_drawn_at_its_position(self):
        screen = MagicMock()
        note = make_note(screen=screen)
        note.active = True
        note.update_pos(1.0)
        note.draw()
        screen.blit.assert_called_once_with(note.image, note.rect)