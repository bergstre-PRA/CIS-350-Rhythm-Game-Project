import importlib
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

EDITOR_MODULE = "editor"

_here = os.path.dirname(os.path.abspath(__file__))
for _p in (_here, os.path.dirname(_here)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# --------------------------------------------------------------------------- #
# Test doubles
# --------------------------------------------------------------------------- #
APPROACH_TIME = {str(i): 3.0 / i for i in range(1, 11)}


def fake_beat_to_seconds(beat, bpm):
    # Beats are 1-indexed in the editor (beat 1 == time 0).
    return (beat - 1) * 60 / bpm


def fake_seconds_to_beat(seconds, bpm):
    return seconds * bpm / 60 + 1


class FakeNote(pygame.sprite.Sprite):
    def __init__(self, lane, beat, length, bpm, screen, speed, judgement_y):
        super().__init__()
        self.lane = lane
        self.beat = beat
        self.length = length
        self.bpm = bpm
        self.speed = speed
        self.image = pygame.Surface((10, 10))
        self.rect = self.image.get_rect(topleft=(240 + lane * 180, 0))
        self.world_position = 0
        self.last_update_time = None

    def update_pos(self, playback_time):
        self.last_update_time = playback_time

    def _set_bpm(self, bpm):
        self.bpm = bpm

    def _set_speed(self, speed):
        self.speed = speed

    def _set_beat(self, beat):
        self.beat = beat


class FakeJudgementLine(pygame.sprite.Sprite):
    def __init__(self, color, width, height, centerx, centery):
        super().__init__()
        self.image = pygame.Surface((width, height))
        self.image.fill(color)
        self.rect = self.image.get_rect(center=(centerx, centery))


class FakeButton:
    def __init__(self, x, y, w, h, text, color, hover_color, font):
        self.rect = pygame.Rect(x, y, w, h)
        self.text = text
        self.color = color
        self.hover_color = hover_color
        self.font = font

    def is_clicked(self, event):
        return (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )

    def draw(self, screen):
        pass


def build_stub_modules(songs_dir: Path) -> dict:
    charts = types.ModuleType("charts")
    charts.beat_to_seconds = fake_beat_to_seconds
    charts.seconds_to_beat = fake_seconds_to_beat
    charts.get_chart_notes = lambda chart_file, difficulty: chart_file["charts"].get(difficulty)
    charts.get_chart_data = lambda filename: None
    charts.save_chart_file = lambda chart_file: None
    charts.find_song = lambda name: None
    charts.ChartNote = dict
    charts.ChartFile = dict
    charts.SONGS_DIR = songs_dir

    button = types.ModuleType("button")
    button.Button = FakeButton

    note = types.ModuleType("note")
    note.Note = FakeNote
    note.APPROACH_TIME = APPROACH_TIME

    judgement = types.ModuleType("judgement")
    judgement.JudgementLine = FakeJudgementLine

    tk = types.ModuleType("tkinter")
    tk.filedialog = mock.MagicMock()

    return {
        "charts": charts,
        "button": button,
        "note": note,
        "judgement": judgement,
        "tkinter": tk,
    }


# --------------------------------------------------------------------------- #
# Module-level setup / teardown
# --------------------------------------------------------------------------- #
editor_mod = None
_module_patcher = None
_module_tmp = None


def setUpModule():
    global editor_mod, _module_patcher, _module_tmp
    pygame.init()
    pygame.display.set_mode((1200, 900))

    _module_tmp = tempfile.mkdtemp()
    songs_dir = Path(_module_tmp) / "songs"
    songs_dir.mkdir()

    _module_patcher = mock.patch.dict(sys.modules, build_stub_modules(songs_dir))
    _module_patcher.start()
    sys.modules.pop(EDITOR_MODULE, None)  # force a fresh import against the stubs
    editor_mod = importlib.import_module(EDITOR_MODULE)


def tearDownModule():
    _module_patcher.stop()  # restores sys.modules (also removes the stubbed editor import)
    pygame.quit()
    shutil.rmtree(_module_tmp, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Base test case
# --------------------------------------------------------------------------- #
class EditorTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

        music_patcher = mock.patch.object(pygame.mixer, "music")
        self.music = music_patcher.start()
        self.addCleanup(music_patcher.stop)

        self.screen = pygame.display.get_surface()
        self.editor = editor_mod.Editor(self.screen)
        self.editor.chartFile = {
            "filename": "test_song",
            "display_name": "Test Song",
            "audio": None,
            "bpm": 120,
            "beats": 4,
            "charts": {},
        }
        self.editor.audio = None
        self.editor._change_difficulty("easy")
        self.editor._update_note_speed(self.editor.note_speed)
        self.editor._init_ui()
        # Fixed scale so pixel/beat maths in tests is easy to reason about.
        self.editor.pixels_per_beat = 100

    # ---- helpers ---------------------------------------------------------- #
    def click(self, pos, button=1):
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button)
        with mock.patch("pygame.mouse.get_pos", return_value=pos):
            self.editor._handle_event(event)

    def click_button(self, btn):
        self.click(btn.rect.center)

    def add_note(self, beat, lane):
        self.editor._add_note(beat, lane)
        return next(n for n in self.editor.notes if n.beat == beat and n.lane == lane)

    def select_note(self, beat=2.5, lane=0):
        note = self.add_note(beat, lane)
        self.editor.note_selected = note
        self.editor._update_note_buttons()
        return note

    def expected_pixels_per_beat(self):
        e = self.editor
        return (e.playback_line.rect.centery + 70) / (
            editor_mod.APPROACH_TIME[str(e.note_speed)] * e.chartFile["bpm"] / 60
        )


def key_event(char="", key=None):
    return pygame.event.Event(
        pygame.KEYDOWN, key=key if key is not None else (ord(char) if char else 0), unicode=char
    )


RETURN = key_event(key=pygame.K_RETURN)
ESCAPE = key_event(key=pygame.K_ESCAPE)
BACKSPACE = key_event(key=pygame.K_BACKSPACE)


# --------------------------------------------------------------------------- #
# Construction
# --------------------------------------------------------------------------- #
class TestInit(EditorTestCase):
    def test_defaults(self):
        fresh = editor_mod.Editor(self.screen)
        self.assertEqual(fresh.selected_snap, "1/4")
        self.assertEqual(fresh.note_speed, 5)
        self.assertEqual(fresh._playback_beat, 1)
        self.assertEqual(fresh._playback_time, 0)
        self.assertFalse(fresh.playing)

    def test_lanes_tile_the_timeline_pane(self):
        lanes = self.editor.lanes
        self.assertEqual(len(lanes), 4)
        self.assertEqual(lanes[0].left, self.editor.timeline_pane.left)
        self.assertEqual(lanes[-1].right, self.editor.timeline_pane.right)
        for a, b in zip(lanes, lanes[1:]):
            self.assertEqual(a.right, b.left)

    def test_playback_line_sits_at_80_percent_height(self):
        self.assertEqual(self.editor.playback_line.rect.centery, 720)
        self.assertEqual(self.editor.playback_line.rect.centerx, self.editor.timeline_pane.centerx)

    def test_render_text_positions_rect_with_kwargs(self):
        surf, rect = self.editor._render_text(self.editor.font_24, "hello", center=(100, 100))
        self.assertIsInstance(surf, pygame.Surface)
        self.assertEqual(rect.center, (100, 100))


# --------------------------------------------------------------------------- #
# Snap
# --------------------------------------------------------------------------- #
class TestSnap(EditorTestCase):
    def test_uses_selected_snap_by_default(self):
        self.assertEqual(self.editor.snap(), 0.25)

    def test_none_snap_returns_none(self):
        self.editor.selected_snap = "None"
        self.assertIsNone(self.editor.snap())

    def test_explicit_snap_overrides_selected(self):
        self.assertEqual(self.editor.snap("1/16"), 0.0625)
        self.assertEqual(self.editor.snap("1/8"), 0.125)
        self.assertEqual(self.editor.snap("1/2"), 0.5)

    def test_explicit_none_string_returns_none(self):
        self.assertIsNone(self.editor.snap("None"))


# --------------------------------------------------------------------------- #
# Playback position
# --------------------------------------------------------------------------- #
class TestPlaybackPosition(EditorTestCase):
    def test_beat_is_clamped_to_minimum_of_one(self):
        self.editor._update_playback_beat(-3)
        self.assertEqual(self.editor._playback_beat, 1)
        self.assertEqual(self.editor._playback_time, 0)

    def test_beat_snaps_to_nearest_selected_snap(self):
        self.editor._update_playback_beat(2.1)
        self.assertAlmostEqual(self.editor._playback_beat, 2.0)
        self.editor._update_playback_beat(2.2)
        self.assertAlmostEqual(self.editor._playback_beat, 2.25)

    def test_beat_not_snapped_when_snap_is_none(self):
        self.editor.selected_snap = "None"
        self.editor._update_playback_beat(2.123)
        self.assertAlmostEqual(self.editor._playback_beat, 2.123)

    def test_explicit_snap_overrides_selected_snap(self):
        self.editor._update_playback_beat(2.6, "1/2")
        self.assertAlmostEqual(self.editor._playback_beat, 2.5)
        self.editor._update_playback_beat(2.26, "None")
        self.assertAlmostEqual(self.editor._playback_beat, 2.26)

    def test_time_is_kept_in_sync_with_beat(self):
        self.editor._update_playback_beat(5)
        self.assertAlmostEqual(
            self.editor._playback_time, editor_mod.beat_to_seconds(5, 120)
        )

    def test_time_is_clamped_to_zero(self):
        self.editor._update_playback_time(-4)
        self.assertEqual(self.editor._playback_time, 0)
        self.assertAlmostEqual(self.editor._playback_beat, editor_mod.seconds_to_beat(0, 120))

    def test_time_is_rounded_to_six_decimals(self):
        self.editor._update_playback_time(1.23456789)
        self.assertEqual(self.editor._playback_time, 1.234568)

    def test_beat_is_kept_in_sync_with_time(self):
        self.editor._update_playback_time(1.0)
        self.assertAlmostEqual(self.editor._playback_beat, editor_mod.seconds_to_beat(1.0, 120))


class TestPlayStep(EditorTestCase):
    def test_updates_time_from_clock_when_playing(self):
        self.editor.playing = True
        self.editor.playback_start = 10.0
        with mock.patch.object(editor_mod, "perf_counter", return_value=12.5):
            self.editor.play_step()
        self.assertAlmostEqual(self.editor._playback_time, 2.5)
        self.assertAlmostEqual(self.editor._playback_beat, editor_mod.seconds_to_beat(2.5, 120))

    def test_does_nothing_when_paused(self):
        self.editor._update_playback_time(1.0)
        with mock.patch.object(editor_mod, "perf_counter", return_value=99.0):
            self.editor.play_step()
        self.assertEqual(self.editor._playback_time, 1.0)


# --------------------------------------------------------------------------- #
# Note speed / scale
# --------------------------------------------------------------------------- #
class TestNoteSpeed(EditorTestCase):
    def test_valid_speed_is_applied(self):
        self.editor._update_note_speed(8)
        self.assertEqual(self.editor.note_speed, 8)

    def test_out_of_range_speed_is_ignored(self):
        for bad in (0, 11, -1, 100):
            with self.subTest(value=bad):
                self.editor._update_note_speed(bad)
                self.assertEqual(self.editor.note_speed, 5)

    def test_boundary_speeds_are_accepted(self):
        for ok in (1, 10):
            with self.subTest(value=ok):
                self.editor._update_note_speed(ok)
                self.assertEqual(self.editor.note_speed, ok)

    def test_pixels_per_beat_formula(self):
        self.editor._update_note_speed(7)
        self.assertAlmostEqual(self.editor.pixels_per_beat, self.expected_pixels_per_beat())

    def test_doubling_bpm_halves_pixels_per_beat(self):
        self.editor._update_note_speed(5)
        before = self.editor.pixels_per_beat
        self.editor.chartFile["bpm"] = 240
        self.editor._update_note_speed(5)
        self.assertAlmostEqual(self.editor.pixels_per_beat, before / 2)


# --------------------------------------------------------------------------- #
# Validators
# --------------------------------------------------------------------------- #
class TestValidators(EditorTestCase):
    def test_is_pos_float(self):
        cases = {
            "0": True, "1": True, "1.5": True, "0.001": True, "1e3": True,
            "-1": False, "-0.5": False, "abc": False, "": False, "1.2.3": False, "nan": False,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.editor._is_pos_float(text), expected)

    def test_is_pos_int(self):
        cases = {
            "0": True, "7": True, "120": True,
            "-1": False, "1.5": False, "abc": False, "": False, "1e3": False,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.editor._is_pos_int(text), expected)


# --------------------------------------------------------------------------- #
# Cursor and screen geometry
# --------------------------------------------------------------------------- #
class TestCursorAndGeometry(EditorTestCase):
    def test_cursor_at_playback_line_is_playback_beat(self):
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 720)):
            self.assertAlmostEqual(self.editor._get_cursor_beat(), 1.0)

    def test_cursor_above_line_is_later_in_the_song(self):
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 620)):
            self.assertAlmostEqual(self.editor._get_cursor_beat(), 2.0)

    def test_cursor_below_line_is_earlier_in_the_song(self):
        self.editor._update_playback_beat(5)
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 820)):
            self.assertAlmostEqual(self.editor._get_cursor_beat(), 4.0)

    def test_cursor_snaps(self):
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 610)):  # raw beat 2.1
            self.assertAlmostEqual(self.editor._get_cursor_beat(), 2.0)

    def test_cursor_does_not_snap_when_snap_is_none(self):
        self.editor.selected_snap = "None"
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 610)):
            self.assertAlmostEqual(self.editor._get_cursor_beat(), 2.1)

    def test_cursor_time_matches_cursor_beat(self):
        with mock.patch("pygame.mouse.get_pos", return_value=(500, 595)):  # beat 2.25
            beat = self.editor._get_cursor_beat()
            self.assertAlmostEqual(
                self.editor._get_cursor_time(), editor_mod.beat_to_seconds(beat, 120)
            )

    def test_beat_to_pos(self):
        self.assertEqual(self.editor._beat_to_pos(1), 720)
        self.assertEqual(self.editor._beat_to_pos(2), 620)
        self.assertEqual(self.editor._beat_to_pos(0), 820)

    def test_beat_to_pos_follows_playback_position(self):
        self.editor._update_playback_beat(3)
        self.assertEqual(self.editor._beat_to_pos(3), 720)
        self.assertEqual(self.editor._beat_to_pos(4), 620)

    def test_measure_lines_cover_visible_area(self):
        with mock.patch("pygame.draw.rect") as draw_rect:
            self.editor._render_measure_lines()
        # beats 2..8 are at y = 620, 520, ... 20; beat 9 would be off-screen
        self.assertEqual(draw_rect.call_count, 7)
        first_rect = draw_rect.call_args_list[0].args[2]
        self.assertEqual(first_rect, pygame.Rect(240, 618, 720, 4))

    def test_measure_lines_start_after_current_beat(self):
        self.editor._update_playback_beat(2.5)
        with mock.patch("pygame.draw.rect") as draw_rect:
            self.editor._render_measure_lines()
        first_rect = draw_rect.call_args_list[0].args[2]
        self.assertEqual(first_rect.y, 668)  # beat 3 -> y 670, minus half the line height


