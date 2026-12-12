import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import datetime
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame

import charts
import menu as menu_module
from menu import Menu


def click(pos):
    """A left mouse click at pos."""
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)


class FakeSong:
    """Stands in for Song: records how it was made and 'plays' instantly."""

    instances: list = []
    loaded = True
    stopped = False
    points = 1234

    @classmethod
    def reset(cls):
        cls.instances = []
        cls.loaded = True
        cls.stopped = False
        cls.points = 1234

    def __init__(self, screen, file, difficulty, **kwargs):
        self.file = file
        self.difficulty = difficulty
        self.kwargs = kwargs
        self.song = object() if FakeSong.loaded else None
        self.chart_notes = [] if FakeSong.loaded else None
        self.stopped = FakeSong.stopped
        self.score = SimpleNamespace(points=FakeSong.points)
        self.played = False
        FakeSong.instances.append(self)

    def play(self):
        self.played = True


class FakeEditor:
    """Stands in for Editor: records (name, filename) instead of opening."""

    calls: list = []
    on_edit = None  # optional function(name, filename) run inside edit()

    @classmethod
    def reset(cls):
        cls.calls = []
        cls.on_edit = None

    def __init__(self, screen):
        self.screen = screen

    def edit(self, name, filename):
        FakeEditor.calls.append((name, filename))
        if FakeEditor.on_edit is not None:
            FakeEditor.on_edit(name, filename)
        return True


class MenuTestCase(unittest.TestCase):
    """Builds a Menu that uses temp folders and the fakes above."""

    @classmethod
    def setUpClass(cls):
        pygame.init()

    def patch_attr(self, target, name, value):
        patcher = patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.charts_dir = self.root / "Chart Files"
        self.charts_dir.mkdir()
        self.lb_file = self.root / "leaderboard.json"

        self.patch_attr(menu_module, "CHARTS_DIR", self.charts_dir)
        self.patch_attr(charts, "CHARTS_DIR", self.charts_dir)
        self.patch_attr(menu_module, "Song", FakeSong)
        self.patch_attr(menu_module, "Editor", FakeEditor)
        self.patch_attr(Menu, "LEADERBOARD_FILE", str(self.lb_file))

        cache_patcher = patch.dict(charts._cached_charts, clear=True)
        cache_patcher.start()
        self.addCleanup(cache_patcher.stop)

        FakeSong.reset()
        FakeEditor.reset()

        self.screen = pygame.Surface((1200, 900))
        self.menu = Menu(self.screen)

    # helpers
    def click_button(self, button):
        """Click the middle of a button; returns handle_event's result."""
        return self.menu.handle_event(click(button.rect.center))

    def open_panel(self, index=0):
        """Go to song select and open the info panel of an official song."""
        self.menu._open_song_select()
        self.menu._set_panel_song(self.menu.song_list[index])

    def write_chart(self, name, display_name=None, raw=None):
        """Create a chart file in the temp Chart Files folder."""
        data = {"filename": name, "audio": None, "bpm": 120, "beats": 4, "charts": {}}
        if display_name is not None:
            data["display_name"] = display_name
        text = raw if raw is not None else json.dumps(data)
        (self.charts_dir / f"{name}.json").write_text(text, encoding="utf-8")


class TestStartup(MenuTestCase):
    def test_starts_on_the_main_menu_with_default_settings(self):
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)
        self.assertEqual(self.menu.volume, 50)
        self.assertEqual(self.menu.offset, 0.0)
        self.assertEqual(self.menu.difficulty, "easy")

    def test_has_four_official_songs(self):
        self.assertEqual(len(self.menu.song_list), 4)


class TestMainMenu(MenuTestCase):
    def test_play_opens_song_select(self):
        self.click_button(self.menu.btn_play)
        self.assertEqual(self.menu.current_state, Menu.SELECT_SONG)

    def test_leaderboard_button_opens_the_leaderboard(self):
        self.click_button(self.menu.btn_leaderboard)
        self.assertEqual(self.menu.current_state, Menu.LEADERBOARD)

    def test_quit_requests_quitting(self):
        self.assertTrue(self.click_button(self.menu.btn_quit))

    def test_other_clicks_do_not_quit(self):
        self.assertFalse(self.click_button(self.menu.btn_play))
        self.menu.current_state = Menu.MAIN_MENU
        self.assertFalse(self.menu.handle_event(click((5, 5))))
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)


