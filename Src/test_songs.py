import os

# Headless pygame: must be set before pygame is imported.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from itertools import chain, repeat
from unittest.mock import MagicMock, patch

import pygame

import song as song_module  # <-- adjust if your file is named differently

SCREEN_SIZE = (1200, 900)
JUDGEMENT_Y = int(SCREEN_SIZE[1] * 0.8)  # 720, matches Song.__init__

CHART_DATA = {"audio": "audio/track.ogg", "bpm": 120}
CHART_NOTES = [
    {"lane": 0, "beat": 1, "length": 0},
    {"lane": 1, "beat": 2, "length": 0},
    {"lane": 3, "beat": 3, "length": 2},
]


def setUpModule():
    pygame.init()
    pygame.display.set_mode(SCREEN_SIZE)


def tearDownModule():
    pygame.quit()


class FakeNote(pygame.sprite.Sprite):
    """Minimal stand-in for note.Note (same constructor signature)."""

    def __init__(self, lane, beat, length, bpm, screen, speed, hit_y):
        super().__init__()
        self.lane = lane
        self.beat = beat
        self.length = length
        self.bpm = bpm
        self.screen = screen
        self.speed = speed
        self.hit_y = hit_y
        self.image = pygame.Surface((10, 10))
        self.rect = self.image.get_rect()
        self.active = False
        self.world_position = 0
        self.start_pos = (0, 0)
        self.accuracy = "good"  # what the patched get_accuracy reports
        self.update_calls = []

    def update_pos(self, current_time):
        self.update_calls.append(current_time)