# --------------------------------------------------------------------------- #
# Note management
# --------------------------------------------------------------------------- #
class TestNoteManagement(EditorTestCase):
    def test_add_note(self):
        self.editor._add_note(2, 1)
        self.assertEqual(len(self.editor.notes), 1)
        note = next(iter(self.editor.notes))
        self.assertEqual((note.beat, note.lane, note.length), (2, 1, 0))

    def test_cannot_add_note_before_beat_one(self):
        self.editor._add_note(0.75, 0)
        self.assertEqual(len(self.editor.notes), 0)

    def test_can_add_note_exactly_on_beat_one(self):
        self.editor._add_note(1, 0)
        self.assertEqual(len(self.editor.notes), 1)

    def test_duplicate_beat_and_lane_is_rejected(self):
        self.editor._add_note(2, 1)
        self.editor._add_note(2, 1)
        self.assertEqual(len(self.editor.notes), 1)

    def test_same_beat_different_lane_is_allowed(self):
        self.editor._add_note(2, 1)
        self.editor._add_note(2, 2)
        self.assertEqual(len(self.editor.notes), 2)

    def test_same_lane_different_beat_is_allowed(self):
        self.editor._add_note(2, 1)
        self.editor._add_note(3, 1)
        self.assertEqual(len(self.editor.notes), 2)

    def test_delete_note_removes_only_that_note(self):
        keep = self.add_note(2, 0)
        gone = self.add_note(3, 1)
        self.editor._delete_note(gone)
        self.assertEqual(list(self.editor.notes), [keep])

    def test_delete_none_is_a_noop(self):
        self.add_note(2, 0)
        self.editor._delete_note(None)
        self.assertEqual(len(self.editor.notes), 1)

    def test_set_notes_builds_notes_from_chart(self):
        self.editor.chartFile["charts"]["easy"] = [
            {"lane": 0, "beat": 2, "length": 0},
            {"lane": 3, "beat": 4.5, "length": 1.5},
        ]
        self.assertTrue(self.editor._set_notes("easy"))
        notes = sorted(self.editor.notes, key=lambda n: n.beat)
        self.assertEqual([(n.lane, n.beat, n.length) for n in notes], [(0, 2, 0), (3, 4.5, 1.5)])
        self.assertTrue(all(n.bpm == 120 and n.speed == 5 for n in notes))

    def test_set_notes_returns_false_for_unknown_difficulty(self):
        existing = self.add_note(2, 0)
        self.assertFalse(self.editor._set_notes("expert"))
        self.assertEqual(list(self.editor.notes), [existing])

    def test_update_chart_writes_notes_to_chart_file(self):
        self.add_note(2, 0)
        self.add_note(3.5, 2)
        self.editor._update_chart()
        chart = self.editor.chartFile["charts"]["easy"]
        self.assertCountEqual(
            chart,
            [
                {"beat": 2, "length": 0, "lane": 0},
                {"beat": 3.5, "length": 0, "lane": 2},
            ],
        )
        self.assertIs(self.editor.current_chart, chart)

    def test_update_chart_replaces_rather_than_appends(self):
        self.add_note(2, 0)
        self.editor._update_chart()
        self.editor._update_chart()
        self.assertEqual(len(self.editor.chartFile["charts"]["easy"]), 1)

    def test_update_notes_pushes_playback_time_to_every_note(self):
        a, b = self.add_note(2, 0), self.add_note(3, 1)
        self.editor._update_playback_time(1.5)
        self.editor._update_notes()
        self.assertEqual(a.last_update_time, 1.5)
        self.assertEqual(b.last_update_time, 1.5)


