from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pygame
import pytest

import editor as editor_module
from charts import beat_to_seconds, seconds_to_beat
from editor import Editor
from note import APPROACH_TIME, Note

LINE_Y = 720  # int(900 * 0.8): where the editor puts the playback line
LANE_CENTRES = [330, 510, 690, 870]  # 4 lanes, 180px wide, starting at x=240


# ============================================================== fixtures

@pytest.fixture
def editor(screen):
    """An Editor with a small in-memory chart. Skips edit()'s file I/O."""
    ed = Editor(screen)
    ed.chartFile = {
        "filename": "test",
        "display_name": "Test Song",
        "audio": None,
        "bpm": 120,
        "beats": 4,
        "charts": {"easy": []},
    }
    ed.audio = None
    ed.selected_difficulty = "easy"
    ed.notes = pygame.sprite.Group()
    ed.note_selected = None
    ed._update_note_speed(ed.note_speed)
    ed._update_playback_beat(1)
    return ed


@pytest.fixture
def ui(editor):
    """Editor with its buttons and labels built (needed for click tests)."""
    editor._init_ui()
    return editor


@pytest.fixture
def selected(ui):
    """UI editor with one note (beat 2, lane 0) selected."""
    ui._add_note(2, 0)
    note = ui.notes.sprites()[0]
    ui.note_selected = note
    ui._update_note_buttons()
    return ui, note


@pytest.fixture
def mixer(monkeypatch):
    """Replace pygame.mixer.music so no audio device is needed."""
    mocks = SimpleNamespace(play=Mock(), stop=Mock(), set_pos=Mock(), load=Mock())
    for name, mock in vars(mocks).items():
        monkeypatch.setattr(pygame.mixer.music, name, mock)
    return mocks


# ================================================================ helpers

def click(ed, monkeypatch, pos, button=1):
    """Deliver a mouse click. Editor reads both event.pos and mouse.get_pos(),
    so both are set to the same place."""
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: pos)
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pos)
    ed._handle_event(event)


def click_button(ed, monkeypatch, btn):
    click(ed, monkeypatch, btn.rect.center)


def y_for_beat(ed, beat):
    """Screen y of a beat when the playback line sits on beat 1."""
    return LINE_Y - (beat - 1) * ed.pixels_per_beat


def fake_text_input(ed, monkeypatch, value):
    """Make the blocking text box return `value` immediately."""
    monkeypatch.setattr(ed, "_text_input", lambda *a, **k: value)


def note_positions(ed):
    return sorted((n.beat, n.lane) for n in ed.notes)


def char(c):
    return pygame.event.Event(pygame.KEYDOWN, key=ord(c), unicode=c, mod=0)


ENTER = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r", mod=0)
ESCAPE = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="\x1b", mod=0)
BACKSPACE = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_BACKSPACE, unicode="\x08", mod=0)
QUIT = pygame.event.Event(pygame.QUIT)


def feed_events(monkeypatch, *events):
    """Give _text_input one batch of events. If it asks for more, the test
    fails instead of hanging forever."""
    calls = {"n": 0}

    def fake_get(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] > 1:
            raise AssertionError("_text_input kept waiting for more events")
        return list(events)

    monkeypatch.setattr(pygame.event, "get", fake_get)


# ============================================================== layout

class TestLayout:
    def test_lanes_tile_the_timeline_exactly(self, editor):
        assert editor.lanes[0].left == editor.timeline_pane.left
        assert editor.lanes[-1].right == editor.timeline_pane.right
        for a, b in zip(editor.lanes, editor.lanes[1:]):
            assert a.right == b.left

    def test_lane_centres(self, editor):
        assert [lane.centerx for lane in editor.lanes] == LANE_CENTRES

    def test_panes_do_not_overlap(self, editor):
        assert editor.left_pane.right == editor.timeline_pane.left
        assert editor.timeline_pane.right == editor.right_pane.left

    def test_playback_line_position(self, editor):
        assert editor.playback_line.rect.centery == LINE_Y
        assert editor.playback_line.rect.centerx == editor.timeline_pane.centerx

    def test_initial_state(self, screen):
        ed = Editor(screen)
        assert ed.selected_snap == "1/4"
        assert ed.note_speed == 5
        assert ed._playback_beat == 1
        assert ed._playback_time == 0
        assert ed.playing is False


# ================================================================ snap

class TestSnap:
    @pytest.mark.parametrize(
        "snap, expected",
        [("1/2", 0.5), ("1/4", 0.25), ("1/8", 0.125), ("1/16", 0.0625), ("None", None)],
    )
    def test_snap_values(self, editor, snap, expected):
        editor.selected_snap = snap
        assert editor.snap() == expected

    def test_override_ignores_selected_snap(self, editor):
        editor.selected_snap = "1/2"
        assert editor.snap("1/8") == 0.125
        assert editor.snap("None") is None

    def test_only_selected_snap_button_is_highlighted(self, ui):
        ui.selected_snap = "1/8"
        ui._update_snap_buttons()
        assert ui.btn_8.color == (30, 30, 30)
        for b in (ui.btn_none, ui.btn_16, ui.btn_4, ui.btn_2):
            assert b.color == ui.pane_color

    def test_highlight_moves_when_snap_changes(self, ui):
        ui.selected_snap = "1/8"
        ui._update_snap_buttons()
        ui.selected_snap = "None"
        ui._update_snap_buttons()
        assert ui.btn_none.color == (30, 30, 30)
        assert ui.btn_8.color == ui.pane_color
        assert ui.btn_8.hover_color == (100, 100, 100)