def make_fake_judgement_line(*args, **kwargs):
    line = MagicMock()
    line.image = pygame.Surface((SCREEN_SIZE[0], 10))
    line.rect = line.image.get_rect(center=(SCREEN_SIZE[0] // 2, JUDGEMENT_Y))
    return line


class SongTestCase(unittest.TestCase):
    """Patches every collaborator so Song is tested in isolation."""

    def setUp(self):
        self.screen = pygame.display.get_surface()

        self.mocks = {}
        targets = {
            "get_chart_data": dict(return_value=dict(CHART_DATA)),
            "get_chart_notes": dict(return_value=[dict(n) for n in CHART_NOTES]),
            "find_song": dict(return_value="resolved/track.ogg"),
            "get_accuracy": dict(side_effect=lambda note, t: note.accuracy),
            "Note": dict(new=FakeNote),
            "JudgementLine": dict(side_effect=make_fake_judgement_line),
            "Score": dict(),
            "ScoreHUD": dict(),
            "Button": dict(side_effect=lambda *a, **k: MagicMock()),
        }
        for name, kwargs in targets.items():
            patcher = patch.object(song_module, name, **kwargs)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

        # Avoid real frame-rate sleeping and real screen flips.
        clock_patcher = patch.object(song_module.Song, "clock")
        self.clock = clock_patcher.start()
        self.addCleanup(clock_patcher.stop)

        flip_patcher = patch("pygame.display.flip")
        self.flip = flip_patcher.start()
        self.addCleanup(flip_patcher.stop)

    def make_song(self, **kwargs):
        return song_module.Song(self.screen, **kwargs)

    def add_note(self, s, lane=0, y=100, accuracy="good", active=True):
        note = FakeNote(lane, 0, 0, 120, self.screen, 5, JUDGEMENT_Y)
        note.rect.y = y
        note.accuracy = accuracy
        note.active = active
        s.notes.add(note)
        if active:
            s.active_notes.add(note)
        return note

    @staticmethod
    def key_event(key):
        return pygame.event.Event(pygame.KEYDOWN, key=key)


class TestInit(SongTestCase):
    def test_normal_init_sets_attributes(self):
        s = self.make_song(
            song="X", difficulty="hard", note_speed=7, volume=0.8, offset=0.25
        )
        self.assertEqual(s.bpm, 120)
        self.assertEqual(s.difficulty, "hard")
        self.assertEqual(s.volume, 0.8)
        self.assertEqual(s.offset, 0.25)
        self.assertFalse(s.paused)
        self.assertFalse(s.stopped)
        self.assertIsNone(s.channel)
        self.assertEqual(s.song, "resolved/track.ogg")
        self.mocks["get_chart_data"].assert_called_once_with("X")
        self.mocks["find_song"].assert_called_once_with("audio/track.ogg")
        self.mocks["get_chart_notes"].assert_called_once_with(s.chart_file, "hard")
        self.mocks["Score"].assert_called_once()
        self.mocks["ScoreHUD"].assert_called_once_with(self.screen)

    def test_judgement_line_is_placed_at_80_percent_height(self):
        s = self.make_song()
        self.assertEqual(s.judgement_line.rect.centery, JUDGEMENT_Y)

    def test_notes_are_created_from_chart(self):
        s = self.make_song(note_speed=7)
        notes = sorted(s.notes.sprites(), key=lambda n: n.beat)
        self.assertEqual(len(notes), len(CHART_NOTES))
        for note, data in zip(notes, CHART_NOTES):
            self.assertEqual(note.lane, data["lane"])
            self.assertEqual(note.beat, data["beat"])
            self.assertEqual(note.length, data["length"])
            self.assertEqual(note.bpm, 120)
            self.assertEqual(note.speed, 7)
            self.assertEqual(note.hit_y, JUDGEMENT_Y)
        self.assertEqual(len(s.active_notes), 0)

    def test_missing_chart_returns_early(self):
        self.mocks["get_chart_data"].return_value = None
        s = self.make_song()
        self.assertIsNone(s.chart_file)
        self.assertIsNone(s.song)
        self.assertFalse(hasattr(s, "score"))
        self.mocks["Score"].assert_not_called()

    def test_chart_without_audio_leaves_song_none(self):
        self.mocks["get_chart_data"].return_value = {"audio": None, "bpm": 100}
        s = self.make_song()
        self.assertIsNone(s.song)
        self.mocks["find_song"].assert_not_called()

    def test_missing_notes_returns_early(self):
        self.mocks["get_chart_notes"].return_value = None
        s = self.make_song()
        self.assertFalse(hasattr(s, "score"))
        self.mocks["Score"].assert_not_called()


class TestTimeAndNotes(SongTestCase):
    def test_get_current_time(self):
        s = self.make_song()
        s.start_time = 100.0
        with patch.object(song_module.time, "perf_counter", return_value=105.5):
            self.assertAlmostEqual(s._get_current_time(), 5.5)

    def test_check_active_notes_activates_spawned_notes_only(self):
        s = self.make_song()
        s.notes.empty()
        spawned = self.add_note(s, active=False)
        spawned.world_position, spawned.start_pos = 10, (0, 5)
        waiting = self.add_note(s, active=False)
        waiting.world_position, waiting.start_pos = 1, (0, 5)
        s.active_notes.add(waiting)  # stale entry should be cleared

        s.check_active_notes()

        self.assertTrue(spawned.active)
        self.assertFalse(waiting.active)
        self.assertIn(spawned, s.active_notes)
        self.assertNotIn(waiting, s.active_notes)

    def test_update_notes_passes_current_time_to_every_note(self):
        s = self.make_song()
        s.notes.empty()
        notes = [self.add_note(s, active=False) for _ in range(3)]
        s.current_time = 2.5

        s.update_notes()

        for note in notes:
            self.assertEqual(note.update_calls, [2.5])


class TestCheckMiss(SongTestCase):
    def setUp(self):
        super().setUp()
        self.s = self.make_song()
        self.s.notes.empty()
        self.s.current_time = 3.0

    def test_note_past_line_with_miss_is_removed_and_scored(self):
        note = self.add_note(self.s, y=JUDGEMENT_Y + 80, accuracy="miss")

        self.s.check_miss()

        self.s.score.add_hit.assert_called_once_with("miss")
        self.assertFalse(note.active)
        self.assertNotIn(note, self.s.active_notes)
        self.assertNotIn(note, self.s.notes)

    def test_note_above_line_is_kept_even_if_accuracy_is_miss(self):
        note = self.add_note(self.s, y=100, accuracy="miss")

        self.s.check_miss()

        self.s.score.add_hit.assert_not_called()
        self.assertIn(note, self.s.notes)
        self.assertIn(note, self.s.active_notes)

    def test_note_past_line_but_still_hittable_is_kept(self):
        note = self.add_note(self.s, y=JUDGEMENT_Y + 1, accuracy="good")

        self.s.check_miss()

        self.s.score.add_hit.assert_not_called()
        self.assertIn(note, self.s.active_notes)

    def test_multiple_misses_are_each_counted(self):
        for _ in range(3):
            self.add_note(self.s, y=JUDGEMENT_Y + 100, accuracy="miss")

        self.s.check_miss()

        self.assertEqual(self.s.score.add_hit.call_count, 3)
        self.assertEqual(len(self.s.active_notes), 0)


class TestCheckInput(SongTestCase):
    def setUp(self):
        super().setUp()
        self.s = self.make_song()
        self.s.notes.empty()
        self.s.current_time = 1.0
        self.s.running = True

    def press(self, key):
        with patch("pygame.event.get", return_value=[self.key_event(key)]):
            self.s._check_input()

    def test_each_key_hits_its_lane(self):
        keys = {
            pygame.K_d: 0,
            pygame.K_f: 1,
            pygame.K_j: 2,
            pygame.K_k: 3,
        }
        for key, lane in keys.items():
            with self.subTest(key=pygame.key.name(key)):
                self.s.score.reset_mock()
                note = self.add_note(self.s, lane=lane)

                self.press(key)

                self.s.score.score_hit.assert_called_once_with(note, 1.0)
                self.assertFalse(note.active)
                self.assertNotIn(note, self.s.notes)
                self.assertNotIn(note, self.s.active_notes)

    def test_wrong_lane_does_not_hit(self):
        note = self.add_note(self.s, lane=2)

        self.press(pygame.K_d)  # lane 0

        self.s.score.score_hit.assert_not_called()
        self.assertIn(note, self.s.active_notes)

    def test_no_notes_means_no_hit(self):
        self.press(pygame.K_f)
        self.s.score.score_hit.assert_not_called()

    def test_unmapped_key_is_ignored(self):
        note = self.add_note(self.s, lane=0)

        self.press(pygame.K_SPACE)

        self.s.score.score_hit.assert_not_called()
        self.assertFalse(self.s.paused)
        self.assertIn(note, self.s.active_notes)

    def test_lowest_note_on_screen_is_hit_first(self):
        high = self.add_note(self.s, lane=0, y=100)
        low = self.add_note(self.s, lane=0, y=400)

        self.press(pygame.K_d)

        self.s.score.score_hit.assert_called_once_with(low, 1.0)
        self.assertNotIn(low, self.s.notes)
        self.assertIn(high, self.s.notes)

    def test_notes_that_are_already_a_miss_cannot_be_hit(self):
        note = self.add_note(self.s, lane=0, accuracy="miss")

        self.press(pygame.K_d)

        self.s.score.score_hit.assert_not_called()
        self.assertIn(note, self.s.active_notes)

    def test_escape_pauses(self):
        self.press(pygame.K_ESCAPE)
        self.assertTrue(self.s.paused)
        self.s.score.score_hit.assert_not_called()

    def test_quit_event_stops_game(self):
        with patch("pygame.event.get", return_value=[pygame.event.Event(pygame.QUIT)]), \
                patch("pygame.quit") as quit_mock:
            self.s._check_input()

        self.assertFalse(self.s.running)
        quit_mock.assert_called_once()


class TestPause(SongTestCase):
    def setUp(self):
        super().setUp()
        self.s = self.make_song()
        self.s.channel = MagicMock()
        self.s.start_time = 100.0
        self.s.paused = True
        self.s.btn_resume = MagicMock()
        self.s.btn_resume.is_clicked.return_value = False
        self.s.btn_quit_song = MagicMock()
        self.s.btn_quit_song.is_clicked.return_value = False

    def run_pause(self, events):
        # perf_counter is read exactly twice: pause start and pause end.
        with patch("pygame.event.get", return_value=events), \
                patch.object(song_module.time, "perf_counter", side_effect=[200.0, 205.0]):
            self.s._pause()

    def test_escape_resumes_and_shifts_start_time(self):
        self.run_pause([self.key_event(pygame.K_ESCAPE)])

        self.assertFalse(self.s.paused)
        self.assertFalse(self.s.stopped)
        self.s.channel.pause.assert_called_once()
        self.s.channel.unpause.assert_called_once()
        # 5 seconds were spent paused, so the song clock shifts by 5.
        self.assertAlmostEqual(self.s.start_time, 105.0)

    def test_resume_button_resumes(self):
        self.s.btn_resume.is_clicked.return_value = True

        self.run_pause([pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(0, 0), button=1)])

        self.assertFalse(self.s.paused)
        self.assertFalse(self.s.stopped)
        self.s.channel.unpause.assert_called_once()

    def test_quit_button_stops_song_without_unpausing_audio(self):
        self.s.btn_quit_song.is_clicked.return_value = True

        self.run_pause([pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(0, 0), button=1)])

        self.assertFalse(self.s.paused)
        self.assertTrue(self.s.stopped)
        self.s.channel.pause.assert_called_once()
        self.s.channel.unpause.assert_not_called()

    def test_pause_works_without_a_channel(self):
        self.s.channel = None
        self.run_pause([self.key_event(pygame.K_ESCAPE)])
        self.assertFalse(self.s.paused)