# --------------------------------------------------------------------------- #
# Difficulty
# --------------------------------------------------------------------------- #
class TestDifficulty(EditorTestCase):
    def test_changing_to_new_difficulty_creates_empty_chart(self):
        self.editor._change_difficulty("hard")
        self.assertEqual(self.editor.selected_difficulty, "hard")
        self.assertEqual(self.editor.chartFile["charts"]["hard"], [])
        self.assertEqual(len(self.editor.notes), 0)

    def test_changing_difficulty_resets_playback_and_selection(self):
        self.editor._update_playback_beat(10)
        self.editor.note_selected = self.add_note(2, 0)
        self.editor._change_difficulty("normal")
        self.assertEqual(self.editor._playback_beat, 1)
        self.assertIsNone(self.editor.note_selected)

    def test_clicking_difficulty_buttons_round_trips_notes(self):
        self.add_note(2, 1)

        self.click_button(self.editor.btn_hard)
        self.assertEqual(self.editor.selected_difficulty, "hard")
        self.assertEqual(len(self.editor.notes), 0)
        self.assertEqual(self.editor.btn_hard.color, (30, 30, 30))

        self.click_button(self.editor.btn_easy)
        self.assertEqual(self.editor.selected_difficulty, "easy")
        notes = list(self.editor.notes)
        self.assertEqual(len(notes), 1)
        self.assertEqual((notes[0].beat, notes[0].lane), (2, 1))

    def test_difficulty_cannot_change_while_playing(self):
        self.editor.playing = True
        self.click_button(self.editor.btn_hard)
        self.assertEqual(self.editor.selected_difficulty, "easy")