# ====================================================== playback position

class TestPlaybackPosition:
    def test_beat_is_clamped_to_one(self, editor):
        editor._update_playback_beat(-5)
        assert editor._playback_beat == 1

    @pytest.mark.parametrize(
        "snap, value, expected",
        [("1/4", 2.3, 2.25), ("1/2", 2.3, 2.5), ("1/16", 2.03, 2.0), ("1/4", 2.13, 2.25)],
    )
    def test_beat_snaps(self, editor, snap, value, expected):
        editor.selected_snap = snap
        editor._update_playback_beat(value)
        assert editor._playback_beat == pytest.approx(expected)

    def test_beat_is_not_snapped_when_snap_is_none(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(2.337)
        assert editor._playback_beat == pytest.approx(2.337)

    def test_snap_override_is_used(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(2.3, "1/2")
        assert editor._playback_beat == pytest.approx(2.5)

    def test_beat_update_sets_matching_time(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(5)
        assert editor._playback_time == pytest.approx(2.0)  # 4 beats @120bpm

    def test_time_is_clamped_to_zero(self, editor):
        editor._update_playback_time(-3)
        assert editor._playback_time == 0

    def test_time_update_sets_matching_beat(self, editor):
        editor._update_playback_time(2.5)
        assert editor._playback_time == pytest.approx(2.5)
        assert editor._playback_beat == pytest.approx(seconds_to_beat(2.5, 120))
        assert editor._playback_beat == pytest.approx(6.0)

    def test_play_step_does_nothing_when_paused(self, editor):
        editor._update_playback_time(1.0)
        editor.play_step()
        assert editor._playback_time == pytest.approx(1.0)

    def test_play_step_advances_time_when_playing(self, editor):
        editor.playing = True
        editor.playback_start = perf_counter() - 2.0
        editor.play_step()
        assert editor._playback_time == pytest.approx(2.0, abs=0.1)


# ============================================================ validators

class TestValidators:
    @pytest.mark.parametrize("s", ["0", "1", "1.5", "0.0", "100", ".5"])
    def test_is_pos_float_accepts(self, editor, s):
        assert editor._is_pos_float(s)

    @pytest.mark.parametrize("s", ["", "abc", "-1", "-0.5", "1.2.3", " ", "nan"])
    def test_is_pos_float_rejects(self, editor, s):
        assert not editor._is_pos_float(s)

    @pytest.mark.parametrize("s", ["0", "1", "42"])
    def test_is_pos_int_accepts(self, editor, s):
        assert editor._is_pos_int(s)

    @pytest.mark.parametrize("s", ["", "abc", "-1", "1.5", " "])
    def test_is_pos_int_rejects(self, editor, s):
        assert not editor._is_pos_int(s)


# ====================================================== add / delete notes

class TestAddDeleteNotes:
    def test_add_note(self, editor):
        editor._add_note(2, 0)
        assert note_positions(editor) == [(2, 0)]

    def test_new_note_has_zero_length_and_editor_settings(self, editor):
        editor._add_note(2, 1)
        n = editor.notes.sprites()[0]
        assert n.length == 0
        assert n.bpm == 120
        assert n.judgement_line_y == LINE_Y

    def test_beat_below_one_is_rejected(self, editor):
        editor._add_note(0.5, 0)
        assert len(editor.notes) == 0

    def test_beat_exactly_one_is_allowed(self, editor):
        editor._add_note(1, 0)
        assert len(editor.notes) == 1

    def test_duplicate_is_rejected(self, editor):
        editor._add_note(2, 1)
        editor._add_note(2, 1)
        assert len(editor.notes) == 1

    def test_same_beat_other_lane_is_allowed(self, editor):
        editor._add_note(2, 0)
        editor._add_note(2, 1)
        assert note_positions(editor) == [(2, 0), (2, 1)]

    def test_same_lane_other_beat_is_allowed(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3, 0)
        assert note_positions(editor) == [(2, 0), (3, 0)]

    def test_delete_removes_only_that_note(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3, 1)
        target = next(n for n in editor.notes if n.beat == 2)
        editor._delete_note(target)
        assert note_positions(editor) == [(3, 1)]


class TestSetNotes:
    def test_builds_sprites_from_chart(self, editor):
        editor.chartFile["charts"]["easy"] = [
            {"beat": 2, "length": 0, "lane": 0},
            {"beat": 3, "length": 1.5, "lane": 2},
        ]
        assert editor._set_notes("easy") is True
        assert note_positions(editor) == [(2, 0), (3, 2)]
        long_note = next(n for n in editor.notes if n.lane == 2)
        assert long_note.length == 1.5
        assert long_note.bpm == 120
        assert long_note.judgement_line_y == LINE_Y

    def test_duplicates_in_chart_are_dropped(self, editor):
        editor.chartFile["charts"]["easy"] = [
            {"beat": 2, "length": 0, "lane": 0},
            {"beat": 2, "length": 0, "lane": 0},
        ]
        editor._set_notes("easy")
        assert len(editor.notes) == 1

    def test_unknown_difficulty_returns_false_and_keeps_notes(self, editor):
        editor._add_note(2, 0)
        assert editor._set_notes("expert") is False
        assert note_positions(editor) == [(2, 0)]

    def test_notes_use_current_note_speed(self, editor):
        editor.note_speed = 10
        editor.chartFile["charts"]["easy"] = [{"beat": 2, "length": 0, "lane": 0}]
        editor._set_notes("easy")
        assert editor.notes.sprites()[0].speed == pytest.approx(
            (LINE_Y - Note.SPAWN_Y) / APPROACH_TIME["10"]
        )


class TestUpdateChart:
    def test_writes_notes_into_chart_file(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3.5, 2)
        editor._update_chart()
        chart = editor.chartFile["charts"]["easy"]
        assert {(n["beat"], n["lane"], n["length"]) for n in chart} == {
            (2, 0, 0),
            (3.5, 2, 0),
        }
        assert editor.current_chart is chart

    def test_is_idempotent(self, editor):
        editor._add_note(2, 0)
        editor._update_chart()
        editor._update_chart()
        assert len(editor.chartFile["charts"]["easy"]) == 1

    def test_no_notes_clears_chart(self, editor):
        editor.chartFile["charts"]["easy"] = [{"beat": 9, "length": 0, "lane": 0}]
        editor._update_chart()
        assert editor.chartFile["charts"]["easy"] == []

    def test_only_touches_selected_difficulty(self, editor):
        editor.chartFile["charts"]["hard"] = [{"beat": 9, "length": 0, "lane": 3}]
        editor._add_note(2, 0)
        editor._update_chart()
        assert editor.chartFile["charts"]["hard"] == [{"beat": 9, "length": 0, "lane": 3}]

    def test_edited_length_is_saved(self, editor):
        editor._add_note(2, 0)
        editor.notes.sprites()[0].length = 2.5
        editor._update_chart()
        assert editor.chartFile["charts"]["easy"][0]["length"] == 2.5


# ============================================================ difficulty

class TestDifficulty:
    def test_new_difficulty_gets_empty_chart(self, editor):
        editor._change_difficulty("hard")
        assert editor.selected_difficulty == "hard"
        assert editor.chartFile["charts"]["hard"] == []
        assert len(editor.notes) == 0

    def test_change_resets_playback_and_selection(self, editor):
        editor._update_playback_beat(10)
        editor.note_selected = object()
        editor._change_difficulty("normal")
        assert editor._playback_beat == 1
        assert editor.note_selected is None

    def test_change_loads_existing_notes(self, editor):
        editor.chartFile["charts"]["hard"] = [{"beat": 4, "length": 0, "lane": 3}]
        editor._change_difficulty("hard")
        assert note_positions(editor) == [(4, 3)]

    def test_buttons_highlight_selected(self, ui):
        ui._change_difficulty("hard")
        ui._update_difficulty_buttons()
        assert ui.btn_hard.color == (30, 30, 30)
        assert ui.btn_easy.color == ui.pane_color
        assert ui.btn_normal.color == ui.pane_color

    def test_clicking_difficulty_saves_old_and_loads_new(self, ui, monkeypatch):
        ui._add_note(2, 0)
        click_button(ui, monkeypatch, ui.btn_hard)
        assert ui.selected_difficulty == "hard"
        assert len(ui.notes) == 0
        assert len(ui.chartFile["charts"]["easy"]) == 1  # easy was stored first

        click_button(ui, monkeypatch, ui.btn_easy)
        assert ui.selected_difficulty == "easy"
        assert note_positions(ui) == [(2, 0)]

    def test_each_difficulty_button_selects_its_difficulty(self, ui, monkeypatch):
        for btn, name in [(ui.btn_normal, "normal"), (ui.btn_hard, "hard"), (ui.btn_easy, "easy")]:
            click_button(ui, monkeypatch, btn)
            assert ui.selected_difficulty == name

    def test_cannot_change_difficulty_while_playing(self, ui, monkeypatch):
        ui.playing = True
        click_button(ui, monkeypatch, ui.btn_hard)
        assert ui.selected_difficulty == "easy"


# =========================================================== note speed

class TestNoteSpeed:
    def test_pixels_per_beat_formula(self, editor):
        editor._update_note_speed(5)
        expected = (LINE_Y + 70) / (APPROACH_TIME["5"] * 120 / 60)
        assert editor.pixels_per_beat == pytest.approx(expected)

    def test_valid_speed_is_applied(self, editor):
        editor._update_note_speed(7)
        assert editor.note_speed == 7

    @pytest.mark.parametrize("bad", [0, 11, -1])
    def test_out_of_range_speed_is_ignored(self, editor, bad):
        editor._update_note_speed(5)
        editor._update_note_speed(bad)
        assert editor.note_speed == 5

    def test_faster_speed_stretches_beats_apart(self, editor):
        editor._update_note_speed(1)
        slow = editor.pixels_per_beat
        editor._update_note_speed(10)
        fast = editor.pixels_per_beat
        assert fast > slow

    def test_higher_bpm_squeezes_beats_together(self, editor):
        editor._update_note_speed(5)
        at_120 = editor.pixels_per_beat
        editor.chartFile["bpm"] = 240
        editor._update_note_speed(5)
        assert editor.pixels_per_beat == pytest.approx(at_120 / 2)

    def test_editor_scale_matches_note_fall_rate(self, editor):
        """A note spawns 'approach time' before it is hit, and the editor
        draws that same interval as (approach_time * bpm / 60) beats. Both
        must agree or the editor preview won't match gameplay."""
        editor._add_note(10, 0)
        note = editor.notes.sprites()[0]
        editor._update_playback_beat(10)
        # Playback line sits on beat 10, so the note should be on the line...
        note.update_pos(editor._playback_time)
        assert note.world_position == pytest.approx(LINE_Y)
        # ...and with the playhead one beat earlier, the note is one beat in
        # the future, i.e. exactly pixels_per_beat ABOVE the line (smaller y).
        editor._update_playback_beat(9)
        note.update_pos(editor._playback_time)
        assert note.world_position == pytest.approx(LINE_Y - editor.pixels_per_beat)


# ====================================================== coordinate maths

class TestCoordinates:
    def test_playback_beat_sits_on_playback_line(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(4)
        assert editor._beat_to_pos(4) == pytest.approx(LINE_Y)

    def test_later_beats_are_higher_on_screen(self, editor):
        assert editor._beat_to_pos(2) == pytest.approx(
            editor._beat_to_pos(1) - editor.pixels_per_beat
        )

    def test_cursor_on_playback_line(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, LINE_Y))
        assert editor._get_cursor_beat() == pytest.approx(3)

    def test_cursor_one_beat_above_line(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        y = LINE_Y - editor.pixels_per_beat
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, y))
        assert editor._get_cursor_beat() == pytest.approx(4)

    def test_cursor_below_line_is_earlier(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        y = LINE_Y + editor.pixels_per_beat
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, y))
        assert editor._get_cursor_beat() == pytest.approx(2)

    def test_cursor_beat_snaps(self, editor, monkeypatch):
        editor.selected_snap = "1/4"
        y = LINE_Y - 0.3 * editor.pixels_per_beat  # 0.3 beats above beat 1
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, y))
        assert editor._get_cursor_beat() == pytest.approx(1.25)

    def test_cursor_time_matches_cursor_beat(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, LINE_Y))
        assert editor._get_cursor_time() == pytest.approx(beat_to_seconds(3, 120))


