import os
from unittest.mock import MagicMock, patch

import pytest

# Configure headless SDL drivers before importing pygame so tests never open windows
# or fail when no audio/video hardware is present.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import song as song_module  # noqa: E402
from note import Note  # noqa: E402
from song import Song  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    """Initialize pygame once for the test module and tear down afterward."""
    pygame.init()
    pygame.font.init()
    yield
    pygame.font.quit()
    pygame.quit()


@pytest.fixture
def screen():
    """Provide a standard 1200x800 surface matching the pause button layout."""
    return pygame.display.set_mode((1200, 800))


@pytest.fixture
def mock_dependencies():
    """Patch external dependencies of Song with controllable defaults."""
    sample_notes = [
        {"lane": 0, "beat": 1.0, "length": 0.0},
        {"lane": 1, "beat": 2.0, "length": 0.5},
        {"lane": 2, "beat": 3.0, "length": 0.0},
    ]

    with (
        patch.object(song_module, "get_chart_data") as mock_get_chart_data,
        patch.object(song_module, "find_song") as mock_find_song,
        patch.object(song_module, "get_chart_notes") as mock_get_chart_notes,
        patch.object(song_module, "JudgementLine") as mock_judgement_line,
        patch.object(song_module, "Score") as mock_score_cls,
        patch.object(song_module, "ScoreHUD") as mock_hud_cls,
        patch.object(song_module, "Button") as mock_button_cls,
        patch.object(song_module, "get_accuracy") as mock_get_accuracy,
    ):
        mock_get_chart_data.return_value = {
            "audio": "test_track.ogg",
            "bpm": 120,
        }
        mock_find_song.return_value = "/fake/path/test_track.ogg"
        mock_get_chart_notes.return_value = [dict(n) for n in sample_notes]

        # Configure a realistic JudgementLine mock with image & rect
        jl_instance = MagicMock()
        jl_instance.image = pygame.Surface((1200, 10))
        jl_instance.rect = jl_instance.image.get_rect(center=(600, 640))
        mock_judgement_line.return_value = jl_instance

        score_instance = MagicMock()
        mock_score_cls.return_value = score_instance

        hud_instance = MagicMock()
        mock_hud_cls.return_value = hud_instance

        # Two buttons are created in Song.__init__: resume then quit
        btn_resume = MagicMock()
        btn_resume.is_clicked.return_value = False
        btn_quit = MagicMock()
        btn_quit.is_clicked.return_value = False
        mock_button_cls.side_effect = [btn_resume, btn_quit]

        mock_get_accuracy.return_value = "perfect"

        yield {
            "get_chart_data": mock_get_chart_data,
            "find_song": mock_find_song,
            "get_chart_notes": mock_get_chart_notes,
            "JudgementLine": mock_judgement_line,
            "Score": mock_score_cls,
            "ScoreHUD": mock_hud_cls,
            "Button": mock_button_cls,
            "btn_resume": btn_resume,
            "btn_quit": btn_quit,
            "get_accuracy": mock_get_accuracy,
            "score": score_instance,
            "hud": hud_instance,
            "judgement_line": jl_instance,
        }


def make_real_note(
    screen: pygame.Surface,
    lane: int = 0,
    beat: float = 1.0,
    length: float = 0.0,
    bpm: float = 120.0,
    speed: int = 5,
    target_y: int = 640,
    y: int = 500,
    active: bool = True,
    world_position: float = 600.0,
    start_y: float = 0.0,
) -> Note:
    """Create a real Note instance so isinstance(note, Note) checks pass."""
    note = Note(lane, beat, length, bpm, screen, speed, target_y)
    note.rect.y = y
    note.rect.centery = y + note.rect.height // 2
    note.active = active
    note.world_position = world_position
    note.start_pos = (note.rect.centerx, start_y)
    return note


# ---------------------------------------------------------------------------
# Initialization & Chart Loading Tests
# ---------------------------------------------------------------------------


