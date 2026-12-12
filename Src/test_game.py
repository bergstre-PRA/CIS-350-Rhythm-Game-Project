import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import unittest
from unittest.mock import MagicMock, patch

import pygame

import game as game_module  # change "game" if your file has another name
from game import Game
from menu import Menu


class FakeMenu(Menu):
    """A Menu that records what Game does with it.

    It inherits the real Menu's state constants (MAIN_MENU, PLAY_GAME, ...)
    so a Game that uses a state name Menu doesn't have fails the tests,
    but it skips all the real buttons, fonts and song loading.
    """

    def __init__(self, screen):
        self.screen = screen
        self.current_state = self.MAIN_MENU
        self.quit_requested = False  # what handle_event returns
        self.events = []             # every event Game forwarded
        self.draw_count = 0
        self.calls = []              # order of draw / flip calls

    def handle_event(self, event):
        self.events.append(event)
        return self.quit_requested

    def draw(self):
        self.draw_count += 1
        self.calls.append("menu.draw")


def quit_event():
    return pygame.event.Event(pygame.QUIT)


def key_down(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def key_up(key):
    return pygame.event.Event(pygame.KEYUP, key=key)


def click(pos=(10, 10)):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)


class GameTestCase(unittest.TestCase):
    """Builds a Game that uses FakeMenu instead of the real Menu."""

    def setUp(self):
        patcher = patch.object(game_module, "Menu", FakeMenu)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.game = Game()
        self.menu: FakeMenu = self.game.menu  # type: ignore[assignment]
        self.addCleanup(pygame.quit)

    def feed(self, *events):
        """Make pygame.event.get() return these events."""
        patcher = patch("pygame.event.get", return_value=list(events))
        patcher.start()
        self.addCleanup(patcher.stop)


class TestInit(GameTestCase):
    """Game.__init__ sets up pygame, the window and the menu."""

    def test_pygame_is_initialised(self):
        self.assertTrue(pygame.get_init())

    def test_default_window_size(self):
        self.assertEqual((self.game.width, self.game.height), (1200, 900))
        self.assertEqual(self.game.screen.get_size(), (1200, 900))

    def test_custom_window_size(self):
        game = Game(800, 600)
        self.assertEqual((game.width, game.height), (800, 600))
        self.assertEqual(game.screen.get_size(), (800, 600))

    def test_window_caption(self):
        self.assertEqual(pygame.display.get_caption()[0], "Rhythm Game")

    def test_starts_running(self):
        self.assertTrue(self.game.running)

    def test_has_a_clock(self):
        self.assertIsInstance(self.game.clock, pygame.time.Clock)

    def test_menu_is_created_with_the_game_screen(self):
        self.assertIsInstance(self.menu, FakeMenu)
        self.assertIs(self.menu.screen, self.game.screen)

    def test_starts_on_the_main_menu(self):
        self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)


class TestHandleEventsQuitting(GameTestCase):
    """Closing the window or the menu's quit request stops the game."""

    def test_no_events_changes_nothing(self):
        self.feed()
        self.game.handle_events()
        self.assertTrue(self.game.running)
        self.assertEqual(self.menu.events, [])

    def test_window_close_stops_the_game(self):
        self.feed(quit_event())
        self.game.handle_events()
        self.assertFalse(self.game.running)

    def test_menu_quit_request_stops_the_game(self):
        self.menu.quit_requested = True
        self.feed(click())
        self.game.handle_events()
        self.assertFalse(self.game.running)

    def test_menu_not_requesting_quit_keeps_the_game_running(self):
        self.menu.quit_requested = False
        self.feed(click())
        self.game.handle_events()
        self.assertTrue(self.game.running)

    def test_game_stays_stopped_once_stopped(self):
        # A later harmless event must not undo the quit
        self.feed(quit_event(), click())
        self.game.handle_events()
        self.assertFalse(self.game.running)


class TestHandleEventsEscape(GameTestCase):
    """Escape goes back to the main menu, or quits from the main menu."""

    def test_escape_on_main_menu_quits(self):
        self.menu.current_state = Menu.MAIN_MENU
        self.feed(key_down(pygame.K_ESCAPE))
        self.game.handle_events()
        self.assertFalse(self.game.running)

    def test_escape_returns_to_main_menu_from_leaderboard_and_play(self):
        for state in (Menu.LEADERBOARD, Menu.PLAY_GAME):
            with self.subTest(state=state):
                self.game.running = True
                self.menu.current_state = state
                with patch(
                    "pygame.event.get",
                    return_value=[key_down(pygame.K_ESCAPE)],
                ):
                    self.game.handle_events()
                self.assertEqual(self.menu.current_state, Menu.MAIN_MENU)
                self.assertTrue(self.game.running)

    def test_other_keys_do_nothing(self):
        self.menu.current_state = Menu.LEADERBOARD
        self.feed(key_down(pygame.K_a), key_down(pygame.K_RETURN))
        self.game.handle_events()
        self.assertTrue(self.game.running)
        self.assertEqual(self.menu.current_state, Menu.LEADERBOARD)

    def test_releasing_escape_does_nothing(self):
        self.menu.current_state = Menu.MAIN_MENU
        self.feed(key_up(pygame.K_ESCAPE))
        self.game.handle_events()
        self.assertTrue(self.game.running)

    def test_escape_is_not_triggered_by_mouse_events(self):
        self.menu.current_state = Menu.PLAY_GAME
        self.feed(click())
        self.game.handle_events()
        self.assertEqual(self.menu.current_state, Menu.PLAY_GAME)