# ============================================================== rendering

class TestRendering:
    def test_draw_without_selection(self, ui, monkeypatch):
        flip = Mock()
        monkeypatch.setattr(pygame.display, "flip", flip)
        ui._draw()
        flip.assert_called_once()

    def test_draw_with_selected_note_and_notes(self, selected, monkeypatch):
        ui, _ = selected
        ui._add_note(3, 2)
        monkeypatch.setattr(pygame.display, "flip", Mock())
        ui._draw()  # must not raise

    def test_draw_moves_notes_to_current_playback_time(self, ui, monkeypatch):
        monkeypatch.setattr(pygame.display, "flip", Mock())
        ui._add_note(3, 0)
        note = ui.notes.sprites()[0]
        ui._update_playback_beat(3)
        ui._draw()
        assert note.rect.centery == LINE_Y

    def test_only_visible_notes_are_blitted(self, ui):
        ui._add_note(2, 0)  # on screen
        ui._add_note(500, 1)  # miles off the top
        ui._update_notes()
        near = next(n for n in ui.notes if n.beat == 2)
        ui.screen = MagicMock()
        ui.screen.get_height.return_value = 900
        ui._draw_notes()
        ui.screen.blit.assert_called_once_with(near.image, near.rect)

    def test_no_note_message_when_nothing_selected(self, ui):
        ui.screen = MagicMock()
        ui._render_note_editor()
        ui.screen.blit.assert_called_once_with(*ui.no_note)

    @pytest.mark.parametrize("playback_beat, expected_lines", [(1, 2), (2.5, 3)])
    def test_measure_lines_fill_screen_above_playback_line(
        self, editor, monkeypatch, playback_beat, expected_lines
    ):
        # speed 5, 120bpm -> ~263px per beat, line at y=720:
        # from beat 1 the lines land at y=457 and y=193, then fall off-screen.
        editor._update_playback_beat(playback_beat)
        draw_rect = Mock()
        monkeypatch.setattr(pygame.draw, "rect", draw_rect)
        editor._render_measure_lines()
        assert draw_rect.call_count == expected_lines

    def test_measure_lines_span_timeline_width(self, editor, monkeypatch):
        draw_rect = Mock()
        monkeypatch.setattr(pygame.draw, "rect", draw_rect)
        editor._render_measure_lines()
        rect = draw_rect.call_args_list[0].args[2]
        assert (rect.x, rect.width) == (editor.timeline_pane.x, editor.timeline_pane.width)