class TestDraw(SongTestCase):
    def test_draw_renders_hud_and_flips_display(self):
        s = self.make_song()

        s.draw()

        s.hud.draw.assert_called_once_with(s.score)
        self.flip.assert_called_once()


class TestPlay(SongTestCase):
    def setUp(self):
        super().setUp()
        sound_patcher = patch("pygame.mixer.Sound")
        self.sound_cls = sound_patcher.start()
        self.addCleanup(sound_patcher.stop)
        self.sound = self.sound_cls.return_value
        self.sound.get_length.return_value = 1.0
        self.channel = self.sound.play.return_value

    def stub_loop_methods(self, s):
        s.update_notes = MagicMock()
        s._check_input = MagicMock()
        s.check_miss = MagicMock()
        s.draw = MagicMock()

    def test_play_returns_immediately_without_chart(self):
        self.mocks["get_chart_data"].return_value = None
        s = self.make_song()
        s.play()  # must not raise
        self.sound_cls.assert_not_called()

    def test_play_returns_immediately_without_notes(self):
        self.mocks["get_chart_notes"].return_value = None
        s = self.make_song()
        s.play()
        self.sound_cls.assert_not_called()

    def test_play_starts_audio_and_runs_until_song_ends(self):
        s = self.make_song(volume=0.3)
        self.stub_loop_methods(s)

        # start_time=0.0, then loop reads 0.5 and 1.5 (>= song length of 1.0).
        with patch.object(song_module.time, "perf_counter", side_effect=[0.0, 0.5, 1.5]):
            s.play()

        self.sound_cls.assert_called_once_with("resolved/track.ogg")
        self.channel.set_volume.assert_called_once_with(0.3)
        self.assertEqual(s.song_length, 1.0)
        self.assertEqual(s.update_notes.call_count, 2)
        self.assertEqual(s.check_miss.call_count, 2)
        self.assertEqual(s.draw.call_count, 2)

    def test_offset_ends_song_earlier(self):
        s = self.make_song(offset=0.9)
        self.stub_loop_methods(s)

        # (0 + 0.9) < 1.0 so the first iteration runs; then 0.1 + 0.9 >= 1.0.
        with patch.object(song_module.time, "perf_counter", side_effect=[0.0, 0.1]):
            s.play()

        self.assertEqual(s.update_notes.call_count, 1)

    def test_quitting_from_pause_menu_ends_loop_before_drawing(self):
        s = self.make_song()
        self.stub_loop_methods(s)
        s.song_length = 10.0
        self.sound.get_length.return_value = 10.0

        def open_menu():
            s.paused = True

        def quit_from_menu():
            s.stopped = True
            s.paused = False

        s._check_input.side_effect = open_menu
        s._pause = MagicMock(side_effect=quit_from_menu)

        with patch.object(
            song_module.time, "perf_counter", side_effect=chain([0.0], repeat(0.1))
        ):
            s.play()

        s._pause.assert_called_once()
        s.check_miss.assert_not_called()
        s.draw.assert_not_called()

    def test_quit_event_exits_loop(self):
        s = self.make_song()
        self.stub_loop_methods(s)
        self.sound.get_length.return_value = 10.0

        def window_closed():
            s.running = False

        s._check_input.side_effect = window_closed

        with patch.object(
            song_module.time, "perf_counter", side_effect=chain([0.0], repeat(0.1))
        ):
            s.play()

        self.assertEqual(s.update_notes.call_count, 1)
        