# --------------------------------------------------------------------------- #
# Button highlighting
# --------------------------------------------------------------------------- #
class TestButtonHighlighting(EditorTestCase):
    def test_selected_difficulty_is_highlighted(self):
        e = self.editor
        self.assertEqual(e.btn_easy.color, (30, 30, 30))
        self.assertEqual(e.btn_normal.color, e.pane_color)
        self.assertEqual(e.btn_hard.color, e.pane_color)

    def test_selected_snap_is_highlighted(self):
        e = self.editor
        e.selected_snap = "1/8"
        e._update_snap_buttons()
        self.assertEqual(e.btn_8.color, (30, 30, 30))
        self.assertEqual(e.btn_8.hover_color, (30, 30, 30))
        for other in (e.btn_none, e.btn_16, e.btn_4, e.btn_2):
            self.assertEqual(other.color, e.pane_color)
            self.assertEqual(other.hover_color, (100, 100, 100))

    def test_none_snap_button_highlight_is_case_insensitive(self):
        self.editor.selected_snap = "None"
        self.editor._update_snap_buttons()
        self.assertEqual(self.editor.btn_none.color, (30, 30, 30))

    def test_note_buttons_show_selected_note(self):
        note = self.select_note(beat=2.5, lane=2)
        note.length = 1.5
        self.editor._update_note_buttons()
        self.assertEqual(self.editor.btn_note_beat.text, "2.5")
        self.assertEqual(self.editor.btn_note_lane.text, "3")  # shown 1-indexed
        self.assertEqual(self.editor.btn_note_length.text, "1.5")

    def test_note_buttons_untouched_without_selection(self):
        self.editor._update_note_buttons()
        self.assertEqual(self.editor.btn_note_beat.text, "placeholder")


