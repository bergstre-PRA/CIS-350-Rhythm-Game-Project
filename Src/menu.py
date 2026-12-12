"""Main menu for the rhythm game."""
# pylint: disable=attribute-defined-outside-init
from __future__ import annotations
# pylint: disable=no-member
import datetime
import json
import math
import pygame

from button import Button
from charts import (
    CHARTS_DIR,
    clear_cached_chart,
    get_chart_data,
    get_chart_file,
)
from editor import Editor
from songs import Song


class Menu:
    """Contains the main menu, leaderboard, song selection, and play flow."""

    # Variables for menu states
    _MAIN_MENU = "main menu"
    _LEADERBOARD = "leaderboard"
    _SETTINGS = "settings"
    _SELECT_SONG = "select song"
    _PLAY_GAME = "play game"

    # Custom song variables
    _CUSTOM_SONG_EXT = ".json"

    # Leaderboard variables
    _LEADERBOARD_FILE = "Assets/leaderboard.json"
    _LEADERBOARD_SIZE = 10

    # Select tab
    _TAB_OFFICIAL = "official"
    _TAB_CUSTOM = "custom"
    _SONGS_PER_PAGE = 4

    _DIFFICULTIES = ["easy", "normal", "hard"]
    _DEFAULT_DIFFICULTY = "easy"

    def __init__(self, screen: pygame.Surface):
        """Initialize the menu with default settings and buttons."""
        self._current_state = self._MAIN_MENU

        self._white = (255, 255, 255)
        self._black = (0, 0, 0)
        self._gray = (200, 200, 200)
        self._dark_gray = (100, 100, 100)
        self._blue = (65, 105, 225)
        self._green = (46, 139, 87)
        self._red = (178, 34, 34)
        self._light_blue = (70, 130, 180)
        self._light_green = (60, 179, 113)
        self._light_red = (205, 92, 92)

        # Fonts
        self._font_title = pygame.font.Font(None, 64)
        self._font_button = pygame.font.Font(None, 36)
        self._font_panel_title = pygame.font.Font(None, 48)

        # Settings variables (changed from the song select panel)
        self._volume = 50
        self._offset = 0.0

        # Select Song variables
        self._song_list = [
            {"title": "Song One", "file": "SRGS1"},
            {"title": "Song Two", "file": "SRGS2"},
            {"title": "Song Three", "file": "SRGS3"},
            {"title": "Song Four", "file": "SRGS4"},
        ]
        self._custom_song_list: list[dict] = []
        self._song_tab = self._TAB_OFFICIAL
        self._song_page = 0
        self._visible_songs: list[dict] = []
        self._load_error: str = ""
        self._panel_song: dict | None = None
        self._list_x = 450
        self._song_rects: list[pygame.Rect] = []
        self._difficulty: str = self._DEFAULT_DIFFICULTY

        # Leaderboard variables
        self._leaderboard: dict[str, list[dict]] = {}
        self._lb_songs: list[dict] = list(self._song_list)
        self._lb_index = 0
        self._lb_difficulty: str = self._DEFAULT_DIFFICULTY
        self.__load_leaderboard()

        # Game variables
        self._screen = screen
        self._screen_width = screen.get_width()
        self._song: Song | None = None
        self._points: int = 0

        # Initialize buttons
        self.__init_buttons()

    @property
    def current_state(self):
        """Return the active menu state."""
        return self._current_state

    @current_state.setter
    def current_state(self, value):
        self._current_state = value

    def __init_buttons(self):
        """Create each menu button used by the game."""
        self._btn_play = Button(
            pygame.Rect(
                450,
                220,
                300,
                100
            ),
            "Play Game",
            self._green,
            self._light_green,
            self._font_button,
        )
        self._btn_leaderboard = Button(
            pygame.Rect(450, 340, 300, 100), "Leaderboard",
            self._blue, self._light_blue, self._font_button,
        )
        self._btn_quit = Button(
            pygame.Rect(450, 460, 300, 100), "Quit",
            self._red, self._light_red, self._font_button,
        )

        self._btn_back_leaderboard = Button(
            pygame.Rect(450, 700, 300, 100), "Back",
            self._dark_gray, self._gray, self._font_button,
        )

        self._btn_back_play = Button(
            pygame.Rect(450, 700, 300, 100), "Main Menu",
            self._dark_gray, self._gray, self._font_button,
        )

        # Leaderboard layout
        self.__layout_leaderboard()

        # Song select tabs
        self.__refresh_song_buttons()

    def handle_event(self, event):
        """Handles events based on the current state of the menu.

        Determines what to output based on current menu and event type

        Event = the event type to be handled
        """
        quit_requested = False

        if self._current_state == self._MAIN_MENU:
            if self._btn_play.is_clicked(event):
                self.__open_song_select()
            elif self._btn_leaderboard.is_clicked(event):
                self.__open_leaderboard()
            elif self._btn_quit.is_clicked(event):
                quit_requested = True

        elif self._current_state == self._LEADERBOARD:
            if self._btn_back_leaderboard.is_clicked(event):
                self._current_state = self._MAIN_MENU
            elif self._btn_lb_prev.is_clicked(event):
                self.__shift_lb_song(-1)
            elif self._btn_lb_next.is_clicked(event):
                self.__shift_lb_song(1)
            else:
                for name, button in self._btn_lb_difficulty.items():
                    if button.is_clicked(event):
                        self._lb_difficulty = name
                        break

        elif self._current_state == self._SELECT_SONG:
            if self._btn_back_select.is_clicked(event):
                self._current_state = self._MAIN_MENU
            elif (
                self.__editor_allowed()
                and self._btn_editor.is_clicked(event)
            ):
                self.__open_editor(self._panel_song)
            elif (
                self._panel_song is not None
                and self._btn_panel_play.is_clicked(event)
            ):
                self.__start_song(self._panel_song)
            elif (
                self._panel_song is not None
                and self._btn_panel_close.is_clicked(event)
            ):
                self.__set_panel_song(None)
            elif (
                self._panel_song is not None
                and self.__handle_difficulty_click(event)
            ):
                pass
            elif (
                self._panel_song is not None
                and self.__handle_panel_settings_click(event)
            ):
                pass
            elif self._btn_tab_official.is_clicked(event):
                self.__set_song_tab(self._TAB_OFFICIAL)
            elif self._btn_tab_custom.is_clicked(event):
                self.__set_song_tab(self._TAB_CUSTOM)
            elif self._song_page > 0 and self._btn_page_prev.is_clicked(event):
                self._song_page -= 1
                self.__refresh_song_buttons()
            elif (
                self._song_page < self.__page_count() - 1
                and self._btn_page_next.is_clicked(event)
            ):
                self._song_page += 1
                self.__refresh_song_buttons()
            else:
                for info, button in zip(self._visible_songs, self._btn_songs):
                    if button.is_clicked(event):
                        self.__set_panel_song(info)
                        break

        elif self._current_state == self._PLAY_GAME:
            if self._btn_back_play.is_clicked(event):
                self._current_state = self._MAIN_MENU

        return quit_requested

    def draw(self):
        """Draw the current menu screen."""
        self._screen.fill(self._black)

        if self._current_state == self._MAIN_MENU:
            title_surface = self._font_title.render(
                "MAIN MENU", True, self._white
                )
            self._screen.blit(
                title_surface,
                title_surface.get_rect(center=(self._screen_width // 2, 120)),
            )

            self._btn_play.draw(self._screen)
            self._btn_leaderboard.draw(self._screen)
            self._btn_quit.draw(self._screen)

        elif self._current_state == self._LEADERBOARD:
            self.__draw_leaderboard()

        elif self._current_state == self._PLAY_GAME:
            title_surface = self._font_title.render(
                f"Score: {self._points}", True, self._white
            )
            self._screen.blit(
                title_surface,
                title_surface.get_rect(center=(self._screen_width // 2, 100)),
            )
            self._btn_back_play.draw(self._screen)

        elif self._current_state == self._SELECT_SONG:
            title_surface = self._font_title.render(
                "SELECT SONG", True, self._white
            )
            self._screen.blit(
                title_surface,
                title_surface.get_rect(center=(self._screen_width // 2, 100)),
            )

            self._btn_tab_official.draw(self._screen)
            self._btn_tab_custom.draw(self._screen)
            active_rect = (
                self._rect_tab_custom
                if self._song_tab == self._TAB_CUSTOM
                else self._rect_tab_official
            )
            pygame.draw.rect(self._screen, self._white, active_rect, 3)

            list_center = self._list_x + 150
            if self._visible_songs:
                for button in self._btn_songs:
                    button.draw(self._screen)
                # Outline the song whose info is open
                if self._panel_song is not None:
                    song_pairs = zip(
                        self._song_rects,
                        self._visible_songs,
                    )
                    for rect, info in song_pairs:
                        if info == self._panel_song:
                            pygame.draw.rect(
                                self._screen,
                                self._white,
                                rect,
                                3,
                            )
            else:
                msg = self._font_button.render(
                    "No custom songs found yet.", True, self._gray
                )
                self._screen.blit(msg, msg.get_rect(center=(list_center, 400)))

            pages = self.__page_count()
            if pages > 1:
                page_text = self._font_button.render(
                    f"{self._song_page + 1}/{pages}", True, self._white
                )
                self._screen.blit(
                    page_text, page_text.get_rect(center=(list_center, 667))
                )
                if self._song_page > 0:
                    self._btn_page_prev.draw(self._screen)
                if self._song_page < pages - 1:
                    self._btn_page_next.draw(self._screen)

            self._btn_back_select.draw(self._screen)
            if self.__editor_allowed():
                self._btn_editor.draw(self._screen)
            self.__draw_song_panel()

# Settings (volume / offset)

    def _change_volume(self, delta: int):
        """Adjust volume in steps of 10, clamped to 0-100."""
        self._volume = max(0, min(100, self._volume + delta))

    def _change_offset(self, delta: float):
        """Adjust offset in steps of 0.1, clamped to -1.0 to 1.0."""
        self._offset = round(max(-1.0, min(1.0, self._offset + delta)), 1)

    def __handle_panel_settings_click(self, event) -> bool:
        """Change panel volume or offset when a +/- button is clicked."""
        actions = (
            (self._btn_panel_vol_down, self._change_volume, -10),
            (self._btn_panel_vol_up, self._change_volume, 10),
            (self._btn_panel_offset_down, self._change_offset, -0.1),
            (self._btn_panel_offset_up, self._change_offset, 0.1),
        )
        for button, action, delta in actions:
            if button.is_clicked(event):
                action(delta)  # type: ignore
                return True
        return False

# Leaderboard

    def __difficulty_colors(self) -> dict:
        """Button colors for each difficulty."""
        return {
            "easy": (self._green, self._light_green),
            "normal": (self._blue, self._light_blue),
            "hard": (self._red, self._light_red),
        }

    def __score_key(self, file: str, difficulty: str) -> str:
        """Key used to store scores for a song and difficulty."""
        return f"{file}|{difficulty}"

    def __load_leaderboard(self):
        """Read saved scores from disk (ignores a missing or broken file)."""
        self._leaderboard = {}
        try:
            with open(self._LEADERBOARD_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return

        if not isinstance(data, dict):
            return
        for key, entries in data.items():
            if not isinstance(entries, list):
                continue
            self._leaderboard[key] = [
                e for e in entries
                if isinstance(e, dict) and isinstance(e.get("score"), int)
            ]

    def __save_leaderboard(self):
        """Write scores to disk."""
        try:
            with open(self._LEADERBOARD_FILE, "w", encoding="utf-8") as f:
                json.dump(self._leaderboard, f, indent=2)
        except OSError:
            pass

    def __record_score(self, file: str, difficulty: str, points: int):
        """Add a finished run to the leaderboard and keep the top scores."""
        if points <= 0:
            return
        key = self.__score_key(file, difficulty)
        entries = self._leaderboard.setdefault(key, [])
        entries.append(
            {"score": int(points), "date": datetime.date.today().isoformat()}
        )
        entries.sort(key=lambda e: e["score"], reverse=True)
        del entries[self._LEADERBOARD_SIZE:]
        self.__save_leaderboard()

    def __open_leaderboard(self):
        """Enter the leaderboard and refresh the song list."""
        current = (
            self._lb_songs[self._lb_index]["file"] if self._lb_songs else None
        )
        self.__load_custom_songs()
        self._lb_songs = self._song_list + self._custom_song_list
        self._lb_index = next(
            (i for i, s in enumerate(self._lb_songs) if s["file"] == current),
            0,
        )
        self._current_state = self._LEADERBOARD

    def __shift_lb_song(self, delta: int):
        """Move to the next or previous song on the leaderboard."""
        if self._lb_songs:
            self._lb_index = (self._lb_index + delta) % len(self._lb_songs)

    def __layout_leaderboard(self):
        """Position the leaderboard UI."""
        cx = self._screen_width // 2

        self._btn_lb_prev = Button(
            pygame.Rect(cx - 270, 160, 60, 50), "<",
            self._dark_gray, self._gray, self._font_button,
        )
        self._btn_lb_next = Button(
            pygame.Rect(cx + 210, 160, 60, 50), ">",
            self._dark_gray, self._gray, self._font_button,
        )

        diff_colors = self.__difficulty_colors()
        diff_w, diff_h, diff_gap = 120, 45, 10
        total_w = (
            len(self._DIFFICULTIES) * diff_w
            + (len(self._DIFFICULTIES) - 1) * diff_gap
        )
        start_x = cx - total_w // 2

        self._rect_lb_difficulty: dict[str, pygame.Rect] = {}
        self._btn_lb_difficulty: dict[str, Button] = {}
        for i, name in enumerate(self._DIFFICULTIES):
            rect = pygame.Rect(
                start_x + i * (diff_w + diff_gap),
                225,
                diff_w,
                diff_h,
            )
            color, hover = diff_colors[name]
            self._rect_lb_difficulty[name] = rect
            self._btn_lb_difficulty[name] = Button(
                rect,
                name.title(),
                color,
                hover,
                self._font_button,  # type: ignore
            )

        self._rect_lb_panel = pygame.Rect(cx - 300, 290, 600, 395)

    def __draw_leaderboard(self):
        """Draw the leaderboard screen."""
        cx = self._screen_width // 2

        title_surface = self._font_title.render(
            "LEADERBOARD",
            True,
            self._white,
        )
        self._screen.blit(
            title_surface,
            title_surface.get_rect(center=(cx, 100)),
        )

        # Song selector
        self._btn_lb_prev.draw(self._screen)
        self._btn_lb_next.draw(self._screen)
        song = self._lb_songs[self._lb_index]
        name = self.__fit_text(song["title"], 400, self._font_panel_title)
        name_surface = self._font_panel_title.render(name, True, self._white)
        self._screen.blit(
            name_surface,
            name_surface.get_rect(center=(cx, 185)),
        )

        # Difficulty selector
        for button in self._btn_lb_difficulty.values():
            button.draw(self._screen)
        pygame.draw.rect(
            self._screen,
            self._white,
            self._rect_lb_difficulty[self._lb_difficulty],
            3,
        )

        # Score table
        panel = self._rect_lb_panel
        pygame.draw.rect(self._screen, (30, 30, 30), panel, border_radius=12)
        pygame.draw.rect(self._screen, self._gray, panel, 3, border_radius=12)

        rank_x = panel.x + 30
        score_x = panel.x + 130
        date_x = panel.x + 400

        score_labels = (
            ("Rank", rank_x),
            ("Score", score_x),
            ("Date", date_x),
        )
        for label, col_x in score_labels:
            self._screen.blit(
                self._font_button.render(label, True, self._light_blue),
                (col_x, panel.y + 15),
            )
        pygame.draw.line(
            self._screen, self._dark_gray,
            (panel.x + 30, panel.y + 50), (panel.right - 30, panel.y + 50), 2,
        )

        entries = self._leaderboard.get(
            self.__score_key(song["file"], self._lb_difficulty), []
        )
        if not entries:
            msg = self._font_button.render("No scores yet.", True, self._gray)
            self._screen.blit(msg, msg.get_rect(center=panel.center))
        else:
            for i, entry in enumerate(entries[:self._LEADERBOARD_SIZE]):
                y = panel.y + 60 + i * 32
                self._screen.blit(
                    self._font_button.render(f"{i + 1}.", True, self._gray),
                    (rank_x, y),
                )
                self._screen.blit(
                    self._font_button.render(
                        f"{entry['score']:,}",
                        True,
                        self._white,
                    ),
                    (score_x, y),
                )
                self._screen.blit(
                    self._font_button.render(
                        str(entry.get("date", "")), True, self._gray
                    ),
                    (date_x, y),
                )

        self._btn_back_leaderboard.draw(self._screen)

# song select

    def __open_song_select(self):
        """Enter song select and scan for custom songs."""
        self._load_error = ""
        self._panel_song = None
        self.__load_custom_songs()
        self._song_page = 0
        self.__refresh_song_buttons()
        self._current_state = self._SELECT_SONG

    def __load_custom_songs(self):
        """Find charts that are not in the official song list."""
        self._custom_song_list = []
        if not CHARTS_DIR.is_dir():
            return

        official = {s["file"] for s in self._song_list}
        for path in sorted(CHARTS_DIR.glob(f"*{self._CUSTOM_SONG_EXT}")):
            base = path.stem
            if base in official:
                continue
            title = base.replace("_", " ")
            try:
                data = get_chart_data(base)
                if data and data.get("display_name"):
                    title = data["display_name"]
            except (OSError, ValueError):
                pass
            self._custom_song_list.append({"title": title, "file": base})

    def __current_songs(self) -> list[dict]:
        """Return the songs for the active tab."""
        if self._song_tab == self._TAB_CUSTOM:
            return self._custom_song_list
        return self._song_list

    def __page_count(self) -> int:
        """Number of pages"""
        visible_count = len(self.__current_songs())
        return max(1, math.ceil(visible_count / self._SONGS_PER_PAGE))

    def __fit_text(self, text: str, max_width: int = 270, font=None) -> str:
        """Shorten text with ..."""
        font = font or self._font_button
        if font.size(text)[0] <= max_width:
            return text
        while len(text) > 1 and font.size(text + "...")[0] > max_width:
            text = text[:-1]
        return text + "..."

    def __refresh_song_buttons(self):
        """Rebuild the layout and song buttons for the current tab and page."""
        self.__layout_song_select()

        self._song_page = max(0, min(self._song_page, self.__page_count() - 1))
        start = self._song_page * self._SONGS_PER_PAGE
        self._visible_songs = self.__current_songs()[
            start:start + self._SONGS_PER_PAGE
        ]

        self._btn_songs = []
        self._song_rects = []
        for i, info in enumerate(self._visible_songs):
            rect = pygame.Rect(self._list_x, 250 + i * 100, 300, 80)
            self._song_rects.append(rect)
            self._btn_songs.append(
                Button(
                    rect,
                    self.__fit_text(info["title"]),  # type: ignore
                    self._blue,
                    self._light_blue,
                    self._font_button,  # type: ignore
                )
            )

    def __layout_song_select(self):
        """Position the song select UI."""
        if self._panel_song is not None:
            self._list_x = 100
        else:
            self._list_x = (self._screen_width - 300) // 2
        x = self._list_x

        # Tabs
        self._rect_tab_official = pygame.Rect(x, 170, 150, 50)
        self._rect_tab_custom = pygame.Rect(x + 150, 170, 150, 50)
        self._btn_tab_official = Button(
            self._rect_tab_official,
            "Official",  # type: ignore
            self._dark_gray,
            self._gray,
            self._font_button,  # type: ignore
        )
        self._btn_tab_custom = Button(
            self._rect_tab_custom,
            "Custom",  # type: ignore
            self._dark_gray,
            self._gray,
            self._font_button,  # type: ignore
        )

        # Paging and back
        self._btn_page_prev = Button(
            pygame.Rect(x, 645, 90, 45),
            "<",
            self._dark_gray,
            self._gray,
            self._font_button,
        )
        self._btn_page_next = Button(
            pygame.Rect(x + 210, 645, 90, 45), ">",
            self._dark_gray, self._gray, self._font_button,
        )
        self._btn_back_select = Button(
            pygame.Rect(x, 700, 300, 100), "Back",
            self._dark_gray, self._gray, self._font_button,
        )

        # Info panel on the right
        panel_x = 470
        self._rect_panel = pygame.Rect(
            panel_x, 170, self._screen_width - panel_x - 70, 620
        )
        btn_w, btn_h = 260, 80
        btn_y = self._rect_panel.bottom - 30 - btn_h
        self._btn_panel_play = Button(
            pygame.Rect(self._rect_panel.x + 30, btn_y, btn_w, btn_h), "Play",
            self._green, self._light_green, self._font_button,
        )
        self._btn_panel_close = Button(
            pygame.Rect(
                self._rect_panel.right - 30 - btn_w,
                btn_y,
                btn_w,
                btn_h,
            ),
            "Close",
            self._dark_gray, self._gray, self._font_button,
        )

        # Difficulty selector (inside the info panel)
        diff_colors = self.__difficulty_colors()
        diff_w, diff_h, diff_gap = 100, 40, 10
        diff_x = self._rect_panel.x + 30 + 180
        diff_y = self._rect_panel.y + 185

        self._rect_difficulty: dict[str, pygame.Rect] = {}
        self._btn_difficulty: dict[str, Button] = {}
        for i, name in enumerate(self._DIFFICULTIES):
            rect = pygame.Rect(
                diff_x + i * (diff_w + diff_gap), diff_y, diff_w, diff_h
            )
            color, hover = diff_colors[name]
            self._rect_difficulty[name] = rect
            self._btn_difficulty[name] = Button(
                rect,
                name.title(),
                color,
                hover,
                self._font_button,  # type: ignore
            )

        # Volume / offset controls (inside the info panel)
        ctrl_x = self._rect_panel.x + 30 + 180
        ctrl_w, ctrl_h = 50, 40
        vol_y = self._rect_panel.y + 312
        offset_y = self._rect_panel.y + 364

        self._btn_panel_vol_down = Button(
            pygame.Rect(ctrl_x, vol_y, ctrl_w, ctrl_h), "-",
            self._dark_gray, self._gray, self._font_button,
        )
        self._btn_panel_vol_up = Button(
            pygame.Rect(ctrl_x + 170, vol_y, ctrl_w, ctrl_h), "+",
            self._dark_gray, self._gray, self._font_button,
        )
        self._btn_panel_offset_down = Button(
            pygame.Rect(ctrl_x, offset_y, ctrl_w, ctrl_h), "-",
            self._dark_gray, self._gray, self._font_button,
        )
        self._btn_panel_offset_up = Button(
            pygame.Rect(ctrl_x + 170, offset_y, ctrl_w, ctrl_h), "+",
            self._dark_gray, self._gray, self._font_button,
        )
        # Editor button (top right)
        editor_label = (
            "Edit Chart" if self._panel_song is not None else "New Chart"
        )
        self._btn_editor = Button(
            pygame.Rect(self._screen_width - 270, 75, 200, 50),
            editor_label,
            self._blue, self._light_blue, self._font_button,
        )

    def __set_panel_song(self, info: dict | None):
        """Open the info panel for a song"""
        self._panel_song = info
        self._load_error = ""
        self.__refresh_song_buttons()

    def __draw_song_panel(self):
        """Draw the song and settings info box on the right side."""
        info = self._panel_song
        if info is None:
            return

        panel = self._rect_panel
        pygame.draw.rect(self._screen, (30, 30, 30), panel, border_radius=12)
        pygame.draw.rect(self._screen, self._gray, panel, 3, border_radius=12)

        x = panel.x + 30
        inner = panel.width - 60
        value_x = x + 180

        def row(label: str, value: str, y: int):
            label_surf = self._font_button.render(label, True, self._gray)
            self._screen.blit(label_surf, (x, y))
            value = self.__fit_text(value, inner - 180)
            value_surf = self._font_button.render(value, True, self._white)
            self._screen.blit(value_surf, (value_x, y))

        def stepper(label: str, value: str, y: int, btn_down, btn_up):
            label_surf = self._font_button.render(label, True, self._gray)
            self._screen.blit(label_surf, (x, y))
            value_surf = self._font_button.render(value, True, self._white)
            self._screen.blit(
                value_surf,
                value_surf.get_rect(center=(value_x + 110, y + 12)),
            )
            btn_down.draw(self._screen)
            btn_up.draw(self._screen)

        # Title
        title = self.__fit_text(info["title"], inner, self._font_panel_title)
        self._screen.blit(
            self._font_panel_title.render(title, True, self._white),
            (x, panel.y + 30),
        )

        # Song info
        is_custom = info in self._custom_song_list
        row(
            "Type",
            "Custom song" if is_custom else "Official song",
            panel.y + 100,
        )
        row("File", info["file"], panel.y + 145)

        # Difficulty selector
        self._screen.blit(
            self._font_button.render("Difficulty", True, self._gray),
            (x, panel.y + 193),
        )
        for button in self._btn_difficulty.values():
            button.draw(self._screen)
        pygame.draw.rect(
            self._screen,
            self._white,
            self._rect_difficulty[self._difficulty],
            3,
        )

        pygame.draw.line(
            self._screen, self._dark_gray,
            (x, panel.y + 250), (panel.right - 30, panel.y + 250), 2,
        )

        # Settings
        self._screen.blit(
            self._font_button.render("Settings", True, self._light_blue),
            (x, panel.y + 270),
        )
        stepper(
            "Volume", f"{self._volume}%", panel.y + 320,
            self._btn_panel_vol_down, self._btn_panel_vol_up,
        )
        stepper(
            "Offset", f"{self._offset:.1f}", panel.y + 372,
            self._btn_panel_offset_down, self._btn_panel_offset_up,
        )
        hint = self.__fit_text("These apply to every song.", inner)
        self._screen.blit(
            self._font_button.render(hint, True, self._gray),
            (x, panel.y + 430),
        )

        # Load error (shown here instead of under the list)
        if self._load_error:
            err = self.__fit_text(self._load_error, inner)
            self._screen.blit(
                self._font_button.render(err, True, self._light_red),
                (x, self._btn_panel_play.rect.y - 45),
            )

        self._btn_panel_play.draw(self._screen)
        self._btn_panel_close.draw(self._screen)

    def __set_song_tab(self, tab: str):
        """Switch between the official and custom song lists."""
        self._load_error = ""

        if tab != self._song_tab:
            self._song_tab = tab
            self._song_page = 0
            self.__refresh_song_buttons()

    def __start_song(self, info: dict):
        """Launch the chosen song and show the score afterwards."""
        self._load_error = ""
        song = Song(
            self._screen, info["file"], self._difficulty,
            volume=self._volume / 100, offset=self._offset
        )
        if song.song is None or song.chart_notes is None:
            self._load_error = (
                f'Could not load "{info["title"]}" ({self._difficulty}).'
            )
            return

        self._song = song
        self._song.play()
        if self._song.stopped:
            self._current_state = self._MAIN_MENU
        else:
            self._points = self._song.score.points
            self.__record_score(info["file"], self._difficulty, self._points)
            self._current_state = self._PLAY_GAME
        self._song = None

    def __handle_difficulty_click(self, event) -> bool:
        """Select a difficulty if one of its buttons was clicked."""
        for name, button in self._btn_difficulty.items():
            if button.is_clicked(event):
                self._difficulty = name
                self._load_error = ""
                return True
        return False

    def __open_editor(self, info: dict | None):
        """Open the chart editor for a custom or new chart."""
        if info is not None and info not in self._custom_song_list:
            return

        is_new = info is None
        if info is None:
            n = 0
            while True:
                base = "Custom" if n == 0 else f"Custom_{n}"
                if get_chart_file(base) is None:
                    break
                n += 1
            name, filename = base.replace("_", " "), base
        else:
            name, filename = info["title"], info["file"]

        Editor(self._screen, name, filename)

        # Drop the cached copy so unsaved edits are discarded
        # and saved ones are re-read from disk
        clear_cached_chart(filename)

        self._load_error = ""
        self._panel_song = None
        self.__load_custom_songs()
        if is_new:
            self._song_tab = self._TAB_CUSTOM
        self._song_page = 0
        self.__refresh_song_buttons()

    def __editor_allowed(self) -> bool:
        """The editor is only available for new charts and custom songs."""
        return (
            self._panel_song is None
            or self._panel_song in self._custom_song_list
        )