class TestSongInitialization:
    def test_init_success_populates_attributes_and_notes(
        self, screen, mock_dependencies
    ):
        song = Song(
            screen=screen,
            song="SRGS1",
            difficulty="normal",
            note_speed=7,
            volume=0.8,
            offset=-0.05,
        )

        assert song.screen is screen
        assert song.screen_width == 1200
        assert song.screen_height == 800
        assert song.difficulty == "normal"
        assert song.bpm == 120
        assert song.song == "/fake/path/test_track.ogg"
        assert song.volume == pytest.approx(0.8)
        assert song.offset == pytest.approx(-0.05)
        assert song.paused is False
        assert song.stopped is False
        assert song.channel is None
        assert len(song.notes) == 3
        assert len(song.active_notes) == 0

        mock_dependencies["JudgementLine"].assert_called_once_with(
            (255, 255, 255), 1200, 10, 600, 640
        )

    def test_init_missing_chart_returns_early(self, screen, mock_dependencies):
        mock_dependencies["get_chart_data"].return_value = None

        song = Song(screen=screen, song="NONEXISTENT")

        assert song.chart_file is None
        assert song.song is None
        assert song.chart_notes is None
        assert not hasattr(song, "score")

    def test_init_chart_with_no_audio_sets_song_none(
        self, screen, mock_dependencies
    ):
        mock_dependencies["get_chart_data"].return_value = {
            "audio": None,
            "bpm": 140,
        }

        song = Song(screen=screen, song="NO_AUDIO_CHART")

        assert song.song is None
        assert song.bpm == 140
        mock_dependencies["find_song"].assert_not_called()

    def test_init_notes_returns_false_when_chart_notes_is_none(
        self, screen, mock_dependencies
    ):
        mock_dependencies["get_chart_notes"].return_value = None

        song = Song(screen=screen, song="SRGS1", difficulty="hard")

        assert song.chart_notes is None
        assert len(song.notes) == 0
        assert not hasattr(song, "hud")


# ---------------------------------------------------------------------------
# Timing & Note Update Tests
# ---------------------------------------------------------------------------


