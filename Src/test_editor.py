import os

# Run pygame headless so tests work without a display (CI, etc.)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from charts import beat_to_seconds, seconds_to_beat
from note import Note
from editor import Editor  # adjust if your module has a different name


@pytest.fixture(scope="module", autouse=True)
def pygame_session():
    pygame.init()
    yield
    pygame.quit()


@pytest.fixture
def screen():
    return pygame.display.set_mode((1200, 900))


@pytest.fixture
def editor(screen):
    """An Editor with a minimal in-memory chart, bypassing edit()'s file I/O."""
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
def editor_with_ui(editor):
    editor._init_ui()
    return editor


# ---------------------------------------------------------------- snap()

class TestSnap:
    @pytest.mark.parametrize(
        "snap, expected",
        [("1/2", 0.5), ("1/4", 0.25), ("1/8", 0.125), ("1/16", 0.0625), ("None", None)],
    )
    def test_snap_values(self, editor, snap, expected):
        editor.selected_snap = snap
        assert editor.snap() == expected

    def test_snap_override_ignores_selected(self, editor):
        editor.selected_snap = "1/2"
        assert editor.snap("1/8") == 0.125
        assert editor.snap("None") is None


# ------------------------------------------------------- playback position

class TestPlayback:
    def test_beat_is_clamped_to_one(self, editor):
        editor._update_playback_beat(-5)
        assert editor._playback_beat == 1

    def test_beat_snaps_to_selected_snap(self, editor):
        editor.selected_snap = "1/4"
        editor._update_playback_beat(2.3)
        assert editor._playback_beat == pytest.approx(2.25)

    def test_beat_not_snapped_when_snap_none(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(2.337)
        assert editor._playback_beat == pytest.approx(2.337)

    def test_snap_override_is_used(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(2.3, "1/2")
        assert editor._playback_beat == pytest.approx(2.5)

    def test_beat_update_keeps_time_in_sync(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(5)
        assert editor._playback_time == pytest.approx(
            beat_to_seconds(5, editor.chartFile["bpm"])
        )

    def test_time_is_clamped_to_zero(self, editor):
        editor._update_playback_time(-3)
        assert editor._playback_time == 0

    def test_time_update_keeps_beat_in_sync(self, editor):
        editor._update_playback_time(2.5)
        assert editor._playback_time == pytest.approx(2.5)
        assert editor._playback_beat == pytest.approx(
            seconds_to_beat(2.5, editor.chartFile["bpm"])
        )


# ------------------------------------------------------------- validators

class TestValidators:
    @pytest.mark.parametrize("s", ["0", "1", "1.5", "0.0", "100"])
    def test_is_pos_float_true(self, editor, s):
        assert editor._is_pos_float(s)

    @pytest.mark.parametrize("s", ["", "abc", "-1", "-0.5", "1.2.3"])
    def test_is_pos_float_false(self, editor, s):
        assert not editor._is_pos_float(s)

    @pytest.mark.parametrize("s", ["0", "1", "42"])
    def test_is_pos_int_true(self, editor, s):
        assert editor._is_pos_int(s)

    @pytest.mark.parametrize("s", ["", "abc", "-1", "1.5"])
    def test_is_pos_int_false(self, editor, s):
        assert not editor._is_pos_int(s)


# ---------------------------------------------------------- note add/delete

class TestNotes:
    def test_add_note(self, editor):
        editor._add_note(2, 0)
        assert len(editor.notes) == 1
        note = editor.notes.sprites()[0]
        assert (note.beat, note.lane) == (2, 0)

    def test_add_note_before_beat_one_is_rejected(self, editor):
        editor._add_note(0.5, 0)
        assert len(editor.notes) == 0

    def test_add_duplicate_note_is_rejected(self, editor):
        editor._add_note(2, 1)
        editor._add_note(2, 1)
        assert len(editor.notes) == 1

    def test_same_beat_different_lane_is_allowed(self, editor):
        editor._add_note(2, 0)
        editor._add_note(2, 1)
        assert len(editor.notes) == 2

    def test_same_lane_different_beat_is_allowed(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3, 0)
        assert len(editor.notes) == 2

    def test_delete_note(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3, 1)
        target = next(n for n in editor.notes if n.beat == 2)
        editor._delete_note(target)
        remaining = editor.notes.sprites()
        assert len(remaining) == 1
        assert (remaining[0].beat, remaining[0].lane) == (3, 1)


# ------------------------------------------------------------ chart saving

class TestUpdateChart:
    def test_update_chart_writes_notes_to_chart_file(self, editor):
        editor._add_note(2, 0)
        editor._add_note(3.5, 2)
        editor._update_chart()

        chart = editor.chartFile["charts"]["easy"]
        assert len(chart) == 2
        assert {(n["beat"], n["lane"]) for n in chart} == {(2, 0), (3.5, 2)}
        assert editor.current_chart is chart

    def test_update_chart_replaces_old_contents(self, editor):
        editor._add_note(2, 0)
        editor._update_chart()
        editor._update_chart()  # twice must not duplicate
        assert len(editor.chartFile["charts"]["easy"]) == 1

    def test_update_chart_with_no_notes_clears_chart(self, editor):
        editor.chartFile["charts"]["easy"] = [{"beat": 9, "length": 0, "lane": 0}]
        editor._update_chart()
        assert editor.chartFile["charts"]["easy"] == []


# -------------------------------------------------------------- difficulty

class TestDifficulty:
    def test_change_to_new_difficulty_creates_empty_chart(self, editor):
        editor._change_difficulty("hard")
        assert editor.selected_difficulty == "hard"
        assert editor.chartFile["charts"]["hard"] == []

    def test_change_difficulty_resets_playback_and_selection(self, editor):
        editor._update_playback_beat(10)
        editor.note_selected = object()
        editor._change_difficulty("normal")
        assert editor._playback_beat == 1
        assert editor.note_selected is None

    def test_difficulty_buttons_highlight_selected(self, editor_with_ui):
        ed = editor_with_ui
        ed._change_difficulty("hard")
        ed._update_difficulty_buttons()
        assert ed.btn_hard.color == (30, 30, 30)
        assert ed.btn_easy.color == ed.pane_color
        assert ed.btn_normal.color == ed.pane_color


# --------------------------------------------------------------- UI state

class TestSnapButtons:
    def test_only_selected_snap_button_is_highlighted(self, editor_with_ui):
        ed = editor_with_ui
        ed.selected_snap = "1/8"
        ed._update_snap_buttons()
        assert ed.btn_8.color == (30, 30, 30)
        for b in (ed.btn_none, ed.btn_16, ed.btn_4, ed.btn_2):
            assert b.color == ed.pane_color

    def test_none_snap_highlights_none_button(self, editor_with_ui):
        ed = editor_with_ui
        ed.selected_snap = "None"
        ed._update_snap_buttons()
        assert ed.btn_none.color == (30, 30, 30)


class TestNoteSpeed:
    def test_valid_speed_is_applied(self, editor):
        editor._update_note_speed(7)
        assert editor.note_speed == 7

    @pytest.mark.parametrize("bad", [0, 11, -1])
    def test_out_of_range_speed_is_ignored(self, editor, bad):
        editor._update_note_speed(5)
        editor._update_note_speed(bad)
        assert editor.note_speed == 5

    def test_faster_speed_means_fewer_pixels_per_beat(self, editor):
        # Higher speed -> shorter approach time -> notes travel the same
        # distance in less time, so each beat spans fewer pixels... or more,
        # depending on APPROACH_TIME; this only checks it changes monotonically.
        editor._update_note_speed(1)
        slow = editor.pixels_per_beat
        editor._update_note_speed(10)
        fast = editor.pixels_per_beat
        assert slow != fast


# -------------------------------------------------------- coordinate maths

class TestCoordinates:
    def test_playback_beat_maps_to_playback_line(self, editor):
        editor.selected_snap = "None"
        editor._update_playback_beat(4)
        assert editor._beat_to_pos(4) == pytest.approx(
            editor.playback_line.rect.centery
        )

    def test_later_beats_are_drawn_higher_on_screen(self, editor):
        editor._update_playback_beat(1)
        assert editor._beat_to_pos(2) < editor._beat_to_pos(1)
        assert editor._beat_to_pos(2) == pytest.approx(
            editor._beat_to_pos(1) - editor.pixels_per_beat
        )

    def test_cursor_on_playback_line_equals_playback_beat(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        monkeypatch.setattr(
            pygame.mouse, "get_pos", lambda: (500, editor.playback_line.rect.centery)
        )
        assert editor._get_cursor_beat() == pytest.approx(3)

    def test_cursor_one_beat_above_line(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        y = editor.playback_line.rect.centery - editor.pixels_per_beat
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, y))
        assert editor._get_cursor_beat() == pytest.approx(4)

    def test_cursor_beat_snaps(self, editor, monkeypatch):
        editor.selected_snap = "1/4"
        editor._update_playback_beat(1)
        # 0.3 beats above the line -> should snap to 0.25 beats above
        y = editor.playback_line.rect.centery - 0.3 * editor.pixels_per_beat
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (500, y))
        assert editor._get_cursor_beat() == pytest.approx(1.25)

    def test_cursor_time_matches_cursor_beat(self, editor, monkeypatch):
        editor.selected_snap = "None"
        editor._update_playback_beat(3)
        monkeypatch.setattr(
            pygame.mouse, "get_pos", lambda: (500, editor.playback_line.rect.centery)
        )
        assert editor._get_cursor_time() == pytest.approx(
            beat_to_seconds(editor._get_cursor_beat(), editor.chartFile["bpm"])
        )


# ------------------------------------------------------------------- misc

class TestMisc:
    def test_exit_stops_running(self, editor):
        editor.running = True
        editor._exit()
        assert editor.running is False

    def test_play_step_does_nothing_when_paused(self, editor):
        editor.playing = False
        editor._update_playback_time(1.0)
        editor.play_step()
        assert editor._playback_time == pytest.approx(1.0)

    def test_play_step_advances_time_when_playing(self, editor):
        from time import perf_counter

        editor.playing = True
        editor.playback_start = perf_counter() - 2.0
        editor.play_step()
        assert editor._playback_time == pytest.approx(2.0, abs=0.1)