"""Main menu for the rhythm game."""

from __future__ import annotations

import math
import os
import pygame

from button import Button

from songs import Song


class Menu:
    """Contains the main menu, settings, song selection, and play flow."""

    # Variables for menu states
    MAIN_MENU = "main menu"
    SETTINGS = "settings"
    SELECT_SONG = "select song"
    PLAY_GAME = "play game"

    # Custom song variables
    CUSTOM_SONG_DIR = "CustomSongs"
    CUSTOM_SONG_EXT = ".json"
    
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

        # Settings variables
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
        self.btn_settings = Button(
            450, 340, 300, 100, "Settings",
            self.blue, self.light_blue, self.font_button,
        )
        self.btn_quit = Button(
            450, 460, 300, 100, "Quit",
            self.red, self.light_red, self.font_button,
        )

        # Settings buttons
        self.btn_vol_up = Button(
            740, 250, 60, 40, "+", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_vol_down = Button(
            400, 250, 60, 40, "-", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_offset_up = Button(
            740, 350, 60, 40, "+", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_offset_down = Button(
            400, 350, 60, 40, "-", self.dark_gray, self.gray, self.font_button,
        )
        self.btn_back_settings = Button(
            450, 500, 300, 100, "Back",
            self.dark_gray, self.gray, self.font_button,
        )

        self.btn_back_play = Button(
            450, 700, 300, 100, "Main Menu",
            self.dark_gray, self.gray, self.font_button,
        )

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
            elif self.btn_settings.is_clicked(event):
                self.current_state = self.SETTINGS
            elif self.btn_quit.is_clicked(event):
                quit_requested = True

        elif self.current_state == self.SETTINGS:
            if self.btn_vol_up.is_clicked(event):
                self.volume = min(100, self.volume + 10)
            elif self.btn_vol_down.is_clicked(event):
                self.volume = max(0, self.volume - 10)
            elif self.btn_offset_up.is_clicked(event):
                self.offset = round(min(1.0, self.offset + 0.1), 1)
            elif self.btn_offset_down.is_clicked(event):
                self.offset = round(max(-1.0, self.offset - 0.1), 1)
            elif self.btn_back_settings.is_clicked(event):
                self.current_state = self.MAIN_MENU

        elif self.current_state == self.SELECT_SONG:
            if self.btn_back_select.is_clicked(event):
                self.current_state = self.MAIN_MENU
            elif self.panel_song is not None and self.btn_panel_play.is_clicked(event):
                self._start_song(self.panel_song)
            elif self.panel_song is not None and self.btn_panel_close.is_clicked(event):
                self._set_panel_song(None)
            elif self.panel_song is not None and self._handle_difficulty_click(event):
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
            self.btn_settings.draw(self.screen)
            self.btn_quit.draw(self.screen)

        elif self.current_state == self.SETTINGS:
            title_surface = self.font_title.render(
                "SETTINGS", True, self.white
                )
            self.screen.blit(
                title_surface,
                title_surface.get_rect(center=(self.screen_width // 2, 120)),
            )

            vol_text = self.font_button.render(
                f"Volume: {self.volume}%", True, self.white
            )
            self.screen.blit(
                vol_text,
                vol_text.get_rect(center=(self.screen_width // 2, 270)),
            )

            offset_text = self.font_button.render(
                f"Offset: {self.offset:.1f}", True, self.white
            )
            self.screen.blit(
                offset_text,
                offset_text.get_rect(center=(self.screen_width // 2, 370)),
            )

            self.btn_vol_down.draw(self.screen)
            self.btn_vol_up.draw(self.screen)
            self.btn_offset_down.draw(self.screen)
            self.btn_offset_up.draw(self.screen)
            self.btn_back_settings.draw(self.screen)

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
            self._draw_song_panel()

    def _open_song_select(self):
        """Enter song select and scan for custom songs."""
        self.load_error = ""
        self.panel_song = None
        self._load_custom_songs()
        self.song_page = 0
        self._refresh_song_buttons()
        self.current_state = self.SELECT_SONG

    def _load_custom_songs(self):
        """Scan the custom song folder for usermade songs."""
        self.custom_song_list = []
        if not os.path.isdir(self.CUSTOM_SONG_DIR):
            return

        for filename in sorted(os.listdir(self.CUSTOM_SONG_DIR)):
            base, ext = os.path.splitext(filename)
            if ext.lower() == self.CUSTOM_SONG_EXT:
                self.custom_song_list.append(
                    {
                        "title": base.replace("_", " "),
                        "file": os.path.join(self.CUSTOM_SONG_DIR, base),
                    }
                )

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
        diff_colors = {
            "easy": (self.green, self.light_green),
            "medium": (self.blue, self.light_blue),
            "hard": (self.red, self.light_red),
        }
        diff_w, diff_h, diff_gap = 90, 40, 10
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

        # Settings info
        self.screen.blit(
            self.font_button.render("Settings", True, self.light_blue),
            (x, panel.y + 270),
        )
        row("Volume", f"{self.volume}%", panel.y + 320)
        row("Offset", f"{self.offset:.1f}", panel.y + 365)
        hint = self._fit_text("Change these in Settings on the main menu.", inner)
        self.screen.blit(
            self.font_button.render(hint, True, self.gray),
            (x, panel.y + 420),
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
        song = Song(self.screen, info["file"], self.difficulty)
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