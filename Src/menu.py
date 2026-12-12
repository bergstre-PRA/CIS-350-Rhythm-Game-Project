"""Main menu for the rhythm game."""

from __future__ import annotations

import datetime
import json
import math
import pygame

from button import Button
from charts import CHARTS_DIR, clear_cached_chart, get_chart_data, get_chart_file
from editor import Editor
from songs import Song


class Menu:
    """Contains the main menu, leaderboard, song selection, and play flow."""

    # Variables for menu states
    MAIN_MENU = "main menu"
    LEADERBOARD = "leaderboard"
    SETTINGS = "settings"
    SELECT_SONG = "select song"
    PLAY_GAME = "play game"

    # Custom song variables
    CUSTOM_SONG_EXT = ".json"

    # Leaderboard variables
    LEADERBOARD_FILE = "Assets/leaderboard.json"
    LEADERBOARD_SIZE = 10

    # Select tab
    TAB_OFFICIAL = "official"
    TAB_CUSTOM = "custom"
    SONGS_PER_PAGE = 4

    DIFFICULTIES = ["easy", "normal", "hard"]
    DEFAULT_DIFFICULTY = "easy"

    def __init__(self, screen: pygame.Surface):
        """Initialize the menu with default settings and buttons."""
        self.current_state = self.MAIN_MENU

        self.white = (255, 255, 255)
        self.black = (0, 0, 0)
        self.gray = (200, 200, 200)
        self.dark_gray = (100, 100, 100)
        self.blue = (65, 105, 225)
        self.green = (46, 139, 87)
        self.red = (178, 34, 34)
        self.light_blue = (70, 130, 180)
        self.light_green = (60, 179, 113)
        self.light_red = (205, 92, 92)

        # Fonts
        self.font_title = pygame.font.Font(None, 64)
        self.font_button = pygame.font.Font(None, 36)
        self.font_panel_title = pygame.font.Font(None, 48)

        # Settings variables (changed from the song select panel)
        self.volume = 50
        self.offset = 0.0

        # Select Song variables
        self.song_list = [
            {"title": "Song One", "file": "SRGS1"},
            {"title": "Song Two", "file": "SRGS2"},
            {"title": "Song Three", "file": "SRGS3"},
            {"title": "Song Four", "file": "SRGS4"},
        ]
        self.selected_song: dict | None = None
        self.custom_song_list: list[dict] = []
        self.song_tab = self.TAB_OFFICIAL
        self.song_page = 0
        self.visible_songs: list[dict] = []
        self.load_error: str = ""
        self.panel_song: dict | None = None
        self.list_x = 450
        self.song_rects: list[pygame.Rect] = []
        self.difficulty: str = self.DEFAULT_DIFFICULTY

        # Leaderboard variables
        self.leaderboard: dict[str, list[dict]] = {}
        self.lb_songs: list[dict] = list(self.song_list)
        self.lb_index = 0
        self.lb_difficulty: str = self.DEFAULT_DIFFICULTY
        self._load_leaderboard()

        # Game variables
        self.screen = screen
        self.screen_width = screen.get_width()
        self.song: Song | None = None
        self.points: int = 0

        # Initialize buttons
        self._init_buttons()

    def _init_buttons(self):
        """Create each menu button used by the game."""
        self.btn_play = Button(
            450,
            220,
            300,
            100,
            "Play Game",
            self.green,
            self.light_green,
            self.font_button,
        )
        self.btn_leaderboard = Button(
            450, 340, 300, 100, "Leaderboard",
            self.blue, self.light_blue, self.font_button,
        )
        self.btn_quit = Button(
            450, 460, 300, 100, "Quit",
            self.red, self.light_red, self.font_button,
        )

        self.btn_back_leaderboard = Button(
            450, 700, 300, 100, "Back",
            self.dark_gray, self.gray, self.font_button,
        )

        self.btn_back_play = Button(
            450, 700, 300, 100, "Main Menu",
            self.dark_gray, self.gray, self.font_button,
        )

        # Leaderboard layout
        self._layout_leaderboard()

        # Song select tabs
        self._refresh_song_buttons()

    def handle_event(self, event):
        """Handles events based on the current state of the menu.

        Determines what to output based on current menu and event type

        Event = the event type to be handled
        """
        quit_requested = False

        if self.current_state == self.MAIN_MENU:
            if self.btn_play.is_clicked(event):
                self._open_song_select()
            elif self.btn_leaderboard.is_clicked(event):
                self._open_leaderboard()
            elif self.btn_quit.is_clicked(event):
                quit_requested = True

        elif self.current_state == self.LEADERBOARD:
            if self.btn_back_leaderboard.is_clicked(event):
                self.current_state = self.MAIN_MENU
            elif self.btn_lb_prev.is_clicked(event):
                self._shift_lb_song(-1)
            elif self.btn_lb_next.is_clicked(event):
                self._shift_lb_song(1)
            else:
                for name, button in self.btn_lb_difficulty.items():
                    if button.is_clicked(event):
                        self.lb_difficulty = name
                        break

        elif self.current_state == self.SELECT_SONG:
            if self.btn_back_select.is_clicked(event):
                self.current_state = self.MAIN_MENU
            elif self._editor_allowed() and self.btn_editor.is_clicked(event):
                self._open_editor(self.panel_song)
            elif self.panel_song is not None and self.btn_panel_play.is_clicked(event):
                self._start_song(self.panel_song)
            elif self.panel_song is not None and self.btn_panel_close.is_clicked(event):
                self._set_panel_song(None)
            elif self.panel_song is not None and self._handle_difficulty_click(event):
                pass
            elif (
                self.panel_song is not None
                and self._handle_panel_settings_click(event)
            ):
                pass
            elif self.btn_tab_official.is_clicked(event):
                self._set_song_tab(self.TAB_OFFICIAL)
            elif self.btn_tab_custom.is_clicked(event):
                self._set_song_tab(self.TAB_CUSTOM)
            elif self.song_page > 0 and self.btn_page_prev.is_clicked(event):
                self.song_page -= 1
                self._refresh_song_buttons()
            elif (
                self.song_page < self._page_count() - 1
                and self.btn_page_next.is_clicked(event)
            ):
                self.song_page += 1
                self._refresh_song_buttons()
            else:
                for info, button in zip(self.visible_songs, self.btn_songs):
                    if button.is_clicked(event):
                        self._set_panel_song(info)
                        break

        elif self.current_state == self.PLAY_GAME:
            if self.btn_back_play.is_clicked(event):
                self.current_state = self.MAIN_MENU

        return quit_requested

    def draw(self):
        """Draw the current menu screen."""
        self.screen.fill(self.black)

        if self.current_state == self.MAIN_MENU:
            title_surface = self.font_title.render(
                "MAIN MENU", True, self.white
                )
            self.screen.blit(
                title_surface,
                title_surface.get_rect(center=(self.screen_width // 2, 120)),
            )

            self.btn_play.draw(self.screen)
            self.btn_leaderboard.draw(self.screen)
            self.btn_quit.draw(self.screen)

        elif self.current_state == self.LEADERBOARD:
            self._draw_leaderboard()

        elif self.current_state == self.PLAY_GAME:
            title_surface = self.font_title.render(
                f"Score: {self.points}", True, self.white
            )
            self.screen.blit(
                title_surface,
                title_surface.get_rect(center=(self.screen_width // 2, 100)),
            )
            self.btn_back_play.draw(self.screen)

        elif self.current_state == self.SELECT_SONG:
            title_surface = self.font_title.render(
                "SELECT SONG", True, self.white
            )
            self.screen.blit(
                title_surface,
                title_surface.get_rect(center=(self.screen_width // 2, 100)),
            )

            self.btn_tab_official.draw(self.screen)
            self.btn_tab_custom.draw(self.screen)
            active_rect = (
                self.rect_tab_custom
                if self.song_tab == self.TAB_CUSTOM
                else self.rect_tab_official
            )
            pygame.draw.rect(self.screen, self.white, active_rect, 3)

            list_center = self.list_x + 150
            if self.visible_songs:
                for button in self.btn_songs:
                    button.draw(self.screen)
                # Outline the song whose info is open
                if self.panel_song is not None:
                    for rect, info in zip(self.song_rects, self.visible_songs):
                        if info == self.panel_song:
                            pygame.draw.rect(self.screen, self.white, rect, 3)
            else:
                msg = self.font_button.render(
                    "No custom songs found yet.", True, self.gray
                )
                self.screen.blit(msg, msg.get_rect(center=(list_center, 400)))

            pages = self._page_count()
            if pages > 1:
                page_text = self.font_button.render(
                    f"{self.song_page + 1}/{pages}", True, self.white
                )
                self.screen.blit(
                    page_text, page_text.get_rect(center=(list_center, 667))
                )
                if self.song_page > 0:
                    self.btn_page_prev.draw(self.screen)
                if self.song_page < pages - 1:
                    self.btn_page_next.draw(self.screen)

            self.btn_back_select.draw(self.screen)
            if self._editor_allowed():
                self.btn_editor.draw(self.screen)
            self._draw_song_panel()

# Settings (volume / offset)

    def _change_volume(self, delta: int):
        """Adjust volume in steps of 10, clamped to 0-100."""
        self.volume = max(0, min(100, self.volume + delta))

    def _change_offset(self, delta: float):
        """Adjust offset in steps of 0.1, clamped to -1.0 to 1.0."""
        self.offset = round(max(-1.0, min(1.0, self.offset + delta)), 1)

    def _handle_panel_settings_click(self, event) -> bool:
        """Change volume/offset if one of the panel's +/- buttons was clicked."""
        actions = (
            (self.btn_panel_vol_down, self._change_volume, -10),
            (self.btn_panel_vol_up, self._change_volume, 10),
            (self.btn_panel_offset_down, self._change_offset, -0.1),
            (self.btn_panel_offset_up, self._change_offset, 0.1),
        )
        for button, action, delta in actions:
            if button.is_clicked(event):
                action(delta) # type: ignore
                return True
        return False

# Leaderboard

    def _difficulty_colors(self) -> dict:
        """Button colors for each difficulty."""
        return {
            "easy": (self.green, self.light_green),
            "normal": (self.blue, self.light_blue),
            "hard": (self.red, self.light_red),
        }

    def _score_key(self, file: str, difficulty: str) -> str:
        """Key used to store scores for a song and difficulty."""
        return f"{file}|{difficulty}"

    def _load_leaderboard(self):
        """Read saved scores from disk (ignores a missing or broken file)."""
        self.leaderboard = {}
        try:
            with open(self.LEADERBOARD_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return

        if not isinstance(data, dict):
            return
        for key, entries in data.items():
            if not isinstance(entries, list):
                continue
            self.leaderboard[key] = [
                e for e in entries
                if isinstance(e, dict) and isinstance(e.get("score"), int)
            ]

    def _save_leaderboard(self):
        """Write scores to disk."""
        try:
            with open(self.LEADERBOARD_FILE, "w", encoding="utf-8") as f:
                json.dump(self.leaderboard, f, indent=2)
        except OSError:
            pass

    def _record_score(self, file: str, difficulty: str, points: int):
        """Add a finished run to the leaderboard and keep the top scores."""
        if points <= 0:
            return
        key = self._score_key(file, difficulty)
        entries = self.leaderboard.setdefault(key, [])
        entries.append(
            {"score": int(points), "date": datetime.date.today().isoformat()}
        )
        entries.sort(key=lambda e: e["score"], reverse=True)
        del entries[self.LEADERBOARD_SIZE:]
        self._save_leaderboard()

    def _open_leaderboard(self):
        """Enter the leaderboard and refresh the song list."""
        current = (
            self.lb_songs[self.lb_index]["file"] if self.lb_songs else None
        )
        self._load_custom_songs()
        self.lb_songs = self.song_list + self.custom_song_list
        self.lb_index = next(
            (i for i, s in enumerate(self.lb_songs) if s["file"] == current),
            0,
        )
        self.current_state = self.LEADERBOARD

    def _shift_lb_song(self, delta: int):
        """Move to the next or previous song on the leaderboard."""
        if self.lb_songs:
            self.lb_index = (self.lb_index + delta) % len(self.lb_songs)

    def _layout_leaderboard(self):
        """Position the leaderboard UI."""
        cx = self.screen_width // 2

        self.btn_lb_prev = Button(
            cx - 270, 160, 60, 50, "<",
            self.dark_gray, self.gray, self.font_button,
        )
        self.btn_lb_next = Button(
            cx + 210, 160, 60, 50, ">",
            self.dark_gray, self.gray, self.font_button,
        )

        diff_colors = self._difficulty_colors()
        diff_w, diff_h, diff_gap = 120, 45, 10
        total_w = len(self.DIFFICULTIES) * diff_w + (len(self.DIFFICULTIES) - 1) * diff_gap
        start_x = cx - total_w // 2

        self.rect_lb_difficulty: dict[str, pygame.Rect] = {}
        self.btn_lb_difficulty: dict[str, Button] = {}
        for i, name in enumerate(self.DIFFICULTIES):
            rect = pygame.Rect(start_x + i * (diff_w + diff_gap), 225, diff_w, diff_h)
            color, hover = diff_colors[name]
            self.rect_lb_difficulty[name] = rect
            self.btn_lb_difficulty[name] = Button(
                *rect, name.title(), color, hover, self.font_button, # type: ignore
            )

        self.rect_lb_panel = pygame.Rect(cx - 300, 290, 600, 395)

    def _draw_leaderboard(self):
        """Draw the leaderboard screen."""
        cx = self.screen_width // 2

        title_surface = self.font_title.render("LEADERBOARD", True, self.white)
        self.screen.blit(title_surface, title_surface.get_rect(center=(cx, 100)))

        # Song selector
        self.btn_lb_prev.draw(self.screen)
        self.btn_lb_next.draw(self.screen)
        song = self.lb_songs[self.lb_index]
        name = self._fit_text(song["title"], 400, self.font_panel_title)
        name_surface = self.font_panel_title.render(name, True, self.white)
        self.screen.blit(name_surface, name_surface.get_rect(center=(cx, 185)))

        # Difficulty selector
        for button in self.btn_lb_difficulty.values():
            button.draw(self.screen)
        pygame.draw.rect(
            self.screen, self.white, self.rect_lb_difficulty[self.lb_difficulty], 3
        )

        # Score table
        panel = self.rect_lb_panel
        pygame.draw.rect(self.screen, (30, 30, 30), panel, border_radius=12)
        pygame.draw.rect(self.screen, self.gray, panel, 3, border_radius=12)

        rank_x = panel.x + 30
        score_x = panel.x + 130
        date_x = panel.x + 400

        for label, col_x in (("Rank", rank_x), ("Score", score_x), ("Date", date_x)):
            self.screen.blit(
                self.font_button.render(label, True, self.light_blue),
                (col_x, panel.y + 15),
            )
        pygame.draw.line(
            self.screen, self.dark_gray,
            (panel.x + 30, panel.y + 50), (panel.right - 30, panel.y + 50), 2,
        )

        entries = self.leaderboard.get(
            self._score_key(song["file"], self.lb_difficulty), []
        )
        if not entries:
            msg = self.font_button.render("No scores yet.", True, self.gray)
            self.screen.blit(msg, msg.get_rect(center=panel.center))
        else:
            for i, entry in enumerate(entries[:self.LEADERBOARD_SIZE]):
                y = panel.y + 60 + i * 32
                self.screen.blit(
                    self.font_button.render(f"{i + 1}.", True, self.gray),
                    (rank_x, y),
                )
                self.screen.blit(
                    self.font_button.render(f"{entry['score']:,}", True, self.white),
                    (score_x, y),
                )
                self.screen.blit(
                    self.font_button.render(
                        str(entry.get("date", "")), True, self.gray
                    ),
                    (date_x, y),
                )

        self.btn_back_leaderboard.draw(self.screen)

# song select

    def _open_song_select(self):
        """Enter song select and scan for custom songs."""
        self.load_error = ""
        self.panel_song = None
        self._load_custom_songs()
        self.song_page = 0
        self._refresh_song_buttons()
        self.current_state = self.SELECT_SONG

    def _load_custom_songs(self):
        """Find charts that aren't official songs (they live in Chart Files)."""
        self.custom_song_list = []
        if not CHARTS_DIR.is_dir():
            return

        official = {s["file"] for s in self.song_list}
        for path in sorted(CHARTS_DIR.glob(f"*{self.CUSTOM_SONG_EXT}")):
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
            self.custom_song_list.append({"title": title, "file": base})

    def _current_songs(self) -> list[dict]:
        """Return the songs for the active tab."""
        if self.song_tab == self.TAB_CUSTOM:
            return self.custom_song_list
        return self.song_list

    def _page_count(self) -> int:
        """Number of pages"""
        return max(1, math.ceil(len(self._current_songs()) / self.SONGS_PER_PAGE))

    def _fit_text(self, text: str, max_width: int = 270, font=None) -> str:
        """Shorten text with ..."""
        font = font or self.font_button
        if font.size(text)[0] <= max_width:
            return text
        while len(text) > 1 and font.size(text + "...")[0] > max_width:
            text = text[:-1]
        return text + "..."

    def _refresh_song_buttons(self):
        """Rebuild the layout and song buttons for the current tab and page."""
        self._layout_song_select()

        self.song_page = max(0, min(self.song_page, self._page_count() - 1))
        start = self.song_page * self.SONGS_PER_PAGE
        self.visible_songs = self._current_songs()[
            start:start + self.SONGS_PER_PAGE
        ]

        self.btn_songs = []
        self.song_rects = []
        for i, info in enumerate(self.visible_songs):
            rect = pygame.Rect(self.list_x, 250 + i * 100, 300, 80)
            self.song_rects.append(rect)
            self.btn_songs.append(
                Button(
                    *rect, self._fit_text(info["title"]), # type: ignore
                    self.blue, self.light_blue, self.font_button, # type: ignore
                )
            )

    def _layout_song_select(self):
        """Position the song select UI."""
        if self.panel_song is not None:
            self.list_x = 100
        else:
            self.list_x = (self.screen_width - 300) // 2
        x = self.list_x

        # Tabs
        self.rect_tab_official = pygame.Rect(x, 170, 150, 50)
        self.rect_tab_custom = pygame.Rect(x + 150, 170, 150, 50)
        self.btn_tab_official = Button(
            *self.rect_tab_official, "Official", # type: ignore
            self.dark_gray, self.gray, self.font_button, # type: ignore
        )
        self.btn_tab_custom = Button(
            *self.rect_tab_custom, "Custom", # type: ignore
            self.dark_gray, self.gray, self.font_button, # type: ignore
        )

        # Paging and back
        self.btn_page_prev = Button(
            x, 645, 90, 45, "<", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_page_next = Button(
            x + 210, 645, 90, 45, ">", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_back_select = Button(
            x, 700, 300, 100, "Back",
            self.dark_gray, self.gray, self.font_button,
        )

        # Info panel on the right
        panel_x = 470
        self.rect_panel = pygame.Rect(
            panel_x, 170, self.screen_width - panel_x - 70, 620
        )
        btn_w, btn_h = 260, 80
        btn_y = self.rect_panel.bottom - 30 - btn_h
        self.btn_panel_play = Button(
            self.rect_panel.x + 30, btn_y, btn_w, btn_h, "Play",
            self.green, self.light_green, self.font_button,
        )
        self.btn_panel_close = Button(
            self.rect_panel.right - 30 - btn_w, btn_y, btn_w, btn_h, "Close",
            self.dark_gray, self.gray, self.font_button,
        )

        # Difficulty selector (inside the info panel)
        diff_colors = self._difficulty_colors()
        diff_w, diff_h, diff_gap = 100, 40, 10
        diff_x = self.rect_panel.x + 30 + 180
        diff_y = self.rect_panel.y + 185

        self.rect_difficulty: dict[str, pygame.Rect] = {}
        self.btn_difficulty: dict[str, Button] = {}
        for i, name in enumerate(self.DIFFICULTIES):
            rect = pygame.Rect(
                diff_x + i * (diff_w + diff_gap), diff_y, diff_w, diff_h
            )
            color, hover = diff_colors[name]
            self.rect_difficulty[name] = rect
            self.btn_difficulty[name] = Button(
                *rect, name.title(), color, hover, self.font_button, # type: ignore
            )

        # Volume / offset controls (inside the info panel)
        ctrl_x = self.rect_panel.x + 30 + 180
        ctrl_w, ctrl_h = 50, 40
        vol_y = self.rect_panel.y + 312
        offset_y = self.rect_panel.y + 364

        self.btn_panel_vol_down = Button(
            ctrl_x, vol_y, ctrl_w, ctrl_h, "-",
            self.dark_gray, self.gray, self.font_button,
        )
        self.btn_panel_vol_up = Button(
            ctrl_x + 170, vol_y, ctrl_w, ctrl_h, "+",
            self.dark_gray, self.gray, self.font_button,
        )
        self.btn_panel_offset_down = Button(
            ctrl_x, offset_y, ctrl_w, ctrl_h, "-",
            self.dark_gray, self.gray, self.font_button,
        )
        self.btn_panel_offset_up = Button(
            ctrl_x + 170, offset_y, ctrl_w, ctrl_h, "+",
            self.dark_gray, self.gray, self.font_button,
        )
        # Editor button (top right)
        editor_label = "Edit Chart" if self.panel_song is not None else "New Chart"
        self.btn_editor = Button(
            self.screen_width - 70 - 200, 75, 200, 50, editor_label,
            self.blue, self.light_blue, self.font_button,
        )

    def _set_panel_song(self, info: dict | None):
        """Open the info panel for a song"""
        self.panel_song = info
        self.load_error = ""
        self._refresh_song_buttons()

    def _draw_song_panel(self):
        """Draw the song and settings info box on the right side."""
        info = self.panel_song
        if info is None:
            return

        panel = self.rect_panel
        pygame.draw.rect(self.screen, (30, 30, 30), panel, border_radius=12)
        pygame.draw.rect(self.screen, self.gray, panel, 3, border_radius=12)

        x = panel.x + 30
        inner = panel.width - 60
        value_x = x + 180

        def row(label: str, value: str, y: int):
            label_surf = self.font_button.render(label, True, self.gray)
            self.screen.blit(label_surf, (x, y))
            value = self._fit_text(value, inner - 180)
            value_surf = self.font_button.render(value, True, self.white)
            self.screen.blit(value_surf, (value_x, y))

        def stepper(label: str, value: str, y: int, btn_down, btn_up):
            label_surf = self.font_button.render(label, True, self.gray)
            self.screen.blit(label_surf, (x, y))
            value_surf = self.font_button.render(value, True, self.white)
            self.screen.blit(
                value_surf,
                value_surf.get_rect(center=(value_x + 110, y + 12)),
            )
            btn_down.draw(self.screen)
            btn_up.draw(self.screen)

        # Title
        title = self._fit_text(info["title"], inner, self.font_panel_title)
        self.screen.blit(
            self.font_panel_title.render(title, True, self.white),
            (x, panel.y + 30),
        )

        # Song info
        is_custom = info in self.custom_song_list
        row("Type", "Custom song" if is_custom else "Official song", panel.y + 100)
        row("File", info["file"], panel.y + 145)

        # Difficulty selector
        self.screen.blit(
            self.font_button.render("Difficulty", True, self.gray),
            (x, panel.y + 193),
        )
        for button in self.btn_difficulty.values():
            button.draw(self.screen)
        pygame.draw.rect(
            self.screen, self.white, self.rect_difficulty[self.difficulty], 3
        )

        pygame.draw.line(
            self.screen, self.dark_gray,
            (x, panel.y + 250), (panel.right - 30, panel.y + 250), 2,
        )

        # Settings
        self.screen.blit(
            self.font_button.render("Settings", True, self.light_blue),
            (x, panel.y + 270),
        )
        stepper(
            "Volume", f"{self.volume}%", panel.y + 320,
            self.btn_panel_vol_down, self.btn_panel_vol_up,
        )
        stepper(
            "Offset", f"{self.offset:.1f}", panel.y + 372,
            self.btn_panel_offset_down, self.btn_panel_offset_up,
        )
        hint = self._fit_text("These apply to every song.", inner)
        self.screen.blit(
            self.font_button.render(hint, True, self.gray),
            (x, panel.y + 430),
        )

        # Load error (shown here instead of under the list)
        if self.load_error:
            err = self._fit_text(self.load_error, inner)
            self.screen.blit(
                self.font_button.render(err, True, self.light_red),
                (x, self.btn_panel_play.rect.y - 45),
            )

        self.btn_panel_play.draw(self.screen)
        self.btn_panel_close.draw(self.screen)

    def _set_song_tab(self, tab: str):
        """Switch between the official and custom song lists."""
        self.load_error = ""

        if tab != self.song_tab:
            self.song_tab = tab
            self.song_page = 0
            self._refresh_song_buttons()

    def _start_song(self, info: dict):
        """Launch the chosen song and show the score afterwards."""
        self.selected_song = info
        self.load_error = ""
        song = Song(
            self.screen, info["file"], self.difficulty,
            volume=self.volume / 100, offset=self.offset
        )
        if song.song is None or song.chart_notes is None:
            self.load_error = (
                f'Could not load "{info["title"]}" ({self.difficulty}).'
            )
            return

        self.song = song
        self.song.play()
        if self.song.stopped:
            self.current_state = self.MAIN_MENU
        else:
            self.points = self.song.score.points
            self._record_score(info["file"], self.difficulty, self.points)
            self.current_state = self.PLAY_GAME
        self.song = None

    def _handle_difficulty_click(self, event) -> bool:
        """Select a difficulty if one of its buttons was clicked."""
        for name, button in self.btn_difficulty.items():
            if button.is_clicked(event):
                self.difficulty = name
                self.load_error = ""
                return True
        return False
    
    def _open_editor(self, info: dict | None):
        """Open the chart editor for a custom song, or for a brand new chart."""
        if info is not None and info not in self.custom_song_list:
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

        Editor(self.screen).edit(name, filename)

        # Drop the cached copy so unsaved edits are discarded
        # and saved ones are re-read from disk
        clear_cached_chart(filename)

        self.load_error = ""
        self.panel_song = None
        self._load_custom_songs()
        if is_new:
            self.song_tab = self.TAB_CUSTOM
        self.song_page = 0
        self._refresh_song_buttons()

    def _editor_allowed(self) -> bool:
        """The editor is only available for new charts and custom songs."""
        return (
            self.panel_song is None
            or self.panel_song in self.custom_song_list
        )