class TestSettings(MenuTestCase):
    def test_volume_changes_in_steps_of_10_and_is_clamped(self):
        self.menu._change_volume(10)
        self.assertEqual(self.menu.volume, 60)
        self.menu._change_volume(1000)
        self.assertEqual(self.menu.volume, 100)
        self.menu._change_volume(-1000)
        self.assertEqual(self.menu.volume, 0)

    def test_offset_changes_in_tenths_and_is_clamped(self):
        for _ in range(3):
            self.menu._change_offset(0.1)
        self.assertEqual(self.menu.offset, 0.3)  # no float drift
        self.menu._change_offset(5)
        self.assertEqual(self.menu.offset, 1.0)
        self.menu._change_offset(-5)
        self.assertEqual(self.menu.offset, -1.0)

    def test_panel_buttons_change_volume_and_offset(self):
        self.open_panel()
        self.click_button(self.menu.btn_panel_vol_up)
        self.assertEqual(self.menu.volume, 60)
        self.click_button(self.menu.btn_panel_vol_down)
        self.click_button(self.menu.btn_panel_vol_down)
        self.assertEqual(self.menu.volume, 40)
        self.click_button(self.menu.btn_panel_offset_up)
        self.assertEqual(self.menu.offset, 0.1)
        self.click_button(self.menu.btn_panel_offset_down)
        self.click_button(self.menu.btn_panel_offset_down)
        self.assertEqual(self.menu.offset, -0.1)

    def test_panel_buttons_do_nothing_while_the_panel_is_closed(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_panel_vol_up)
        self.assertEqual(self.menu.volume, 50)


class TestSongSelect(MenuTestCase):
    def test_clicking_a_song_opens_its_panel(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_songs[1])
        self.assertEqual(self.menu.panel_song, self.menu.song_list[1])

    def test_close_button_closes_the_panel(self):
        self.open_panel()
        self.click_button(self.menu.btn_panel_close)
        self.assertIsNone(self.menu.panel_song)

    def test_back_returns_to_the_main_menu(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_back_select)
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)

    def test_difficulty_buttons_change_the_difficulty(self):
        self.open_panel()
        for name in ("hard", "normal", "easy"):
            self.click_button(self.menu.btn_difficulty[name])
            self.assertEqual(self.menu.difficulty, name)

    def test_difficulty_buttons_do_nothing_while_the_panel_is_closed(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_difficulty["hard"])
        self.assertEqual(self.menu.difficulty, "easy")

    def test_tabs_switch_between_official_and_custom(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_tab_custom)
        self.assertEqual(self.menu.song_tab, Menu.TAB_CUSTOM)
        self.click_button(self.menu.btn_tab_official)
        self.assertEqual(self.menu.song_tab, Menu.TAB_OFFICIAL)

    def test_song_list_is_split_into_pages_of_four(self):
        self.menu._open_song_select()
        self.menu.custom_song_list = [
            {"title": f"Custom {i}", "file": f"c{i}"} for i in range(9)
        ]
        self.click_button(self.menu.btn_tab_custom)
        self.assertEqual(self.menu._page_count(), 3)
        self.assertEqual(len(self.menu.visible_songs), 4)

        self.click_button(self.menu.btn_page_next)
        self.click_button(self.menu.btn_page_next)
        self.assertEqual(self.menu.song_page, 2)
        self.assertEqual(len(self.menu.visible_songs), 1)

        self.click_button(self.menu.btn_page_prev)
        self.assertEqual(self.menu.song_page, 1)

    def test_one_page_when_there_are_few_songs(self):
        self.assertEqual(self.menu._page_count(), 1)

    def test_fit_text_keeps_short_text_and_shortens_long_text(self):
        self.assertEqual(self.menu._fit_text("Short"), "Short")
        long_text = "A very long song title that cannot possibly fit " * 3
        fitted = self.menu._fit_text(long_text)
        self.assertTrue(fitted.endswith("..."))
        self.assertLessEqual(self.menu.font_button.size(fitted)[0], 270)