# --------------------------------------------------------------------------- #
# Text input
# --------------------------------------------------------------------------- #
class TestTextInput(EditorTestCase):
    def type_into(self, btn, events, condition=lambda s: True, **kwargs):
        with mock.patch("pygame.event.get", side_effect=[[e] for e in events]), \
                mock.patch.object(self.editor, "_draw"):
            return self.editor._text_input(btn, condition, **kwargs)

    def test_typing_builds_text(self):
        btn = self.editor.btn_bpm
        result = self.type_into(btn, [key_event("1"), key_event("2"), RETURN],
                                self.editor._is_pos_int, clear=True)
        self.assertEqual(result, "12")
        self.assertEqual(btn.text, "12")

    def test_without_clear_text_is_appended(self):
        btn = self.editor.btn_bpm
        btn.text = "5"
        result = self.type_into(btn, [key_event("1"), RETURN], self.editor._is_pos_int)
        self.assertEqual(result, "51")

    def test_characters_failing_condition_are_rejected(self):
        btn = self.editor.btn_beats
        result = self.type_into(btn, [key_event("1"), key_event("a"), key_event("2"), RETURN],
                                self.editor._is_pos_int, clear=True)
        self.assertEqual(result, "12")

    def test_backspace_removes_last_character(self):
        btn = self.editor.btn_beats
        result = self.type_into(btn, [key_event("1"), key_event("2"), BACKSPACE, RETURN],
                                self.editor._is_pos_int, clear=True)
        self.assertEqual(result, "1")

    def test_escape_restores_original_text(self):
        btn = self.editor.btn_name
        btn.text = "abc"
        result = self.type_into(btn, [key_event("x"), ESCAPE], clear=True)
        self.assertEqual(result, "abc")

    def test_invalid_final_value_reverts_to_previous_text(self):
        btn = self.editor.btn_beats
        btn.text = "7"
        result = self.type_into(btn, [RETURN], self.editor._is_pos_int, clear=True)
        self.assertEqual(result, "7")

    def test_strip_removes_leading_zeros(self):
        btn = self.editor.btn_bpm
        result = self.type_into(btn, [key_event("0"), key_event("0"), key_event("5"), RETURN],
                                self.editor._is_pos_int, clear=True, strip=True)
        self.assertEqual(result, "5")

    def test_strip_keeps_a_single_zero(self):
        btn = self.editor.btn_bpm
        result = self.type_into(btn, [key_event("0"), key_event("0"), RETURN],
                                self.editor._is_pos_int, clear=True, strip=True)
        self.assertEqual(result, "0")

    def test_button_is_highlighted_while_editing_and_restored_after(self):
        btn = self.editor.btn_name
        original = (btn.color, btn.hover_color)
        seen = []

        def condition(s):
            seen.append((btn.color, btn.hover_color))
            return True

        self.type_into(btn, [key_event("a"), RETURN], condition)
        self.assertEqual(seen[0], ((150, 150, 150), (150, 150, 150)))
        self.assertEqual((btn.color, btn.hover_color), original)

    def test_quit_event_stops_the_editor(self):
        btn = self.editor.btn_name
        self.type_into(btn, [pygame.event.Event(pygame.QUIT)])
        self.assertFalse(self.editor.running)