# =========================================================== note buttons

class TestNoteButtons:
    def test_labels_show_selected_note(self, ui):
        ui._add_note(2.5, 2)
        ui.note_selected = ui.notes.sprites()[0]
        ui._update_note_buttons()
        assert ui.btn_note_lane.text == "3"  # lanes are shown 1-based
        assert ui.btn_note_length.text == "0"
        assert float(ui.btn_note_beat.text) == 2.5

    def test_labels_untouched_without_selection(self, ui):
        before = [b.text for b in ui.note_buttons]
        ui._update_note_buttons()
        assert [b.text for b in ui.note_buttons] == before


# ================================================================ text box

class TestTextInput:
    def test_typing_digits(self, ui, monkeypatch):
        feed_events(monkeypatch, char("1"), char("2"), ENTER)
        out = ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True)
        assert out == "12"
        assert ui.btn_bpm.text == "12"

    def test_appends_when_not_cleared(self, ui, monkeypatch):
        ui.btn_bpm.text = "120"
        feed_events(monkeypatch, char("5"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int) == "1205"

    def test_leading_zeros_are_stripped(self, ui, monkeypatch):
        feed_events(monkeypatch, char("0"), char("0"), char("7"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "7"

    def test_only_zeros_collapse_to_single_zero(self, ui, monkeypatch):
        feed_events(monkeypatch, char("0"), char("0"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "0"

    def test_backspace_removes_last_character(self, ui, monkeypatch):
        feed_events(monkeypatch, char("1"), char("2"), char("3"), BACKSPACE, ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "12"

    def test_backspace_on_empty_text_is_safe(self, ui, monkeypatch):
        feed_events(monkeypatch, BACKSPACE, char("4"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "4"

    def test_invalid_characters_are_ignored(self, ui, monkeypatch):
        feed_events(monkeypatch, char("1"), char("a"), char("-"), char("2"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "12"

    def test_float_condition_accepts_decimal_point(self, ui, monkeypatch):
        feed_events(monkeypatch, char("1"), char("."), char("5"), ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_float, True, True) == "1.5"

    def test_escape_restores_original_text(self, ui, monkeypatch):
        ui.btn_bpm.text = "120"
        feed_events(monkeypatch, char("5"), ESCAPE)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "120"

    def test_empty_result_restores_original_text(self, ui, monkeypatch):
        ui.btn_bpm.text = "120"
        feed_events(monkeypatch, ENTER)
        assert ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True) == "120"

    def test_button_colours_are_restored(self, ui, monkeypatch):
        color, hover = ui.btn_bpm.color, ui.btn_bpm.hover_color
        feed_events(monkeypatch, char("1"), ENTER)
        ui._text_input(ui.btn_bpm, ui._is_pos_int, True, True)
        assert (ui.btn_bpm.color, ui.btn_bpm.hover_color) == (color, hover)

    def test_window_close_stops_the_editor(self, ui, monkeypatch):
        ui.running = True
        feed_events(monkeypatch, QUIT)
        ui._text_input(ui.btn_bpm, ui._is_pos_int)
        assert ui.running is False


# ======================================================= song settings

class TestSongSettingButtons:
    def test_name(self, ui, monkeypatch):
        fake_text_input(ui, monkeypatch, "My Song")
        click_button(ui, monkeypatch, ui.btn_name)
        assert ui.chartFile["display_name"] == "My Song"

    def test_beats(self, ui, monkeypatch):
        fake_text_input(ui, monkeypatch, "8")
        click_button(ui, monkeypatch, ui.btn_beats)
        assert ui.chartFile["beats"] == 8
        assert isinstance(ui.chartFile["beats"], int)

    def test_bpm_updates_chart_notes_and_scale(self, ui, monkeypatch):
        ui._add_note(3, 0)
        fake_text_input(ui, monkeypatch, "60")
        click_button(ui, monkeypatch, ui.btn_bpm)

        assert ui.chartFile["bpm"] == 60.0
        note = ui.notes.sprites()[0]
        assert note.bpm == 60.0
        assert note.hit_time == pytest.approx(beat_to_seconds(3, 60))
        assert ui.pixels_per_beat == pytest.approx(
            (LINE_Y + 70) / (APPROACH_TIME["5"] * 60 / 60)
        )

    def test_bpm_change_keeps_playback_time_and_recomputes_beat(self, ui, monkeypatch):
        ui._update_playback_time(2.0)  # beat 5 at 120 bpm
        fake_text_input(ui, monkeypatch, "60")
        click_button(ui, monkeypatch, ui.btn_bpm)
        assert ui._playback_time == pytest.approx(2.0)
        assert ui._playback_beat == pytest.approx(3.0)  # beat 3 at 60 bpm

    def test_note_speed_updates_notes_and_scale(self, ui, monkeypatch):
        ui._add_note(3, 0)
        fake_text_input(ui, monkeypatch, "10")
        click_button(ui, monkeypatch, ui.btn_speed)

        assert ui.note_speed == 10
        assert ui.notes.sprites()[0].speed == pytest.approx(
            (LINE_Y - Note.SPAWN_Y) / APPROACH_TIME["10"]
        )
        assert ui.pixels_per_beat == pytest.approx(
            (LINE_Y + 70) / (APPROACH_TIME["10"] * 120 / 60)
        )


class TestAudioButton:
    def test_label_when_no_audio(self, ui):
        assert ui.btn_audio.text == "Select Audio"

    def test_cancelled_dialog_changes_nothing(self, ui, monkeypatch, mixer):
        monkeypatch.setattr(editor_module.filedialog, "askopenfilename", lambda **k: "")
        click_button(ui, monkeypatch, ui.btn_audio)
        assert ui.audio is None
        assert ui.chartFile["audio"] is None
        mixer.load.assert_not_called()

    def test_selected_file_is_copied_without_overwriting(
        self, ui, monkeypatch, mixer, tmp_path
    ):
        songs = tmp_path / "songs"
        songs.mkdir()
        (songs / "song.mp3").write_bytes(b"old")
        downloads = tmp_path / "downloads"
        downloads.mkdir()
        source = downloads / "song.mp3"
        source.write_bytes(b"new")

        monkeypatch.setattr(editor_module, "SONGS_DIR", songs)
        monkeypatch.setattr(
            editor_module.filedialog, "askopenfilename", lambda **k: str(source)
        )
        click_button(ui, monkeypatch, ui.btn_audio)

        assert (songs / "song.mp3").read_bytes() == b"old"
        assert (songs / "song_1.mp3").read_bytes() == b"new"
        assert ui.chartFile["audio"] == "song_1.mp3"
        assert ui.btn_audio.text == "song_1.mp3"
        assert ui.audio == songs / "song_1.mp3"
        mixer.load.assert_called_once()

    def test_selected_file_keeps_name_when_free(self, ui, monkeypatch, mixer, tmp_path):
        songs = tmp_path / "songs"
        songs.mkdir()
        source = tmp_path / "fresh.mp3"
        source.write_bytes(b"data")
        monkeypatch.setattr(editor_module, "SONGS_DIR", songs)
        monkeypatch.setattr(
            editor_module.filedialog, "askopenfilename", lambda **k: str(source)
        )
        click_button(ui, monkeypatch, ui.btn_audio)
        assert ui.chartFile["audio"] == "fresh.mp3"

    def test_cannot_change_audio_while_playing(self, ui, monkeypatch, mixer):
        picker = Mock(return_value="")
        monkeypatch.setattr(editor_module.filedialog, "askopenfilename", picker)
        ui.playing = True
        click_button(ui, monkeypatch, ui.btn_audio)
        picker.assert_not_called()


# ======================================================= transport buttons

class TestTransportButtons:
    def test_restart_goes_to_beat_one(self, ui, monkeypatch):
        ui._update_playback_beat(10)
        click_button(ui, monkeypatch, ui.btn_restart)
        assert ui._playback_beat == 1

    def test_end_goes_to_last_note(self, ui, monkeypatch):
        ui._add_note(2, 0)
        ui._add_note(5.5, 1)
        ui._add_note(3, 2)
        click_button(ui, monkeypatch, ui.btn_end)
        assert ui._playback_beat == pytest.approx(5.5)

    def test_end_with_no_notes_goes_to_beat_one(self, ui, monkeypatch):
        ui._update_playback_beat(4)
        click_button(ui, monkeypatch, ui.btn_end)
        assert ui._playback_beat == 1

    def test_play_without_audio_does_nothing(self, ui, monkeypatch, mixer):
        click_button(ui, monkeypatch, ui.btn_play)
        assert ui.playing is False
        mixer.play.assert_not_called()

    def test_play_starts_audio_at_playback_position(self, selected, monkeypatch, mixer):
        ui, _ = selected
        ui.audio = Path("song.mp3")
        ui._update_playback_beat(3)  # 1.0s at 120bpm
        click_button(ui, monkeypatch, ui.btn_play)

        assert ui.playing is True
        mixer.play.assert_called_once()
        mixer.set_pos.assert_called_once_with(ui._playback_time)
        assert perf_counter() - ui.playback_start == pytest.approx(1.0, abs=0.2)
        assert ui.note_selected is None  # selection cleared during playback
        assert ui.btn_play.color == (30, 30, 30)

    def test_play_again_stops(self, ui, monkeypatch, mixer):
        ui.audio = Path("song.mp3")
        click_button(ui, monkeypatch, ui.btn_play)
        click_button(ui, monkeypatch, ui.btn_play)
        assert ui.playing is False
        mixer.stop.assert_called_once()
        assert ui.btn_play.color == (150, 150, 150)
        assert ui.btn_play.hover_color == (100, 100, 100)


# ============================================================ snap buttons

class TestSnapButtons:
    @pytest.mark.parametrize(
        "button_name, snap",
        [
            ("btn_none", "None"),
            ("btn_16", "1/16"),
            ("btn_8", "1/8"),
            ("btn_4", "1/4"),
            ("btn_2", "1/2"),
        ],
    )
    def test_clicking_selects_snap(self, ui, monkeypatch, button_name, snap):
        ui.selected_snap = "None" if snap != "None" else "1/2"
        btn = getattr(ui, button_name)
        click_button(ui, monkeypatch, btn)
        assert ui.selected_snap == snap
        assert btn.color == (30, 30, 30)


# ============================================================ file buttons

class TestFileButtons:
    def test_save_updates_chart_then_writes_file(self, ui, monkeypatch):
        save = Mock()
        monkeypatch.setattr(editor_module, "save_chart_file", save)
        ui._add_note(2, 0)
        click_button(ui, monkeypatch, ui.btn_save)

        save.assert_called_once_with(ui.chartFile)
        assert len(ui.chartFile["charts"]["easy"]) == 1

    def test_exit_button_stops_loop(self, ui, monkeypatch):
        ui.running = True
        click_button(ui, monkeypatch, ui.btn_exit)
        assert ui.running is False

    def test_internal_exit_stops_loop_and_music(self, editor, mixer):
        editor.running = True
        editor._exit()
        assert editor.running is False
        mixer.stop.assert_called_once()


# ============================================================ mouse wheel

class TestScrolling:
    def wheel(self, ed, y):
        ed._handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=y))

    def test_scroll_up_moves_forward_by_scroll_speed(self, ui):
        self.wheel(ui, 1)
        assert ui._playback_beat == pytest.approx(1.25)

    def test_scroll_amount_scales_with_wheel_ticks(self, ui):
        self.wheel(ui, 3)
        assert ui._playback_beat == pytest.approx(1.75)

    def test_cannot_scroll_before_beat_one(self, ui):
        self.wheel(ui, -5)
        assert ui._playback_beat == 1

    def test_shift_scrolls_a_whole_beat(self, ui, monkeypatch):
        monkeypatch.setattr(pygame.key, "get_mods", lambda: pygame.KMOD_SHIFT)
        self.wheel(ui, 1)
        assert ui._playback_beat == pytest.approx(2.0)

    def test_scroll_always_snaps_to_quarter_beats(self, ui):
        ui.selected_snap = "None"
        self.wheel(ui, 1)
        assert ui._playback_beat == pytest.approx(1.25)

    def test_scrolling_is_disabled_while_playing(self, ui):
        ui.playing = True
        self.wheel(ui, 4)
        assert ui._playback_beat == 1


# ======================================================== timeline mouse

class TestTimelineMouse:
    @pytest.mark.parametrize("lane, x", list(enumerate(LANE_CENTRES)))
    def test_left_click_in_lane_adds_note(self, ui, monkeypatch, lane, x):
        click(ui, monkeypatch, (x, int(y_for_beat(ui, 2))))
        assert note_positions(ui) == [(2, lane)]

    def test_added_note_follows_snap(self, ui, monkeypatch):
        ui.selected_snap = "1/4"
        click(ui, monkeypatch, (330, int(y_for_beat(ui, 2.1))))
        assert note_positions(ui) == [(2, 0)]

    def test_clicking_existing_note_selects_instead_of_adding(self, ui, monkeypatch):
        ui._add_note(2, 0)
        ui._update_notes()
        note = ui.notes.sprites()[0]
        click(ui, monkeypatch, note.rect.center)
        assert ui.note_selected is note
        assert len(ui.notes) == 1
        assert ui.btn_note_lane.text == "1"

    def test_clicking_outside_timeline_deselects(self, selected, monkeypatch):
        ui, _ = selected
        click(ui, monkeypatch, (5, 5))  # empty bit of the left pane
        assert ui.note_selected is None

    def test_clicking_note_panel_button_keeps_selection(self, selected, monkeypatch):
        ui, note = selected
        # Clicking a note-panel button must not deselect (it hits a button).
        monkeypatch.setattr(ui, "_text_input", lambda *a, **k: ui.btn_note_length.text)
        click_button(ui, monkeypatch, ui.btn_note_length)
        assert ui.note_selected is note

    def test_right_click_deletes_note(self, ui, monkeypatch):
        ui._add_note(2, 0)
        ui._add_note(3, 1)
        ui._update_notes()
        target = next(n for n in ui.notes if n.beat == 2)
        click(ui, monkeypatch, target.rect.center, button=3)
        assert note_positions(ui) == [(3, 1)]

    def test_right_click_deselects_note(self, selected, monkeypatch):
        ui, note = selected
        ui._update_notes()
        click(ui, monkeypatch, note.rect.center, button=3)
        assert ui.note_selected is None
        assert len(ui.notes) == 0

    def test_right_click_on_empty_space_deletes_nothing(self, ui, monkeypatch):
        ui._add_note(2, 0)
        ui._update_notes()
        click(ui, monkeypatch, (870, 100), button=3)
        assert len(ui.notes) == 1

    def test_clicking_timeline_does_nothing_while_playing(self, ui, monkeypatch):
        ui.playing = True
        click(ui, monkeypatch, (330, int(y_for_beat(ui, 2))))
        assert len(ui.notes) == 0


# ====================================================== note editor panel

class TestNoteEditorPanel:
    def test_change_beat(self, selected, monkeypatch):
        ui, note = selected
        fake_text_input(ui, monkeypatch, "4")
        click_button(ui, monkeypatch, ui.btn_note_beat)
        assert note.beat == 4.0
        assert note.hit_time == pytest.approx(beat_to_seconds(4, 120))

    def test_change_beat_onto_occupied_slot_is_rejected(self, selected, monkeypatch):
        ui, note = selected
        ui._add_note(4, 0)
        fake_text_input(ui, monkeypatch, "4")
        click_button(ui, monkeypatch, ui.btn_note_beat)
        assert note.beat == 2

    def test_change_length(self, selected, monkeypatch):
        ui, note = selected
        fake_text_input(ui, monkeypatch, "1.5")
        click_button(ui, monkeypatch, ui.btn_note_length)
        assert note.length == 1.5

    def test_change_lane(self, selected, monkeypatch):
        ui, note = selected
        fake_text_input(ui, monkeypatch, "3")  # shown 1-based -> lane index 2
        click_button(ui, monkeypatch, ui.btn_note_lane)
        assert note.lane == 2

    def test_change_lane_with_unrelated_notes_present(self, selected, monkeypatch):
        ui, note = selected
        ui._add_note(5, 0)
        fake_text_input(ui, monkeypatch, "4")
        click_button(ui, monkeypatch, ui.btn_note_lane)
        assert note.lane == 3

    @pytest.mark.xfail(
        reason="Known bug: the loop in the lane handler sets note.lane in its "
        "`else` branch for every non-matching note, so the occupied-slot check "
        "never actually blocks the change. Remove this marker once fixed.",
    )
    def test_change_lane_onto_occupied_slot_is_rejected(self, selected, monkeypatch):
        ui, note = selected  # note is at beat 2, lane 0
        ui._add_note(2, 1)  # lane 2 (index 1) is taken at the same beat
        fake_text_input(ui, monkeypatch, "2")
        click_button(ui, monkeypatch, ui.btn_note_lane)
        assert note.lane == 0

    def test_panel_is_locked_while_playing(self, selected, monkeypatch):
        ui, note = selected
        ui.playing = True
        asked = Mock(return_value="9")
        monkeypatch.setattr(ui, "_text_input", asked)
        click_button(ui, monkeypatch, ui.btn_note_beat)
        asked.assert_not_called()
        assert note.beat == 2


# ============================================================ edit() loop

def sample_chart(**overrides):
    data = {
        "filename": "song",
        "display_name": "Sample",
        "audio": None,
        "bpm": 150,
        "beats": 4,
        "charts": {
            "hard": [
                {"beat": 2, "length": 0, "lane": 0},
                {"beat": 3, "length": 0, "lane": 3},
            ]
        },
    }
    data.update(overrides)
    return data


@pytest.fixture
def run_edit(screen, monkeypatch):
    """Run Editor.edit() for a single frame, then quit via the given events."""

    def runner(chart, events=(QUIT,), audio=None):
        monkeypatch.setattr(editor_module, "get_chart_data", lambda name: chart)
        monkeypatch.setattr(editor_module, "find_song", lambda name: audio)
        monkeypatch.setattr(pygame.event, "get", lambda *a, **k: list(events))
        ed = Editor(screen)
        result = ed.edit("Display Name", "song")
        return ed, result

    return runner


class TestEditLoop:
    def test_new_song_gets_default_chart(self, run_edit):
        ed, result = run_edit(None)
        assert result is True
        assert ed.chartFile["filename"] == "song"
        assert ed.chartFile["display_name"] == "Display Name"
        assert ed.chartFile["bpm"] == 120
        assert ed.chartFile["beats"] == 4
        assert ed.chartFile["audio"] is None
        assert ed.selected_difficulty == "easy"
        assert ed.chartFile["charts"]["easy"] == []
        assert ed.audio is None
        assert ed.btn_audio.text == "Select Audio"

    def test_existing_song_opens_first_difficulty(self, run_edit):
        ed, _ = run_edit(sample_chart())
        assert ed.selected_difficulty == "hard"
        assert note_positions(ed) == [(2, 0), (3, 3)]
        assert ed.btn_bpm.text == "150"
        assert ed.btn_name.text == "Sample"

    def test_existing_audio_is_loaded(self, run_edit, mixer):
        audio = Path("song.mp3")
        ed, _ = run_edit(sample_chart(audio="song.mp3"), audio=audio)
        assert ed.audio == audio
        mixer.load.assert_called_once_with(audio, "mp3")
        assert ed.btn_audio.text == "song.mp3"

    def test_loop_ends_on_window_close(self, run_edit):
        ed, _ = run_edit(None, events=[QUIT])
        assert ed.running is False

    def test_loop_ends_on_escape(self, run_edit):
        ed, result = run_edit(None, events=[ESCAPE])
        assert ed.running is False
        assert result is True

    def test_note_scale_uses_chart_bpm(self, run_edit):
        ed, _ = run_edit(sample_chart(bpm=150))
        assert ed.pixels_per_beat == pytest.approx(
            (LINE_Y + 70) / (APPROACH_TIME["5"] * 150 / 60)
        )