class TestCustomSongs(MenuTestCase):
    def test_finds_custom_charts_but_not_official_ones(self):
        self.write_chart("SRGS1", "Official")
        self.write_chart("My_Song", "Cool Song")
        (self.charts_dir / "notes.txt").write_text("not a chart")
        self.menu._load_custom_songs()
        self.assertEqual(
            self.menu.custom_song_list, [{"title": "Cool Song", "file": "My_Song"}]
        )

    def test_title_falls_back_to_the_file_name(self):
        self.write_chart("My_Song")  # no display name
        self.menu._load_custom_songs()
        self.assertEqual(self.menu.custom_song_list[0]["title"], "My Song")

    def test_broken_chart_file_still_appears_in_the_list(self):
        self.write_chart("Broken_One", raw="{not json")
        self.menu._load_custom_songs()
        self.assertEqual(
            self.menu.custom_song_list, [{"title": "Broken One", "file": "Broken_One"}]
        )

    def test_missing_charts_folder_gives_an_empty_list(self):
        missing = self.root / "nope"
        self.patch_attr(menu_module, "CHARTS_DIR", missing)
        self.menu._load_custom_songs()
        self.assertEqual(self.menu.custom_song_list, [])


class TestEditorButton(MenuTestCase):
    def test_label_is_new_chart_without_a_panel_and_edit_chart_with_one(self):
        self.menu._open_song_select()
        self.assertEqual(self.menu.btn_editor.text, "New Chart")
        self.write_chart("Cool", "Cool Song")
        self.menu._open_song_select()
        self.menu._set_panel_song(self.menu.custom_song_list[0])
        self.assertEqual(self.menu.btn_editor.text, "Edit Chart")

    def test_editor_is_allowed_for_new_and_custom_but_not_official(self):
        self.menu._open_song_select()
        self.assertTrue(self.menu._editor_allowed())

        self.menu._set_panel_song(self.menu.song_list[0])
        self.assertFalse(self.menu._editor_allowed())

        custom = {"title": "Cool Song", "file": "Cool"}
        self.menu.custom_song_list = [custom]
        self.menu._set_panel_song(custom)
        self.assertTrue(self.menu._editor_allowed())

    def test_official_songs_cannot_be_opened_in_the_editor(self):
        self.menu._open_editor(self.menu.song_list[0])
        self.assertEqual(FakeEditor.calls, [])

    def test_new_chart_gets_the_first_free_name(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_editor)
        self.assertEqual(FakeEditor.calls, [("Custom", "Custom")])

        self.write_chart("Custom")
        self.click_button(self.menu.btn_editor)
        self.assertEqual(FakeEditor.calls[-1], ("Custom 1", "Custom_1"))

    def test_new_chart_switches_to_the_custom_tab(self):
        self.menu._open_song_select()
        self.click_button(self.menu.btn_editor)
        self.assertEqual(self.menu.song_tab, Menu.TAB_CUSTOM)

    def test_editing_a_custom_song_passes_its_title_and_file(self):
        self.write_chart("Cool", "Cool Song")
        self.menu._open_song_select()
        self.menu._set_panel_song(self.menu.custom_song_list[0])
        self.click_button(self.menu.btn_editor)
        self.assertEqual(FakeEditor.calls, [("Cool Song", "Cool")])

    def test_panel_closes_and_new_charts_show_up_after_editing(self):
        FakeEditor.on_edit = lambda name, filename: self.write_chart(filename, name)
        self.menu._open_song_select()
        self.click_button(self.menu.btn_editor)
        self.assertIsNone(self.menu.panel_song)
        self.assertEqual(
            self.menu.custom_song_list, [{"title": "Custom", "file": "Custom"}]
        )

    def test_unsaved_edits_in_the_cache_are_discarded_after_editing(self):
        self.write_chart("Cool", "Cool Song")
        self.menu._open_song_select()
        charts._cached_charts["Cool"] = {"unsaved": True}
        self.menu._open_editor(self.menu.custom_song_list[0])
        # The song list is rebuilt afterwards, which re-reads the file
        self.assertEqual(
            charts._cached_charts["Cool"]["display_name"], "Cool Song"
        )