# --------------------------------------------------------------------------- #
# Event handling: toolbar / song / file buttons
# --------------------------------------------------------------------------- #
class TestSongControls(EditorTestCase):
    def test_restart_returns_to_beat_one(self):
        self.editor._update_playback_beat(6)
        self.click_button(self.editor.btn_restart)
        self.assertEqual(self.editor._playback_beat, 1)

    def test_end_jumps_to_last_note(self):
        for beat, lane in [(2, 0), (7.5, 1), (4, 2)]:
            self.add_note(beat, lane)
        self.click_button(self.editor.btn_end)
        self.assertAlmostEqual(self.editor._playback_beat, 7.5)

    def test_end_with_no_notes_goes_to_beat_one(self):
        self.editor._update_playback_beat(6)
        self.click_button(self.editor.btn_end)
        self.assertEqual(self.editor._playback_beat, 1)

    def test_play_without_audio_does_nothing(self):
        self.click_button(self.editor.btn_play)
        self.assertFalse(self.editor.playing)
        self.music.play.assert_not_called()

    def test_play_then_stop(self):
        self.editor.audio = "song.mp3"
        self.editor._update_playback_beat(3)
        expected_time = self.editor._playback_time
        self.add_note(4, 0)
        self.editor.note_selected = next(iter(self.editor.notes))

        with mock.patch.object(editor_mod, "perf_counter", return_value=100.0):
            self.click_button(self.editor.btn_play)

        self.assertTrue(self.editor.playing)
        self.music.play.assert_called_once()
        self.music.set_pos.assert_called_once_with(expected_time)
        self.assertAlmostEqual(self.editor.playback_start, 100.0 - expected_time)
        self.assertIsNone(self.editor.note_selected)
        self.assertEqual(self.editor.btn_play.color, (30, 30, 30))

        self.click_button(self.editor.btn_play)
        self.assertFalse(self.editor.playing)
        self.music.stop.assert_called_once()
        self.assertEqual(self.editor.btn_play.color, (150, 150, 150))

    def test_snap_buttons(self):
        for btn_name, expected in [("btn_16", "1/16"), ("btn_8", "1/8"), ("btn_2", "1/2"),
                                   ("btn_4", "1/4"), ("btn_none", "None")]:
            with self.subTest(button=btn_name):
                self.click_button(getattr(self.editor, btn_name))
                self.assertEqual(self.editor.selected_snap, expected)
                self.assertEqual(getattr(self.editor, btn_name).color, (30, 30, 30))

    def test_exit_button_stops_the_loop(self):
        self.editor.running = True
        self.click_button(self.editor.btn_exit)
        self.assertFalse(self.editor.running)

    def test_exit_method_stops_music(self):
        self.editor.running = True
        self.editor._exit()
        self.assertFalse(self.editor.running)
        self.music.stop.assert_called_once()

    def test_save_button_writes_chart_file(self):
        self.add_note(2, 0)
        with mock.patch.object(editor_mod, "save_chart_file") as save:
            self.click_button(self.editor.btn_save)
        save.assert_called_once_with(self.editor.chartFile)
        self.assertEqual(len(self.editor.chartFile["charts"]["easy"]), 1)

    def test_name_button(self):
        with mock.patch.object(self.editor, "_text_input", return_value="New Name") as ti:
            self.click_button(self.editor.btn_name)
        self.assertIs(ti.call_args.args[0], self.editor.btn_name)
        self.assertEqual(self.editor.chartFile["display_name"], "New Name")

    def test_beats_button(self):
        with mock.patch.object(self.editor, "_text_input", return_value="3"):
            self.click_button(self.editor.btn_beats)
        self.assertEqual(self.editor.chartFile["beats"], 3)

    def test_bpm_button_updates_chart_notes_scale_and_beat(self):
        a, b = self.add_note(2, 0), self.add_note(3, 1)
        self.editor._update_playback_beat(5)
        time_before = self.editor._playback_time

        with mock.patch.object(self.editor, "_text_input", return_value="90"):
            self.click_button(self.editor.btn_bpm)

        self.assertEqual(self.editor.chartFile["bpm"], 90.0)
        self.assertEqual((a.bpm, b.bpm), (90.0, 90.0))
        self.assertAlmostEqual(self.editor.pixels_per_beat, self.expected_pixels_per_beat())
        # playback *time* is preserved; the beat is recomputed for the new tempo
        self.assertAlmostEqual(self.editor._playback_time, time_before)
        self.assertAlmostEqual(self.editor._playback_beat, editor_mod.seconds_to_beat(time_before, 90.0))

    def test_speed_button_updates_editor_and_notes(self):
        a = self.add_note(2, 0)
        with mock.patch.object(self.editor, "_text_input", return_value="8"):
            self.click_button(self.editor.btn_speed)
        self.assertEqual(self.editor.note_speed, 8)
        self.assertEqual(a.speed, 8)
        self.assertAlmostEqual(self.editor.pixels_per_beat, self.expected_pixels_per_beat())