class TestHandleEventsForwarding(GameTestCase):
    """Every event is passed on to the menu."""

    def test_all_events_are_forwarded_in_order(self):
        events = [click((1, 1)), key_down(pygame.K_a), click((2, 2))]
        self.feed(*events)
        self.game.handle_events()
        self.assertEqual(self.menu.events, events)

    def test_escape_is_still_forwarded_after_going_back(self):
        esc = key_down(pygame.K_ESCAPE)
        self.menu.current_state = Menu.PLAY_GAME
        self.feed(esc)
        self.game.handle_events()
        self.assertEqual(self.menu.events, [esc])

    def test_quit_event_is_forwarded_too(self):
        event = quit_event()
        self.feed(event)
        self.game.handle_events()
        self.assertEqual(self.menu.events, [event])

    def test_events_after_a_quit_request_are_still_processed(self):
        self.menu.quit_requested = True
        events = [click((1, 1)), click((2, 2)), click((3, 3))]
        self.feed(*events)
        self.game.handle_events()
        self.assertEqual(self.menu.events, events)


class TestDraw(GameTestCase):
    """draw renders the menu, then flips the display."""

    def test_draws_the_menu_once(self):
        self.game.draw()
        self.assertEqual(self.menu.draw_count, 1)

    def test_flips_the_display_after_drawing_the_menu(self):
        with patch(
            "pygame.display.flip",
            side_effect=lambda: self.menu.calls.append("flip"),
        ) as flip:
            self.game.draw()
        flip.assert_called_once_with()
        self.assertEqual(self.menu.calls, ["menu.draw", "flip"])


class TestRun(GameTestCase):
    """run loops until running is False, then cleans up and exits."""

    def setUp(self):
        super().setUp()
        self.game.clock = MagicMock()  # no real 60 FPS waiting

    def run_game(self):
        """Run the game with pygame.quit mocked; returns (quit mock, exit)."""
        with patch("pygame.quit") as quit_mock:
            with self.assertRaises(SystemExit) as cm:
                self.game.run()
        return quit_mock, cm.exception

    def test_loops_until_running_becomes_false(self):
        calls = []

        def fake_handle_events():
            calls.append(1)
            if len(calls) == 3:
                self.game.running = False

        self.game.handle_events = fake_handle_events
        self.run_game()

        self.assertEqual(len(calls), 3)
        self.assertEqual(self.menu.draw_count, 3)
        self.assertEqual(self.game.clock.tick.call_count, 3)

    def test_frame_rate_is_capped_at_60(self):
        self.feed(quit_event())
        self.run_game()
        self.game.clock.tick.assert_called_once_with(60)

    def test_quits_pygame_and_exits_cleanly(self):
        self.feed(quit_event())
        quit_mock, exit_exc = self.run_game()
        quit_mock.assert_called_once_with()
        self.assertIsNone(exit_exc.code)

    def test_does_not_loop_when_already_stopped(self):
        self.game.running = False
        self.game.handle_events = MagicMock()
        quit_mock, _ = self.run_game()

        self.game.handle_events.assert_not_called()
        self.assertEqual(self.menu.draw_count, 0)
        quit_mock.assert_called_once_with()

    def test_window_close_ends_the_game_after_one_frame(self):
        self.feed(quit_event())
        self.run_game()
        self.assertEqual(self.menu.draw_count, 1)

    def test_menu_quit_request_ends_the_game(self):
        self.menu.quit_requested = True
        self.feed(click())
        self.run_game()
        self.assertFalse(self.game.running)
        self.assertEqual(self.menu.draw_count, 1)

    def test_escape_on_main_menu_ends_the_game(self):
        self.menu.current_state = Menu.MAIN_MENU
        self.feed(key_down(pygame.K_ESCAPE))
        self.run_game()
        self.assertFalse(self.game.running)

    def test_each_frame_handles_events_before_drawing(self):
        order = []
        frames = []

        def fake_handle_events():
            order.append("events")
            frames.append(1)
            if len(frames) == 2:
                self.game.running = False

        self.game.handle_events = fake_handle_events
        self.game.draw = lambda: order.append("draw")
        self.run_game()
        self.assertEqual(order, ["events", "draw", "events", "draw"])


if __name__ == "__main__":
    unittest.main()