class TestLeaderboardScores(MenuTestCase):
    def read_saved(self):
        return json.loads(self.lb_file.read_text(encoding="utf-8"))

    def test_score_key_combines_song_and_difficulty(self):
        self.assertEqual(self.menu._score_key("SRGS1", "easy"), "SRGS1|easy")

    def test_records_score_and_todays_date(self):
        self.menu._record_score("SRGS1", "easy", 500)
        entry = self.menu.leaderboard["SRGS1|easy"][0]
        self.assertEqual(entry["score"], 500)
        self.assertEqual(entry["date"], datetime.date.today().isoformat())

    def test_zero_and_negative_scores_are_ignored(self):
        self.menu._record_score("SRGS1", "easy", 0)
        self.menu._record_score("SRGS1", "easy", -5)
        self.assertEqual(self.menu.leaderboard, {})
        self.assertFalse(self.lb_file.exists())

    def test_scores_are_sorted_highest_first(self):
        for points in (100, 300, 200):
            self.menu._record_score("SRGS1", "easy", points)
        scores = [e["score"] for e in self.menu.leaderboard["SRGS1|easy"]]
        self.assertEqual(scores, [300, 200, 100])

    def test_only_the_top_10_are_kept(self):
        for i in range(1, 13):
            self.menu._record_score("SRGS1", "easy", i * 100)
        scores = [e["score"] for e in self.menu.leaderboard["SRGS1|easy"]]
        self.assertEqual(scores, [i * 100 for i in range(12, 2, -1)])

    def test_each_song_and_difficulty_has_its_own_list(self):
        self.menu._record_score("SRGS1", "easy", 100)
        self.menu._record_score("SRGS1", "hard", 200)
        self.menu._record_score("SRGS2", "easy", 300)
        self.assertEqual(
            set(self.menu.leaderboard), {"SRGS1|easy", "SRGS1|hard", "SRGS2|easy"}
        )

    def test_scores_are_saved_and_loaded_by_a_new_menu(self):
        self.menu._record_score("SRGS1", "easy", 777)
        self.assertEqual(self.read_saved()["SRGS1|easy"][0]["score"], 777)
        reloaded = Menu(self.screen)
        self.assertEqual(reloaded.leaderboard, self.menu.leaderboard)

    def test_broken_or_wrong_shaped_files_are_ignored(self):
        for text in ("not json", "[1, 2, 3]"):
            with self.subTest(text=text):
                self.lb_file.write_text(text, encoding="utf-8")
                self.assertEqual(Menu(self.screen).leaderboard, {})

    def test_invalid_entries_are_filtered_out_when_loading(self):
        data = {
            "a|easy": [{"score": 5}, {"score": "x"}, "bad", {"date": "d"}],
            "b|easy": "not a list",
        }
        self.lb_file.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(Menu(self.screen).leaderboard, {"a|easy": [{"score": 5}]})

    def test_failing_to_save_does_not_crash(self):
        self.patch_attr(Menu, "LEADERBOARD_FILE", str(self.root / "no_dir" / "lb.json"))
        self.menu._record_score("SRGS1", "easy", 100)  # must not raise
        self.assertEqual(len(self.menu.leaderboard["SRGS1|easy"]), 1)


class TestLeaderboardScreen(MenuTestCase):
    def setUp(self):
        super().setUp()
        self.menu._open_leaderboard()

    def test_next_and_previous_move_through_the_songs_and_wrap(self):
        self.click_button(self.menu.btn_lb_next)
        self.assertEqual(self.menu.lb_index, 1)
        self.menu.lb_index = 0
        self.click_button(self.menu.btn_lb_prev)
        self.assertEqual(self.menu.lb_index, len(self.menu.lb_songs) - 1)
        self.click_button(self.menu.btn_lb_next)
        self.assertEqual(self.menu.lb_index, 0)

    def test_difficulty_buttons_change_the_shown_difficulty(self):
        self.click_button(self.menu.btn_lb_difficulty["hard"])
        self.assertEqual(self.menu.lb_difficulty, "hard")

    def test_back_returns_to_the_main_menu(self):
        self.click_button(self.menu.btn_back_leaderboard)
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)

    def test_custom_songs_are_included(self):
        self.write_chart("Cool", "Cool Song")
        self.menu._open_leaderboard()
        self.assertEqual(len(self.menu.lb_songs), 5)
        self.assertEqual(self.menu.lb_songs[-1]["file"], "Cool")

    def test_reopening_keeps_the_selected_song(self):
        self.menu.lb_index = 2
        self.menu._open_leaderboard()
        self.assertEqual(self.menu.lb_songs[self.menu.lb_index]["file"], "SRGS3")

    def test_shifting_with_no_songs_does_nothing(self):
        self.menu.lb_songs = []
        self.menu._shift_lb_song(1)
        self.assertEqual(self.menu.lb_index, 0)