class TestAudioSelection(EditorTestCase):
    def setUp(self):
        super().setUp()
        self.songs = Path(self.tmp) / "songs"
        self.songs.mkdir()
        self.src = Path(self.tmp) / "my_song.mp3"
        self.src.write_bytes(b"not really an mp3")

    def pick(self, return_value):
        with mock.patch.object(editor_mod, "SONGS_DIR", self.songs), \
                mock.patch.object(editor_mod.filedialog, "askopenfilename",
                                  return_value=return_value) as dialog:
            self.click_button(self.editor.btn_audio)
        return dialog

    def test_selected_file_is_copied_and_loaded(self):
        self.pick(str(self.src))
        self.assertTrue((self.songs / "my_song.mp3").exists())
        self.assertEqual(self.editor.chartFile["audio"], "my_song.mp3")
        self.assertEqual(self.editor.btn_audio.text, "my_song.mp3")
        self.music.load.assert_called_once_with(self.songs / "my_song.mp3", "mp3")

    def test_name_collision_gets_numeric_suffix(self):
        self.pick(str(self.src))
        self.pick(str(self.src))
        self.assertTrue((self.songs / "my_song_1.mp3").exists())
        self.assertEqual(self.editor.chartFile["audio"], "my_song_1.mp3")

    def test_cancelled_dialog_changes_nothing(self):
        self.pick("")
        self.assertIsNone(self.editor.chartFile["audio"])
        self.assertEqual(list(self.songs.iterdir()), [])
        self.music.load.assert_not_called()

    def test_audio_cannot_be_changed_while_playing(self):
        self.editor.playing = True
        dialog = self.pick(str(self.src))
        dialog.assert_not_called()
        self.assertIsNone(self.editor.chartFile["audio"])


# --------------------------------------------------------------------------- #
# Event handling: timeline interaction
# --------------------------------------------------------------------------- #
class TestTimelineInteraction(EditorTestCase):
    def test_scroll_up_and_down_moves_by_quarter_beat(self):
        wheel = lambda y: pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=y)  # noqa: E731
        self.editor._handle_event(wheel(1))
        self.assertAlmostEqual(self.editor._playback_beat, 1.25)
        self.editor._handle_event(wheel(-1))
        self.assertAlmostEqual(self.editor._playback_beat, 1.0)

    def test_scroll_cannot_go_before_beat_one(self):
        self.editor._handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1))
        self.assertEqual(self.editor._playback_beat, 1)

    def test_shift_scroll_moves_a_full_beat(self):
        with mock.patch("pygame.key.get_mods", return_value=pygame.KMOD_SHIFT):
            self.editor._handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        self.assertAlmostEqual(self.editor._playback_beat, 2.0)

    def test_scroll_is_ignored_while_playing(self):
        self.editor.playing = True
        self.editor._handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        self.assertEqual(self.editor._playback_beat, 1)

    def test_left_click_on_each_lane_adds_a_snapped_note(self):
        lane_x = {0: 330, 1: 510, 2: 690, 3: 870}
        for lane, x in lane_x.items():
            with self.subTest(lane=lane):
                self.click((x, 400))  # raw beat 4.2 -> snaps to 4.25
                matches = [n for n in self.editor.notes if n.lane == lane]
                self.assertEqual(len(matches), 1)
                self.assertAlmostEqual(matches[0].beat, 4.25)

    def test_clicking_timeline_while_playing_adds_nothing(self):
        self.editor.playing = True
        self.click((330, 400))
        self.assertEqual(len(self.editor.notes), 0)

    def test_clicking_existing_note_selects_it_instead_of_adding(self):
        note = self.add_note(2.5, 0)
        note.rect = pygame.Rect(0, 0, 50, 20)
        note.rect.center = (330, 400)
        self.click((330, 400))
        self.assertIs(self.editor.note_selected, note)
        self.assertEqual(len(self.editor.notes), 1)
        self.assertEqual(self.editor.btn_note_lane.text, "1")
        self.assertEqual(self.editor.btn_note_beat.text, "2.5")

    def test_right_click_deletes_note_and_clears_selection(self):
        note = self.select_note(2.5, 0)
        note.rect = pygame.Rect(0, 0, 50, 20)
        note.rect.center = (330, 400)
        self.click((330, 400), button=3)
        self.assertEqual(len(self.editor.notes), 0)
        self.assertIsNone(self.editor.note_selected)

    def test_clicking_empty_side_pane_space_deselects_note(self):
        self.select_note()
        self.click((230, 880))  # bottom of the left pane, no button there
        self.assertIsNone(self.editor.note_selected)