class TestTimingAndNotes:
    def test_get_current_time_uses_perf_counter_delta(self, screen, mock_dependencies):
        song = Song(screen=screen)
        song.start_time = 100.0

        with patch.object(song_module.time, "perf_counter", return_value=102.35):
            assert song._get_current_time() == pytest.approx(2.35)

    def test_check_active_notes_toggles_active_and_group(self, screen, mock_dependencies):
        song = Song(screen=screen)
        song.notes.empty()

        n_active = make_real_note(screen, lane=0, world_position=150.0, start_y=100.0)
        n_equal = make_real_note(screen, lane=1, world_position=100.0, start_y=100.0)
        n_future = make_real_note(screen, lane=2, world_position=50.0, start_y=100.0)
        song.notes.add(n_active, n_equal, n_future)

        song.check_active_notes()

        assert n_active.active is True
        assert n_equal.active is True
        assert n_future.active is False
        assert set(song.active_notes) == {n_active, n_equal}

    def test_update_notes_calls_update_pos_and_refreshes_active_notes(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.current_time = 1.5
        song.notes.empty()

        note = make_real_note(screen, lane=0, world_position=200.0, start_y=50.0)
        song.notes.add(note)

        with patch.object(note, "update_pos") as mock_update_pos:
            song.update_notes()

        mock_update_pos.assert_called_once_with(1.5)
        assert note in song.active_notes


# ---------------------------------------------------------------------------
# Input Handling Tests
# ---------------------------------------------------------------------------


class TestInputHandling:
    @pytest.mark.parametrize(
        "key,expected_lane",
        [
            (pygame.K_d, 0),
            (pygame.K_f, 1),
            (pygame.K_j, 2),
            (pygame.K_k, 3),
        ],
    )
    def test_lane_key_hits_matching_note_and_removes_it(
        self, screen, mock_dependencies, key, expected_lane
    ):
        song = Song(screen=screen)
        song.current_time = 1.0
        song.notes.empty()
        song.active_notes.empty()

        target_note = make_real_note(screen, lane=expected_lane, y=600)
        other_lane_note = make_real_note(
            screen, lane=(expected_lane + 1) % 4, y=600
        )
        song.notes.add(target_note, other_lane_note)
        song.active_notes.add(target_note, other_lane_note)

        event = pygame.event.Event(pygame.KEYDOWN, key=key)
        with (
            patch.object(song_module.pygame.event, "get", return_value=[event]),
            patch.object(song_module.pygame, "quit"),
        ):
            song._check_input()

        mock_dependencies["score"].score_hit.assert_called_once_with(target_note, 1.0)
        assert target_note.active is False
        assert target_note not in song.notes
        assert target_note not in song.active_notes
        assert other_lane_note in song.notes
        assert other_lane_note in song.active_notes

    def test_hit_selects_lowest_note_largest_rect_y_in_lane(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.current_time = 2.0
        song.notes.empty()
        song.active_notes.empty()

        higher_on_screen = make_real_note(screen, lane=1, y=420)
        lower_on_screen = make_real_note(screen, lane=1, y=590)
        song.notes.add(higher_on_screen, lower_on_screen)
        song.active_notes.add(higher_on_screen, lower_on_screen)

        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f)
        with (
            patch.object(song_module.pygame.event, "get", return_value=[event]),
            patch.object(song_module.pygame, "quit"),
        ):
            song._check_input()

        mock_dependencies["score"].score_hit.assert_called_once_with(
            lower_on_screen, 2.0
        )
        assert lower_on_screen not in song.notes
        assert higher_on_screen in song.notes

    def test_miss_accuracy_note_is_not_consumed_on_keypress(
        self, screen, mock_dependencies
    ):
        mock_dependencies["get_accuracy"].return_value = "miss"
        song = Song(screen=screen)
        song.current_time = 1.0
        song.notes.empty()
        song.active_notes.empty()

        note = make_real_note(screen, lane=0, y=500)
        song.notes.add(note)
        song.active_notes.add(note)

        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d)
        with (
            patch.object(song_module.pygame.event, "get", return_value=[event]),
            patch.object(song_module.pygame, "quit"),
        ):
            song._check_input()

        mock_dependencies["score"].score_hit.assert_not_called()
        assert note in song.notes
        assert note in song.active_notes

    def test_escape_sets_paused_true(self, screen, mock_dependencies):
        song = Song(screen=screen)
        song.current_time = 0.5
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)

        with (
            patch.object(song_module.pygame.event, "get", return_value=[event]),
            patch.object(song_module.pygame, "quit"),
        ):
            song._check_input()

        assert song.paused is True

    def test_quit_event_stops_loop_and_calls_pygame_quit(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.running = True
        song.current_time = 0.5
        event = pygame.event.Event(pygame.QUIT)

        with (
            patch.object(song_module.pygame.event, "get", return_value=[event]),
            patch.object(song_module.pygame, "quit") as mock_quit,
        ):
            song._check_input()

        assert song.running is False
        mock_quit.assert_called_once()


# ---------------------------------------------------------------------------
# Miss Detection & Rendering Tests
# ---------------------------------------------------------------------------


class TestMissAndDrawing:
    def test_check_miss_records_miss_and_removes_passed_notes(
        self, screen, mock_dependencies
    ):
        mock_dependencies["get_accuracy"].return_value = "miss"
        song = Song(screen=screen)
        song.current_time = 3.0
        song.notes.empty()
        song.active_notes.empty()

        passed_note = make_real_note(screen, lane=0, y=650)  # centery >= 640
        above_line_note = make_real_note(screen, lane=1, y=500)  # centery < 640
        song.notes.add(passed_note, above_line_note)
        song.active_notes.add(passed_note, above_line_note)

        song.check_miss()

        mock_dependencies["score"].add_hit.assert_called_once_with("miss")
        assert passed_note.active is False
        assert passed_note not in song.active_notes
        assert passed_note not in song.notes
        assert above_line_note in song.active_notes
        assert above_line_note in song.notes

    def test_draw_fills_screen_blits_line_draws_hud_and_flips(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        with (
            patch.object(screen, "fill") as mock_fill,
            patch.object(screen, "blit") as mock_blit,
            patch.object(song.active_notes, "draw") as mock_group_draw,
            patch.object(song_module.pygame.display, "flip") as mock_flip,
        ):
            song.draw()

        mock_fill.assert_called_once_with((30, 30, 30))
        mock_blit.assert_called_once_with(
            mock_dependencies["judgement_line"].image,
            mock_dependencies["judgement_line"].rect,
        )
        mock_group_draw.assert_called_once_with(screen)
        mock_dependencies["hud"].draw.assert_called_once_with(mock_dependencies["score"])
        mock_flip.assert_called_once()


# ---------------------------------------------------------------------------
# Pause Behavior Tests
# ---------------------------------------------------------------------------


class TestPauseMenu:
    def test_pause_resume_via_escape_unpauses_audio_and_adjusts_start_time(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.paused = True
        song.start_time = 10.0
        channel = MagicMock()
        song.channel = channel

        esc_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)

        # perf_counter calls:
        # 1) pause_started = 50.0
        # 2) end of pause delta = 53.5 -> paused for 3.5s -> start_time becomes 13.5
        with (
            patch.object(
                song_module.time, "perf_counter", side_effect=[50.0, 53.5]
            ),
            patch.object(song_module.pygame.event, "get", return_value=[esc_event]),
            patch.object(song, "draw"),
            patch.object(song_module.pygame.display, "flip"),
            patch.object(song.clock, "tick"),
        ):
            song._pause()

        channel.pause.assert_called_once()
        channel.unpause.assert_called_once()
        assert song.paused is False
        assert song.stopped is False
        assert song.start_time == pytest.approx(13.5)

    def test_pause_quit_button_sets_stopped_and_does_not_unpause_audio(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.paused = True
        song.start_time = 10.0
        channel = MagicMock()
        song.channel = channel

        dummy_event = pygame.event.Event(pygame.USEREVENT)
        mock_dependencies["btn_quit"].is_clicked.return_value = True

        with (
            patch.object(
                song_module.time, "perf_counter", side_effect=[20.0, 22.0]
            ),
            patch.object(song_module.pygame.event, "get", return_value=[dummy_event]),
            patch.object(song, "draw"),
            patch.object(song_module.pygame.display, "flip"),
            patch.object(song.clock, "tick"),
        ):
            song._pause()

        channel.pause.assert_called_once()
        channel.unpause.assert_not_called()
        assert song.stopped is True
        assert song.paused is False


# ---------------------------------------------------------------------------
# Play Loop Integration Tests
# ---------------------------------------------------------------------------


class TestPlayLoop:
    def test_play_returns_immediately_when_song_missing(self, screen, mock_dependencies):
        song = Song(screen=screen)
        song.song = None

        with patch.object(song_module.pygame.mixer, "Sound") as mock_sound_cls:
            song.play()

        mock_sound_cls.assert_not_called()

    def test_play_runs_until_song_length_and_stops_audio(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen, volume=0.75, offset=0.0)
        song.song = "/fake/path/track.ogg"

        mock_channel = MagicMock()
        mock_sound = MagicMock()
        mock_sound.get_length.return_value = 2.0
        mock_sound.play.return_value = mock_channel

        # Frame 1: elapsed 0.5s (< 2.0s)
        # Frame 2: elapsed 1.2s (< 2.0s)
        # Frame 3: elapsed 2.1s (>= 2.0s) -> loop terminates
        with (
            patch.object(
                song_module.pygame.mixer, "Sound", return_value=mock_sound
            ) as mock_sound_cls,
            patch.object(
                song_module.time,
                "perf_counter",
                side_effect=[10.0, 10.5, 11.2, 12.1],
            ),
            patch.object(song, "update_notes") as mock_update_notes,
            patch.object(song, "_check_input") as mock_check_input,
            patch.object(song, "check_miss") as mock_check_miss,
            patch.object(song, "draw") as mock_draw,
            patch.object(song.clock, "tick") as mock_tick,
        ):
            song.play()

        mock_sound_cls.assert_called_once_with("/fake/path/track.ogg")
        assert song.song_length == pytest.approx(2.0)
        mock_sound.play.assert_called_once()
        mock_channel.set_volume.assert_called_once_with(0.75)
        assert mock_update_notes.call_count == 2
        assert mock_check_input.call_count == 2
        assert mock_check_miss.call_count == 2
        assert mock_draw.call_count == 2
        assert mock_tick.call_count == 2

    def test_play_breaks_immediately_when_paused_sets_stopped(
        self, screen, mock_dependencies
    ):
        song = Song(screen=screen)
        song.song = "/fake/path/track.ogg"

        mock_channel = MagicMock()
        mock_sound = MagicMock()
        mock_sound.get_length.return_value = 60.0
        mock_sound.play.return_value = mock_channel

        def trigger_quit_in_pause():
            song.stopped = True
            song.paused = False

        def trigger_pause_on_input():
            song.paused = True

        with (
            patch.object(song_module.pygame.mixer, "Sound", return_value=mock_sound),
            patch.object(
                song_module.time, "perf_counter", side_effect=[0.0, 0.2]
            ),
            patch.object(song, "update_notes"),
            patch.object(song, "_check_input", side_effect=trigger_pause_on_input),
            patch.object(song, "_pause", side_effect=trigger_quit_in_pause),
            patch.object(song, "check_miss") as mock_check_miss,
            patch.object(song, "draw") as mock_draw,
        ):
            song.play()

        assert song.stopped is True
        mock_check_miss.assert_not_called()
        mock_draw.assert_not_called()