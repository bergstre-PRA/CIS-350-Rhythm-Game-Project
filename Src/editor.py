"""Interactive chart editor for creating and editing rhythm-game charts."""

# pylint: disable=no-member

import math
from typing import Callable
from fractions import Fraction
from time import perf_counter
from pathlib import Path
from tkinter import filedialog
import shutil
import pygame

from charts import (
    ChartNote,
    ChartFile,
    beat_to_seconds,
    seconds_to_beat,
    get_chart_notes,
    save_chart_file,
    find_song,
    get_chart_data,
    SONGS_DIR,
)
from button import Button
from note import Note, APPROACH_TIME
from judgement import JudgementLine

_LANE_COLOR1 = (100, 100, 100)
_LANE_COLOR2 = (80, 80, 80)
_SCROLL_SPEED = 0.25


class Editor:
    """Provide the UI and editing tools for a rhythm-game chart."""

    def __init__(self, screen: pygame.Surface, name: str, filename: str):
        self._screen = screen

        self._left_pane = pygame.Rect(0, 0, 240, 900)
        self._pane_color = (50, 50, 50)
        self._timeline_pane = pygame.Rect(240, 0, 720, 900)

        self._playback_line: JudgementLine = JudgementLine(
                    (0, 0, 0),
                    self._timeline_pane.width,
                    4,
                    self._timeline_pane.centerx,
                    int(900 * 0.8),
                )

        self._lanes: list[pygame.Rect] = [
            pygame.Rect(240, 0, 180, 900),
            pygame.Rect(420, 0, 180, 900),
            pygame.Rect(600, 0, 180, 900),
            pygame.Rect(780, 0, 180, 900),
        ]

        self._right_pane = pygame.Rect(960, 0, 240, 900)

        self._font_32 = pygame.font.Font(None, 32)
        self._font_24 = pygame.font.Font(None, 24)

        self._selected_snap: str = "1/4"
        self._note_speed: int = 5
        self._playback_time = 0
        self._playback_beat = 1
        self._running = True
        self._playing = False
        self._notes: pygame.sprite.Group = pygame.sprite.Group()
        self._note_selected: Note | None = None

        out: ChartFile | None = get_chart_data(filename)
        if out is None:
            out = ChartFile(
                filename=filename,
                display_name=name,
                audio=None,
                bpm=120,
                beats=4,
                charts={},
            )
        self._chart_file = out

        if self._chart_file["charts"]:
            self.__change_difficulty(next(iter(self._chart_file["charts"])))
        else:
            self.__change_difficulty("easy")

        if self._chart_file["audio"] is None:
            self._audio = None
        else:
            self._audio = find_song(self._chart_file["audio"])

        if self._audio is not None:
            pygame.mixer.music.load(self._audio, "mp3")
        self.__update_note_speed(self._note_speed)
        self.__init_ui()
        self._play_timer: float = 0
        self._playback_start: float = 0
        self.__edit()

    def __update_chart(self):
        self._chart_file["charts"][self._selected_difficulty] = []
        for note in self._notes:
            if isinstance(note, Note):
                chart_note: ChartNote = ChartNote(
                    beat=note.beat, length=note.length, lane=note.lane
                    )
                self._chart_file["charts"][self._selected_difficulty].append(
                    chart_note
                )

    def __snap(self, set_snap: str | None = None) -> float | None:
        """Placeholder docstring."""
        if set_snap is None:
            snap = self._selected_snap
        else:
            snap = set_snap

        if snap == "None":
            return None
        return float(Fraction(snap))

    def __update_playback_beat(
        self,
        value: float,
        set_snap: str | None = None,
    ):
        value = max(1, value)
        snap = self.__snap(set_snap)
        if snap:
            self._playback_beat = round(value / snap) * snap
        else:
            self._playback_beat = value
        self._playback_time = beat_to_seconds(
            self._playback_beat,
            self._chart_file["bpm"],
        )

    def __update_playback_time(self, value: float):
        value = max(0, value)
        self._playback_time = round(value, 6)
        self._playback_beat = seconds_to_beat(
            self._playback_time,
            self._chart_file["bpm"],
        )

    def __render_text(
            self, font: pygame.font.Font, text: str, **kwargs
            ) -> tuple[pygame.Surface, pygame.Rect]:
        surf = font.render(
            text, True, (255, 255, 255)
        )
        rect = surf.get_rect(**kwargs)
        return (surf, rect)

    def __render_playback_text(self):
        self._screen.blit(*self.__render_text(
            self._font_24,
            str(round(self._playback_beat, 2)),
            midleft=(self._right_pane.centerx + 5, 625)
            ))
        self._screen.blit(*self.__render_text(
            self._font_24,
            str(round(self._playback_time, 2)),
            midleft=(self._right_pane.centerx + 5, 650)
            ))

    def __update_snap_buttons(self):
        snap_buttons = [
            self._btn_none,
            self._btn_16,
            self._btn_8,
            self._btn_4,
            self._btn_2,
        ]
        for b in snap_buttons:
            if b.text.lower() == self._selected_snap.lower():
                b.color = (30, 30, 30)
                b.hover_color = (30, 30, 30)
            else:
                b.color = self._pane_color
                b.hover_color = (100, 100, 100)

    def __update_note_speed(self, value: int):
        if 0 < value < 11:
            self._note_speed = value

        distance = self._playback_line.y + 70
        self._pixels_per_beat = distance / (
            APPROACH_TIME[str(self._note_speed)] * self._chart_file["bpm"] / 60
            )

    def __init_ui(self):

        self._ui_text = [
            # Note
            self.__render_text(
                self._font_32, "Note", center=(self._right_pane.centerx, 150)
                ),
            # Song
            self.__render_text(
                self._font_32, "Song", center=(self._left_pane.centerx, 50)
                ),
            self.__render_text(
                self._font_24,
                "Song Name:",
                midright=(self._left_pane.centerx - 5, 150),
                ),
            self.__render_text(
                self._font_24,
                "bpm:",
                midright=(self._left_pane.centerx - 5, 200),
                ),
            self.__render_text(
                self._font_24,
                "Beats:",
                midright=(self._left_pane.centerx - 5, 250),
                ),
            self.__render_text(
                self._font_24,
                "Audio:",
                midright=(self._left_pane.centerx - 5, 300),
            ),

            # Song section 2
            self.__render_text(
                self._font_24,
                "Difficulty",
                center=(self._left_pane.centerx, 400),
                ),
            self.__render_text(
                self._font_24, "Snap", center=(self._left_pane.centerx, 500)
                ),
            self.__render_text(
                self._font_24,
                "Note Speed: ",
                midright=(self._left_pane.centerx - 5, 600),
                ),

            # File
            self.__render_text(
                self._font_32, "File", center=(self._left_pane.centerx, 700)
                ),

            # Cursor
            self.__render_text(
                self._font_32, "Cursor", center=(self._right_pane.centerx, 50)
                ),
            self.__render_text(
                self._font_24,
                "Beat:",
                midright=(self._right_pane.centerx - 5, 75),
                ),
            self.__render_text(
                self._font_24,
                "Time:",
                midright=(self._right_pane.centerx - 5, 100),
                ),

            # Playback line
            self.__render_text(
                self._font_32,
                "Playback Line",
                center=(self._right_pane.centerx, 600),
                ),
            self.__render_text(
                self._font_24,
                "Beat:",
                midright=(self._right_pane.centerx - 5, 625),
                ),
            self.__render_text(
                self._font_24,
                "Time:",
                midright=(self._right_pane.centerx - 5, 650),
                ),
        ]

        self._note_editor_ui = [
                self.__render_text(
                    self._font_24,
                    "Beat:",
                    midright=(self._right_pane.centerx - 5, 200),
                    ),
                self.__render_text(
                    self._font_24,
                    "Lane:",
                    midright=(self._right_pane.centerx - 5, 250),
                    ),
                self.__render_text(
                    self._font_24,
                    "Length:",
                    midright=(self._right_pane.centerx - 5, 300),
                    )
        ]

        self._no_note = self.__render_text(
            self._font_24,
            "No note selected",
            center=(self._right_pane.centerx, 175),
            )

        w = 70
        h = 40
        offset = w + 5
        center = self._left_pane.width // 2 - (w // 2)

        # Playback
        self._btn_restart = Button(
            pygame.Rect(
                center - offset,
                75,
                w,
                h
            ),
            "Restart",
            (150, 150, 150),
            (100, 100, 100),
            self._font_24
        )
        self._btn_play = Button(
            pygame.Rect(
                center,
                75,
                w,
                h
            ),
            "Play",
            (150, 150, 150),
            (100, 100, 100),
            self._font_24
        )
        self._btn_end = Button(
            pygame.Rect(
                center + offset,
                75,
                w,
                h
            ),
            "End",
            (150, 150, 150),
            (100, 100, 100),
            self._font_24
        )

        # Song
        self._btn_name = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 5,
                150 - h // 2,
                100,
                h
            ),
            self._chart_file["display_name"],
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_bpm = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 5,
                200 - h // 2,
                100,
                h
            ),
            str(self._chart_file["bpm"]),
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_beats = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 5,
                250 - h // 2,
                100,
                h
            ),
            str(self._chart_file["beats"]),
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_audio = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 5,
                300 - h // 2,
                100,
                h
            ),
            self._chart_file["audio"] or "Select Audio",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_speed = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 5,
                600 - h // 2,
                100,
                h
            ),
            str(self._note_speed),
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )

        # Difficulty
        self._btn_easy = Button(
            pygame.Rect(
                center - offset,
                425,
                75,
                h
            ),
            "Easy",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_normal = Button(
            pygame.Rect(
                center,
                425,
                75,
                h
            ),
            "Normal",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_hard = Button(
            pygame.Rect(
                center + offset,
                425,
                75,
                h
            ),
            "Hard",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )

        # Snap (none, 1/16, 1/8, 1/4, 1/2)
        self._btn_none = Button(
            pygame.Rect(
                self._left_pane.width // 2 - 114,
                525,
                45,
                h,
            ),
            "None",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_16 = Button(
            pygame.Rect(
                self._left_pane.width // 2 - 68,
                525,
                45,
                h
            ),
            "1/16",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_8 = Button(
            pygame.Rect(
                self._left_pane.width // 2 - 22,
                525,
                45,
                h
            ),
            "1/8",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_4 = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 24,
                525,
                45,
                h
            ),
            "1/4",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_2 = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 70,
                525,
                45,
                h
            ),
            "1/2",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )

        # File
        self._btn_save = Button(
            pygame.Rect(
                self._left_pane.width // 2 - 95,
                725,
                75,
                h
            ),
            "Save",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_exit = Button(
            pygame.Rect(
                self._left_pane.width // 2 + 20,
                725,
                75,
                h
            ),
            "Exit",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )

        # Note
        self._btn_note_beat = Button(
            pygame.Rect(
                self._right_pane.x + self._right_pane.width // 2 + 5,
                200 - h // 2,
                100,
                h
            ),
            "placeholder",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_note_lane = Button(
            pygame.Rect(
                self._right_pane.x + self._right_pane.width // 2 + 5,
                250 - h // 2,
                100,
                h
            ),
            "placeholder",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )
        self._btn_note_length = Button(
            pygame.Rect(
                self._right_pane.x + self._right_pane.width // 2 + 5,
                300 - h // 2,
                100,
                h
            ),
            "placeholder",
            self._pane_color,
            (100, 100, 100),
            self._font_24
        )

        self._note_buttons = [
            self._btn_note_beat,
            self._btn_note_lane,
            self._btn_note_length,
        ]

        self._buttons: list[Button] = [
            self._btn_end,
            self._btn_play,
            self._btn_restart,
            self._btn_name,
            self._btn_bpm,
            self._btn_beats,
            self._btn_audio,
            self._btn_easy,
            self._btn_normal,
            self._btn_hard,
            self._btn_none,
            self._btn_8,
            self._btn_16,
            self._btn_4,
            self._btn_2,
            self._btn_save,
            self._btn_exit,
            self._btn_speed
        ]

        self.__update_difficulty_buttons()
        self.__update_snap_buttons()
        self.__update_note_buttons()

    def __set_notes(self, difficulty: str) -> bool:
        chart_notes = get_chart_notes(self._chart_file, difficulty)
        if chart_notes is None:
            return False
        self._notes.empty()
        for note_data in chart_notes:
            lane = note_data["lane"]
            beat = note_data["beat"]
            length = note_data["length"]
            note = Note(
                lane, beat, length, self._chart_file["bpm"], self._screen,
                self._note_speed, self._playback_line.y
                )
            self._notes.add(note)
        return True

    def __update_notes(self):
        for note in self._notes:
            if isinstance(note, Note):
                note.update_pos(self._playback_time)

    def __get_cursor_beat(self):
        mouse_pos = pygame.mouse.get_pos()[1]
        beat = self._playback_beat + (
            self._playback_line.y - mouse_pos
        ) / self._pixels_per_beat

        snap = self.__snap()
        if snap:
            beat = round(beat / snap) * snap

        return round(beat, 6)

    def __get_cursor_time(self) -> float:
        return beat_to_seconds(
            self.__get_cursor_beat(),
            self._chart_file["bpm"],
        )

    def __add_note(self, beat: float, lane: int):
        if beat < 1:
            return
        for n in self._notes:
            if isinstance(n, Note):
                if n.beat == beat and n.lane == lane:
                    return
        note = Note(
            lane, beat, 0, self._chart_file["bpm"], self._screen,
            self._note_speed, self._playback_line.y
            )
        self._notes.add(note)

    def __delete_note(self, note: Note):
        for n in self._notes:
            if isinstance(note, Note):
                if n.beat == note.beat and n.lane == note.lane:
                    self._notes.remove(n)
        if note is not None:
            del note

    def __render_cursor_pos(self):
        self._screen.blit(*self.__render_text(
            self._font_24,
            str(round(self.__get_cursor_beat(), 4)),
            midleft=(self._right_pane.centerx + 5, 75)
            ))
        self._screen.blit(*self.__render_text(
            self._font_24,
            str(round(self.__get_cursor_time(), 4)),
            midleft=(self._right_pane.centerx + 5, 100)
            ))

    def __beat_to_pos(self, beat: float) -> float:
        return (
            self._playback_line.y
            - (beat - self._playback_beat) * self._pixels_per_beat
        )

    def __render_measure_lines(self):
        next_measure = math.trunc(self._playback_beat) + 1
        while self.__beat_to_pos(next_measure) > 0:
            pos = int(self.__beat_to_pos(next_measure))
            pygame.draw.rect(
                self._screen,
                (90, 90, 90),
                pygame.Rect(
                    self._timeline_pane.x,
                    pos - 2,
                    self._timeline_pane.width,
                    4,
                )
            )
            next_measure += 1

    def __render_note_editor(self):
        if self._note_selected is not None:
            for t in self._note_editor_ui:
                self._screen.blit(*t)
            for b in self._note_buttons:
                b.draw(self._screen)
        else:
            self._screen.blit(*self._no_note)

    def __draw_notes(self):
        for note in self._notes:
            if isinstance(note, Note):
                if (
                    -100
                    < note.world_position
                    < self._screen.get_height() + 100
                ):
                    self._screen.blit(note.image, note.rect)

    def __draw(self):

        pygame.draw.rect(self._screen, self._pane_color, self._left_pane)
        pygame.draw.rect(self._screen, self._pane_color, self._right_pane)

        for b in self._buttons:
            b.draw(self._screen)
        for t in self._ui_text:
            self._screen.blit(*t)
        self.__render_note_editor()

        pygame.draw.rect(self._screen, _LANE_COLOR1, self._lanes[0])
        pygame.draw.rect(self._screen, _LANE_COLOR2, self._lanes[1])
        pygame.draw.rect(self._screen, _LANE_COLOR1, self._lanes[2])
        pygame.draw.rect(self._screen, _LANE_COLOR2, self._lanes[3])

        self._screen.blit(self._playback_line.image, self._playback_line.rect)
        self.__render_playback_text()
        self.__render_cursor_pos()
        self.__render_measure_lines()
        self.__update_notes()
        self.__draw_notes()

        pygame.display.flip()

    def __update_difficulty_buttons(self):
        for b in [self._btn_easy, self._btn_normal, self._btn_hard]:
            if b.text.lower() == self._selected_difficulty.lower():
                b.color = (30, 30, 30)
                b.hover_color = (30, 30, 30)
            else:
                b.color = self._pane_color
                b.hover_color = (100, 100, 100)

    def __reset_locals(self):
        self.__update_playback_beat(1)
        self._note_selected = None

    def __change_difficulty(self, difficulty: str):
        if self._chart_file["charts"].get(difficulty) is None:
            self._chart_file["charts"][difficulty] = []
        self._selected_difficulty = difficulty
        self.__reset_locals()
        self.__set_notes(self._selected_difficulty)

    def __update_note_buttons(self):
        if self._note_selected is not None:
            self._btn_note_lane.text = str(self._note_selected.lane + 1)
            self._btn_note_length.text = str(self._note_selected.length)
            self._btn_note_beat.text = str(round(self._note_selected.beat, 6))

    def __exit(self):
        self._running = False
        pygame.mixer.music.stop()

    def __text_input(
            self,
            btn: Button,
            condition: Callable[[str], bool],
            clear: bool = False,
            strip: bool = False,
            ) -> str:
        before_text = btn.text
        before_color = btn.color
        before_hover = btn.hover_color
        btn.color = (150, 150, 150)
        btn.hover_color = (150, 150, 150)

        if clear:
            btn.text = ""

        going = True
        while going:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    going = False
                    self._running = False

                if event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:
                        btn.text = before_text
                        going = False
                    elif event.key == pygame.K_RETURN:
                        going = False
                    elif event.key == pygame.K_BACKSPACE:
                        btn.text = btn.text[:-1]
                    else:
                        s = btn.text + event.unicode
                        if condition(s):
                            btn.text = s
                    stripped = btn.text.lstrip("0")
                    if strip and btn.text != stripped:
                        if stripped == "":
                            btn.text = "0"
                        else:
                            btn.text = stripped
            self.__play_step()
            self.__draw()

        if not condition(btn.text):
            btn.text = before_text
        btn.color = before_color
        btn.hover_color = before_hover
        return btn.text

    def __is_pos_float(self, s: str) -> bool:
        try:
            n = float(s)
            return n >= 0
        except ValueError:
            return False

    def __is_pos_int(self, s: str) -> bool:
        try:
            n = int(s)
            return n >= 0
        except ValueError:
            return False

    def __play_step(self):
        if self._playing:
            self._play_timer: float = perf_counter() - self._playback_start
            self.__update_playback_time(self._play_timer)

    def __handle_event(self, event):
        # Song
        if self._btn_restart.is_clicked(event):
            self.__update_playback_beat(1)
        elif self._btn_play.is_clicked(event):
            if self._playing:
                self._playing = False
                pygame.mixer.music.stop()
                self._btn_play.color = (150, 150, 150)
                self._btn_play.hover_color = (100, 100, 100)
            elif self._audio is not None:
                pygame.mixer.music.play()
                pygame.mixer.music.set_pos(self._playback_time)
                self._playback_start = perf_counter() - self._playback_time
                self._playing = True
                self._btn_play.color = (30, 30, 30)
                self._btn_play.hover_color = (30, 30, 30)
                self._note_selected = None
        elif self._btn_end.is_clicked(event):
            # Playback position moves to the farthest note
            if len(self._notes) > 0:
                farthest_note = max(
                    self._notes,
                    key=lambda n: n.beat,
                )
                self.__update_playback_beat(farthest_note.beat)
            else:
                self.__update_playback_beat(1)

        elif self._btn_name.is_clicked(event):
            self._chart_file["display_name"] = self.__text_input(
                self._btn_name,
                lambda s: len(s) > 0,
                )
        elif self._btn_bpm.is_clicked(event):
            self._chart_file["bpm"] = float(self.__text_input(
                self._btn_bpm,
                lambda s: self.__is_pos_float(s) and float(s) > 0,
                True,
                True
                ))
            for note in self._notes:
                if isinstance(note, Note):
                    note.bpm = self._chart_file["bpm"]
            self.__update_note_speed(self._note_speed)
            self.__update_playback_time(self._playback_time)
        elif self._btn_beats.is_clicked(event):
            self._chart_file["beats"] = int(self.__text_input(
                self._btn_beats,
                self.__is_pos_int,
                True,
                True
                ))
        elif self._btn_audio.is_clicked(event) and not self._playing:
            download_path = Path.home() / "Downloads"
            if not download_path.exists():
                download_path = Path('/')
            input_file = filedialog.askopenfilename(
                initialdir=download_path,
                title="Select Song File",
                filetypes=(("mp3 files", "*.mp3"),)
                )
            if input_file:
                dst = SONGS_DIR / Path(input_file).name
                i = 1
                ndst = dst
                while ndst.exists():
                    ndst = dst.with_stem(f"{dst.stem}_{i}")
                    i += 1
                self._audio = Path(shutil.copy(input_file, ndst))
                self._chart_file["audio"] = self._audio.name
                self._btn_audio.text = self._audio.name
                pygame.mixer.music.load(self._audio, "mp3")
        elif self._btn_speed.is_clicked(event):
            self._note_speed = int(self.__text_input(
                self._btn_speed,
                lambda s: self.__is_pos_int(s) and 0 < int(s) < 11,
                True,
                True
                ))
            self.__update_note_speed(self._note_speed)
            for note in self._notes:
                if isinstance(note, Note):
                    note.speed = self._note_speed

        # Snap
        if self._btn_none.is_clicked(event):
            self._selected_snap = "None"
            self.__update_snap_buttons()
        elif self._btn_16.is_clicked(event):
            self._selected_snap = "1/16"
            self.__update_snap_buttons()
        elif self._btn_8.is_clicked(event):
            self._selected_snap = "1/8"
            self.__update_snap_buttons()
        elif self._btn_4.is_clicked(event):
            self._selected_snap = "1/4"
            self.__update_snap_buttons()
        elif self._btn_2.is_clicked(event):
            self._selected_snap = "1/2"
            self.__update_snap_buttons()

        # File
        elif self._btn_save.is_clicked(event):
            self.__update_chart()
            save_chart_file(self._chart_file)
        elif self._btn_exit.is_clicked(event):

            self._running = False

        # Note
        if self._note_selected is not None and not self._playing:
            if self._btn_note_beat.is_clicked(event):
                beat = float(self.__text_input(
                    self._btn_note_beat,
                    lambda s: self.__is_pos_float(s) and float(s) >= 1,
                    True,
                    True
                    ))
                for note in self._notes:
                    if (
                        note.beat,
                        note.lane,
                    ) == (beat, self._note_selected.lane):
                        beat = self._note_selected.beat
                        break
                self._note_selected.beat = beat
            elif self._btn_note_length.is_clicked(event):
                self._note_selected.length = float(self.__text_input(
                    self._btn_note_length,
                    self.__is_pos_float,
                    True,
                    True))
            elif self._btn_note_lane.is_clicked(event):
                lane = int(self.__text_input(
                    self._btn_note_lane,
                    lambda s:
                        self.__is_pos_int(s) and 0 < int(s) < 5,
                    True,
                    True
                    )) - 1
                for note in self._notes:
                    if (
                        note.beat,
                        note.lane,
                    ) == (self._note_selected.beat, lane):
                        lane_text = str(self._note_selected.lane)
                        self._btn_note_lane.text = lane_text
                    else:
                        self._note_selected.lane = lane

        if event.type == pygame.MOUSEWHEEL and not self._playing:
            scroll = _SCROLL_SPEED
            if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                scroll = 1
            self.__update_playback_beat(
                self._playback_beat + event.y * scroll,
                "1/4",
            )
            self.__render_playback_text()

        # Difficulty
        if not self._playing:
            if self._btn_easy.is_clicked(event):
                self.__update_chart()
                self.__change_difficulty("easy")
                self.__update_difficulty_buttons()
            elif self._btn_normal.is_clicked(event):
                self.__update_chart()
                self.__change_difficulty("normal")
                self.__update_difficulty_buttons()
            elif self._btn_hard.is_clicked(event):
                self.__update_chart()
                self.__change_difficulty("hard")
                self.__update_difficulty_buttons()

        if event.type == pygame.MOUSEBUTTONDOWN and not self._playing:
            m_pos = pygame.mouse.get_pos()
            if event.button == 1:
                empty = True
                for button in self._buttons + self._note_buttons:
                    if pygame.Rect.collidepoint(button.rect, m_pos):
                        empty = False
                if self._timeline_pane.collidepoint(m_pos):
                    target = None
                    for note in self._notes:
                        if isinstance(note, Note):
                            if pygame.Rect.collidepoint(note.rect, m_pos):
                                target = note
                                self._note_selected = note
                                self.__update_note_buttons()
                                break

                    if target is None:
                        for lane in self._lanes:
                            if pygame.Rect.collidepoint(lane, m_pos):
                                target = lane
                                self.__add_note(
                                    self.__get_cursor_beat(),
                                    self._lanes.index(lane),
                                )
                                break
                elif empty:
                    self._note_selected = None
            elif event.button == 3:
                for note in self._notes:
                    if isinstance(note, Note):
                        if pygame.Rect.collidepoint(note.rect, m_pos):
                            self._note_selected = None
                            self.__update_note_buttons()
                            self.__delete_note(note)
                            break

    def __edit(self) -> bool:
        clock = pygame.time.Clock()
        while self._running:

            self.__play_step()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.__exit()

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.__exit()

                self.__handle_event(event)

            self.__draw()
            clock.tick(60)
        return True