# --------------------------------------------------------------------------- #
# Event handling: note property editor (right pane)
# --------------------------------------------------------------------------- #
class TestNotePropertyEditor(EditorTestCase):
    def edit_with(self, btn, typed):
        with mock.patch.object(self.editor, "_text_input", return_value=typed):
            self.click_button(btn)

    def test_change_beat(self):
        note = self.select_note(2.5, 0)
        self.edit_with(self.editor.btn_note_beat, "5")
        self.assertEqual(note.beat, 5.0)

    def test_change_beat_onto_occupied_slot_is_rejected(self):
        note = self.select_note(2.5, 0)
        self.add_note(6, 0)
        self.edit_with(self.editor.btn_note_beat, "6")
        self.assertEqual(note.beat, 2.5)

    def test_change_length(self):
        note = self.select_note()
        self.edit_with(self.editor.btn_note_length, "2.5")
        self.assertEqual(note.length, 2.5)

    def test_change_lane_is_entered_one_indexed(self):
        note = self.select_note(2.5, 0)
        self.edit_with(self.editor.btn_note_lane, "3")
        self.assertEqual(note.lane, 2)

    @unittest.expectedFailure
    def test_change_lane_onto_occupied_slot_is_rejected(self):
        # KNOWN BUG in Editor._handle_event: the lane-change loop assigns the new lane
        # as soon as it meets any note that *isn't* a collision (including the selected
        # note itself), so the collision check is defeated and two notes end up in the
        # same (beat, lane) slot. Remove @expectedFailure once that's fixed.
        note = self.select_note(2.5, 0)
        self.add_note(2.5, 1)
        self.edit_with(self.editor.btn_note_lane, "2")
        self.assertEqual(note.lane, 0)

    def test_note_buttons_ignored_while_playing(self):
        note = self.select_note(2.5, 0)
        self.editor.playing = True
        with mock.patch.object(self.editor, "_text_input", return_value="5") as ti:
            self.click_button(self.editor.btn_note_beat)
        ti.assert_not_called()
        self.assertEqual(note.beat, 2.5)

    def test_note_buttons_ignored_without_selection(self):
        with mock.patch.object(self.editor, "_text_input", return_value="5") as ti:
            self.click_button(self.editor.btn_note_beat)
        ti.assert_not_called()


# --------------------------------------------------------------------------- #
# Drawing
# --------------------------------------------------------------------------- #
class TestDrawing(EditorTestCase):
    def test_draw_with_no_notes(self):
        self.editor._draw()

    def test_draw_with_notes_and_selection(self):
        self.select_note(2.5, 1)
        self.add_note(3, 2)
        self.editor._draw()

    def test_draw_updates_note_positions_from_playback_time(self):
        note = self.add_note(2, 0)
        self.editor._update_playback_time(1.5)
        self.editor._draw()
        self.assertEqual(note.last_update_time, 1.5)

    def test_note_editor_panel_shows_placeholder_when_nothing_selected(self):
        with mock.patch.object(self.editor, "screen") as screen:
            self.editor._render_note_editor()
        # one blit: the "No note selected" label
        self.assertEqual(screen.blit.call_count, 1)

    def test_note_editor_panel_shows_fields_when_note_selected(self):
        self.select_note()
        with mock.patch.object(self.editor, "screen") as screen:
            self.editor._render_note_editor()
        # three field labels
        self.assertEqual(screen.blit.call_count, len(self.editor.note_editor_ui))


# --------------------------------------------------------------------------- #
# Main loop
# --------------------------------------------------------------------------- #
class TestEditLoop(EditorTestCase):
    def run_edit(self, editor, name="My Song", filename="my_song"):
        with mock.patch("pygame.event.get", side_effect=[[pygame.event.Event(pygame.QUIT)]]):
            return editor.edit(name, filename)

    def test_creates_new_chart_when_none_exists(self):
        fresh = editor_mod.Editor(self.screen)
        self.assertTrue(self.run_edit(fresh))
        cf = fresh.chartFile
        self.assertEqual(cf["display_name"], "My Song")
        self.assertEqual(cf["filename"], "my_song")
        self.assertEqual((cf["bpm"], cf["beats"], cf["audio"]), (120, 4, None))
        self.assertIn("easy", cf["charts"])
        self.assertEqual(fresh.selected_difficulty, "easy")
        self.music.load.assert_not_called()

    def test_loads_existing_chart_audio_and_first_difficulty(self):
        existing = {
            "filename": "track",
            "display_name": "Track",
            "audio": "track.mp3",
            "bpm": 100,
            "beats": 4,
            "charts": {"hard": [{"lane": 2, "beat": 3, "length": 0}]},
        }
        fresh = editor_mod.Editor(self.screen)
        with mock.patch.object(editor_mod, "get_chart_data", return_value=existing), \
                mock.patch.object(editor_mod, "find_song", return_value=Path("track.mp3")):
            self.run_edit(fresh, "Track", "track")

        self.assertEqual(fresh.selected_difficulty, "hard")
        notes = list(fresh.notes)
        self.assertEqual([(n.lane, n.beat) for n in notes], [(2, 3)])
        self.music.load.assert_called_once_with(Path("track.mp3"), "mp3")
        self.assertEqual(fresh.btn_audio.text, "track.mp3")
        self.assertEqual(fresh.btn_bpm.text, "100")

    def test_escape_key_exits_loop(self):
        fresh = editor_mod.Editor(self.screen)
        esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")
        with mock.patch("pygame.event.get", side_effect=[[esc]]):
            self.assertTrue(fresh.edit("My Song", "my_song"))
        self.assertFalse(fresh.running)