class TestStartSong(MenuTestCase):
    def start(self, index=0):
        self.menu._start_song(self.menu.song_list[index])

    def test_play_button_in_the_panel_starts_the_song(self):
        self.open_panel(2)
        self.click_button(self.menu.btn_panel_play)
        self.assertEqual(FakeSong.instances[0].file, "SRGS3")
        self.assertTrue(FakeSong.instances[0].played)

    def test_song_gets_the_selected_difficulty_volume_and_offset(self):
        self.menu.difficulty = "hard"
        self.menu.volume = 80
        self.menu.offset = 0.3
        self.start()
        song = FakeSong.instances[0]
        self.assertEqual(song.difficulty, "hard")
        self.assertEqual(song.kwargs, {"volume": 0.8, "offset": 0.3})

    def test_finished_song_shows_the_score_and_records_it(self):
        self.start()
        self.assertEqual(self.menu.current_state, Menu.PLAY_GAME)
        self.assertEqual(self.menu.points, 1234)
        self.assertEqual(self.menu.leaderboard["SRGS1|easy"][0]["score"], 1234)
        self.assertIsNone(self.menu.song)

    def test_quitting_a_song_goes_to_the_main_menu_without_a_score(self):
        FakeSong.stopped = True
        self.start()
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)
        self.assertEqual(self.menu.leaderboard, {})

    def test_song_that_cannot_load_shows_an_error_and_stays_put(self):
        FakeSong.loaded = False
        self.menu._open_song_select()
        self.start()
        self.assertIn("Song One", self.menu.load_error)
        self.assertIn("easy", self.menu.load_error)
        self.assertFalse(FakeSong.instances[0].played)
        self.assertEqual(self.menu.current_state, Menu.SELECT_SONG)

    def test_main_menu_button_on_the_score_screen_goes_back(self):
        self.menu.current_state = Menu.PLAY_GAME
        self.click_button(self.menu.btn_back_play)
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)


class TestDraw(MenuTestCase):
    """Every screen should draw without errors."""

    def test_main_menu_and_score_screen(self):
        for state in (Menu.MAIN_MENU, Menu.PLAY_GAME):
            with self.subTest(state=state):
                self.menu.current_state = state
                self.menu.draw()

    def test_leaderboard_with_and_without_scores(self):
        self.menu._open_leaderboard()
        self.menu.draw()
        self.menu._record_score("SRGS1", "easy", 1500)
        self.menu.draw()

    def test_song_select_variations(self):
        self.menu._open_song_select()
        self.menu.draw()  # plain list

        self.menu.custom_song_list = [
            {"title": f"Custom {i}", "file": f"c{i}"} for i in range(9)
        ]
        self.menu._set_song_tab(Menu.TAB_CUSTOM)
        self.menu.draw()  # several pages

        self.menu.custom_song_list = []
        self.menu._refresh_song_buttons()
        self.menu.draw()  # "No custom songs found yet."

        self.menu._set_song_tab(Menu.TAB_OFFICIAL)
        self.menu._set_panel_song(self.menu.song_list[0])
        self.menu.load_error = "Could not load it."
        self.menu.draw()  # info panel with an error

    def test_drawing_fills_the_screen_with_a_black_background(self):
        self.menu.draw()
        self.assertEqual(self.screen.get_at((0, 0))[:3], (0, 0, 0))