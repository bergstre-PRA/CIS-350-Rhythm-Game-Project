import pygame
import math
from charts import *
from button import Button
from typing import Callable
from note import Note, APPROACH_TIME
from judgement import JudgementLine
from fractions import Fraction
from time import perf_counter
from pathlib import Path
from tkinter import filedialog
import shutil

class Editor:

    def __init__(self, screen : pygame.Surface):
        self.screen = screen
        
        self.left_pane = pygame.Rect(0, 0, 240, 900)
        self.pane_color = (50,50,50)
        self.timeline_pane = pygame.Rect(240, 0, 720, 900)

        self.playback_line: JudgementLine = JudgementLine(
                    (0, 0, 0),
                    self.timeline_pane.width,
                    4,
                    self.timeline_pane.centerx,
                    int(900 * 0.8),
                )

        self.lanes : list[pygame.Rect] = [
            pygame.Rect(240, 0, 180, 900),
            pygame.Rect(420, 0, 180, 900),
            pygame.Rect(600, 0, 180, 900),
            pygame.Rect(780, 0, 180, 900)
        ]
        self.lane_color1 = (100,100,100)
        self.lane_color2 = (80,80,80)
        self.scroll_speed = 0.25

        self.right_pane = pygame.Rect(960, 0, 240, 900)

        self.font_32 = pygame.font.Font(None, 32)
        self.font_24 = pygame.font.Font(None, 24)

        self.selected_snap : str = "1/4"
        self.note_speed : int = 5
        self._playback_time = 0
        self._playback_beat = 1
        self.running = True
        self.playing = False

    def _update_chart(self):
        self.chartFile["charts"][self.selected_difficulty] = []
        for note in self.notes:
            if isinstance(note, Note):
                chart_note : ChartNote = ChartNote(beat=note.beat, length=note.length, lane=note.lane)
                self.chartFile["charts"][self.selected_difficulty].append(chart_note)
        self.current_chart = self.chartFile["charts"][self.selected_difficulty]

    def snap(self, set_snap : str | None = None) -> float | None:
        if set_snap is None:
            snap = self.selected_snap
        else:
            snap = set_snap
        
        if snap == "None":
            return None
        else:
            return float(Fraction(snap))

    def _update_playback_beat(self, value : float, set_snap : str | None = None):
        value = max(1, value)
        snap = self.snap(set_snap)
        if snap:
            self._playback_beat = round(value / snap) * snap
        else:
            self._playback_beat = value
        self._playback_time = beat_to_seconds(self._playback_beat, self.chartFile["bpm"])

    def _update_playback_time(self, value : float):
        value = max(0, value)
        self._playback_time = round(value, 6)
        self._playback_beat = seconds_to_beat(self._playback_time, self.chartFile["bpm"])
    
    def _render_text(self, font : pygame.font.Font, text : str, **kwargs) -> tuple[pygame.Surface, pygame.Rect]:
        surf = font.render(
            text, True, (255, 255, 255)
        )
        rect = surf.get_rect(**kwargs)
        return (surf, rect)

    def _render_playback_text(self):
        self.screen.blit(*self._render_text(self.font_24, str(round(self._playback_beat, 2)), midleft=(self.right_pane.centerx + 5, 625)))
        self.screen.blit(*self._render_text(self.font_24, str(round(self._playback_time, 2)), midleft=(self.right_pane.centerx + 5, 650)))

    def _update_snap_buttons(self):
        for b in [self.btn_none, self.btn_16, self.btn_8, self.btn_4, self.btn_2]:
            if b.text.lower() == self.selected_snap.lower():
                b.color = (30, 30, 30)
                b.hover_color = (30, 30, 30)
            else:
                b.color = self.pane_color
                b.hover_color = (100, 100, 100)

    def _update_note_speed(self, value : int):
        if 0 < value < 11:
            self.note_speed = value
        self.pixels_per_beat = (self.playback_line.rect.centery + 70) / (APPROACH_TIME[str(self.note_speed)] * self.chartFile["bpm"] / 60)

    def _init_ui(self):

        self.ui_text = [
            #note
            self._render_text(self.font_32, "Note", center=(self.right_pane.centerx, 150)),
            #song
            self._render_text(self.font_32, "Song", center=(self.left_pane.centerx, 50)),
            self._render_text(self.font_24, "Song Name:", midright=(self.left_pane.centerx - 5, 150)),
            self._render_text(self.font_24, "bpm:", midright=(self.left_pane.centerx - 5, 200)),
            self._render_text(self.font_24, "Beats:", midright=(self.left_pane.centerx - 5, 250)),
            self._render_text(self.font_24, "Audio:", midright=(self.left_pane.centerx - 5, 300)),

            #song sect 2
            self._render_text(self.font_24, "Difficulty", center=(self.left_pane.centerx, 400)),
            self._render_text(self.font_24, "Snap", center=(self.left_pane.centerx, 500)),
            self._render_text(self.font_24, "Note Speed: ", midright=(self.left_pane.centerx - 5, 600)),

            #File
            self._render_text(self.font_32, "File", center=(self.left_pane.centerx, 700)),

            #Cursor
            self._render_text(self.font_32, "Cursor", center=(self.right_pane.centerx, 50)),
            self._render_text(self.font_24, "Beat:", midright=(self.right_pane.centerx - 5, 75)),
            self._render_text(self.font_24, "Time:", midright=(self.right_pane.centerx - 5, 100)),

            #Playback line
            self._render_text(self.font_32, "Playback Line", center=(self.right_pane.centerx, 600)),
            self._render_text(self.font_24, "Beat:", midright=(self.right_pane.centerx - 5, 625)),
            self._render_text(self.font_24, "Time:", midright=(self.right_pane.centerx - 5, 650)),
        ]

        self.note_editor_ui = [
                self._render_text(self.font_24, "Beat:", midright=(self.right_pane.centerx - 5, 200)),
                self._render_text(self.font_24, "Lane:", midright=(self.right_pane.centerx - 5, 250)),
                self._render_text(self.font_24, "Length:", midright=(self.right_pane.centerx - 5, 300))
        ]

        self.no_note = self._render_text(self.font_24, "No note selected", center=(self.right_pane.centerx, 175))

        w = 70
        h = 40
        offset = w + 5
        center = self.left_pane.width // 2 - (w // 2)

        #playback
        self.btn_restart = Button(
            center - offset,
            75,
            w,
            h,
            "Restart",
            (150,150,150),
            (100,100,100),
            self.font_24
        )
        self.btn_play = Button(
            center,
            75,
            w,
            h,
            "Play",
            (150,150,150),
            (100,100,100),
            self.font_24
        )
        self.btn_end = Button(
            center + offset,
            75,
            w,
            h,
            "End",
            (150,150,150),
            (100,100,100),
            self.font_24
        )

        #song
        self.btn_name = Button(
            self.left_pane.width // 2 + 5,
            150 - h // 2,
            100,
            h,
            self.chartFile["display_name"],
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_bpm = Button(
            self.left_pane.width // 2 + 5,
            200 - h // 2,
            100,
            h,
            str(self.chartFile["bpm"]),
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_beats = Button(
            self.left_pane.width // 2 + 5,
            250 - h // 2,
            100,
            h,
            str(self.chartFile["beats"]),
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_audio = Button(
            self.left_pane.width // 2 + 5,
            300 - h // 2,
            100,
            h,
            self.chartFile["audio"] or "Select Audio",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_speed = Button(
            self.left_pane.width // 2 + 5,
            600 - h // 2,
            100,
            h,
            str(self.note_speed),
            self.pane_color,
            (100,100,100),
            self.font_24
        )

        #difficulty
        self.btn_easy = Button(
            center - offset,
            425,
            75,
            h,
            "Easy",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_normal = Button(
            center,
            425,
            75,
            h,
            "Normal",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_hard = Button(
            center + offset,
            425,
            75,
            h,
            "Hard",
            self.pane_color,
            (100,100,100),
            self.font_24
        )

        #snap (none, 1/16, 1/8, 1/4, 1/2)
        self.btn_none = Button(
            self.left_pane.width // 2 - 114,
            525,
            45,
            h,
            "None",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_16 = Button(
            self.left_pane.width // 2 - 68,
            525,
            45,
            h,
            "1/16",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_8 = Button(
            self.left_pane.width // 2 - 22,
            525,
            45,
            h,
            "1/8",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_4 = Button(
            self.left_pane.width // 2 + 24,
            525,
            45,
            h,
            "1/4",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_2 = Button(
            self.left_pane.width // 2 + 70,
            525,
            45,
            h,
            "1/2",
            self.pane_color,
            (100,100,100),
            self.font_24
        )

        #File
        self.btn_save = Button(
            self.left_pane.width // 2 - 95,
            725,
            75,
            h,
            "Save",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_exit = Button(
            self.left_pane.width // 2 + 20,
            725,
            75,
            h,
            "Exit",
            self.pane_color,
            (100,100,100),
            self.font_24
        )

        #Note
        self.btn_note_beat = Button(
            self.right_pane.x + self.right_pane.width // 2 + 5,
            200 - h // 2,
            100,
            h,
            "placeholder",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_note_lane = Button(
            self.right_pane.x + self.right_pane.width // 2 + 5,
            250 - h // 2,
            100,
            h,
            "placeholder",
            self.pane_color,
            (100,100,100),
            self.font_24
        )
        self.btn_note_length = Button(
            self.right_pane.x + self.right_pane.width // 2 + 5,
            300 - h // 2,
            100,
            h,
            "placeholder",
            self.pane_color,
            (100,100,100),
            self.font_24
        )

        self.note_buttons = [self.btn_note_beat, self.btn_note_lane, self.btn_note_length]


        self.buttons : list[Button] = [
            self.btn_end,
            self.btn_play,
            self.btn_restart,
            self.btn_name,
            self.btn_bpm,
            self.btn_beats,
            self.btn_audio,
            self.btn_easy,
            self.btn_normal,
            self.btn_hard,
            self.btn_none,
            self.btn_8,
            self.btn_16,
            self.btn_4,
            self.btn_2,
            self.btn_save,
            self.btn_exit,
            self.btn_speed
        ]
        
        self._update_difficulty_buttons()
        self._update_snap_buttons()
        self._update_note_buttons()

    def _set_notes(self, difficulty: str) -> bool:
        chart_notes = get_chart_notes(self.chartFile, difficulty)
        if chart_notes is None: return False
        self.notes: pygame.sprite.Group = pygame.sprite.Group()
        for note_data in chart_notes:
            lane = note_data["lane"]
            beat = note_data["beat"]
            length = note_data["length"]
            note = Note(lane, beat, length, self.chartFile["bpm"], self.screen, self.note_speed, self.playback_line.rect.centery)
            self.notes.add(note)
        return True

    def _update_notes(self):
        for note in self.notes:
            if isinstance(note, Note):
                note.update_pos(self._playback_time)

    def _get_cursor_beat(self):
        beat = self._playback_beat + (self.playback_line.rect.centery - pygame.mouse.get_pos()[1]) / self.pixels_per_beat

        snap = self.snap()
        if snap:
            beat = round(beat / snap) * snap

        return round(beat, 6)

    def _get_cursor_time(self) -> float:
        return beat_to_seconds(self._get_cursor_beat(), self.chartFile["bpm"])

    

    def _add_note(self, beat : float, lane: int):
        if beat < 1: return
        for n in self.notes:
            if isinstance(n, Note):
                if n.beat == beat and n.lane == lane:
                    return
        note = Note(lane, beat, 0, self.chartFile["bpm"], self.screen, self.note_speed, self.playback_line.rect.centery)
        self.notes.add(note)

    def _delete_note(self, note : Note):
        for n in self.notes:
            if isinstance(note, Note):
                if n.beat == note.beat and n.lane == note.lane:
                    self.notes.remove(n)
        if note is not None:
            del note

    def _render_cursor_pos(self):
        self.screen.blit(*self._render_text(self.font_24, str(round(self._get_cursor_beat(), 4)), midleft=(self.right_pane.centerx + 5, 75)))
        self.screen.blit(*self._render_text(self.font_24, str(round(self._get_cursor_time(), 4)), midleft=(self.right_pane.centerx + 5, 100)))

    def _beat_to_pos(self, beat : float) -> float:
        return self.playback_line.rect.centery - (beat - self._playback_beat) * self.pixels_per_beat

    def _render_measure_lines(self):
        next_measure = math.trunc(self._playback_beat) + 1
        while self._beat_to_pos(next_measure) > 0:
            pos = int(self._beat_to_pos(next_measure))
            pygame.draw.rect(self.screen, (90, 90, 90), pygame.Rect(self.timeline_pane.x, pos - 2, self.timeline_pane.width, 4))
            next_measure += 1

    def _render_note_editor(self):
        if (self.note_selected is not None):
            for t in self.note_editor_ui:
                self.screen.blit(*t)
            for b in self.note_buttons:
                b.draw(self.screen)
        else:
            self.screen.blit(*self.no_note)
    
    def _draw_notes(self):
        for note in self.notes:
            if isinstance(note, Note):
                if -100 < note.world_position < self.screen.get_height() + 100:
                    self.screen.blit(note.image, note.rect)

    def _draw(self):
        

        pygame.draw.rect(self.screen, self.pane_color, self.left_pane)
        pygame.draw.rect(self.screen, self.pane_color, self.right_pane)

        for b in self.buttons:
            b.draw(self.screen)
        for t in self.ui_text:
            self.screen.blit(*t)
        self._render_note_editor()


        pygame.draw.rect(self.screen, self.lane_color1, self.lanes[0])
        pygame.draw.rect(self.screen, self.lane_color2, self.lanes[1])
        pygame.draw.rect(self.screen, self.lane_color1, self.lanes[2])
        pygame.draw.rect(self.screen, self.lane_color2, self.lanes[3])

        self.screen.blit(self.playback_line.image, self.playback_line.rect)
        self._render_playback_text()
        self._render_cursor_pos()
        self._render_measure_lines()
        self._update_notes()
        self._draw_notes()

        pygame.display.flip()

    def _update_difficulty_buttons(self):
        for b in [self.btn_easy, self.btn_normal, self.btn_hard]:
            if b.text.lower() == self.selected_difficulty.lower():
                b.color = (30, 30, 30)
                b.hover_color = (30, 30, 30)
            else:
                b.color = self.pane_color
                b.hover_color = (100, 100, 100)

    def _reset_locals(self):
        self._update_playback_beat(1)
        self.note_selected : Note | None = None

        self.current_chart = self.chartFile["charts"][self.selected_difficulty]

    def _change_difficulty(self, difficulty : str):
        if self.chartFile["charts"].get(difficulty) is None:
            self.chartFile["charts"][difficulty] = []
        self.selected_difficulty = difficulty
        self._reset_locals()
        self._set_notes(self.selected_difficulty)

    
    def _update_note_buttons(self):
        if self.note_selected is not None:
            self.btn_note_lane.text = str(self.note_selected.lane + 1)
            self.btn_note_length.text = str(self.note_selected.length)
            self.btn_note_beat.text = str(round(self.note_selected.beat, 6))

    def _exit(self):
        self.running = False
        pygame.mixer.music.stop()

    def _text_input(self, btn : Button, condition : Callable[[str], bool], clear : bool = False, strip : bool = False) -> str:
        before_text = btn.text
        before_color = btn.color
        before_hover = btn.hover_color
        btn.color = (150, 150, 150)
        btn.hover_color = (150, 150, 150)

        if clear: btn.text = ""

        going = True
        while going:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    going = False
                    self.running = False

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
                    if strip:
                        stripped = btn.text.lstrip("0")
                        if btn.text != stripped:
                            if stripped == "":
                                btn.text = "0"
                            else:
                                btn.text = stripped
            self.play_step()
            self._draw()

        if not condition(btn.text):
            btn.text = before_text
        btn.color = before_color
        btn.hover_color = before_hover
        return btn.text 
            
    def _is_pos_float(self, s : str) -> bool:
        try:
            n = float(s)
            return n >= 0
        except ValueError:
            return False

    def _is_pos_int(self, s : str) -> bool:
        try:
            n = int(s)
            return n >= 0
        except ValueError:
            return False

    def play_step(self):
        if self.playing:
            self.play_timer : float = perf_counter() - self.playback_start
            self._update_playback_time(self.play_timer)

    def _handle_event(self, event):
        #song
        if self.btn_restart.is_clicked(event):
            self._update_playback_beat(1)
        elif self.btn_play.is_clicked(event):
            if self.playing:
                self.playing = False
                pygame.mixer.music.stop()
                self.btn_play.color = (150, 150, 150)
                self.btn_play.hover_color = (100, 100, 100)
            elif self.audio is not None:
                pygame.mixer.music.play()
                pygame.mixer.music.set_pos(self._playback_time)
                self.playback_start = perf_counter() - self._playback_time
                self.playing = True
                self.btn_play.color = (30, 30, 30)
                self.btn_play.hover_color = (30, 30, 30)
                self.note_selected = None
        elif self.btn_end.is_clicked(event):
            #playback position moves to the farthest note
            if len(self.notes) > 0:
                self._update_playback_beat(max(self.notes, key=lambda n: n.beat).beat)
            else:
                self._update_playback_beat(1)
                
        elif self.btn_name.is_clicked(event):
            self.chartFile["display_name"] = self._text_input(self.btn_name, lambda s: len(s) > 0)
        elif self.btn_bpm.is_clicked(event):
            self.chartFile["bpm"] = float(self._text_input(self.btn_bpm, lambda s: self._is_pos_float(s) and float(s) > 0, True, True))
            for note in self.notes:
                if isinstance(note, Note):
                    note._set_bpm(self.chartFile["bpm"])
            self._update_note_speed(self.note_speed)
            self._update_playback_time(self._playback_time)
        elif self.btn_beats.is_clicked(event):
            self.chartFile["beats"] = int(self._text_input(self.btn_beats, lambda s: self._is_pos_int(s), True, True))
        elif self.btn_audio.is_clicked(event) and not self.playing:
            download_path = Path.home() / "Downloads"
            if not download_path.exists():
                download_path = Path('/')
            input_file = filedialog.askopenfilename(initialdir=download_path, title="Select Song File", filetypes=(("mp3 files", "*.mp3"),))
            if input_file:
                dst = SONGS_DIR / Path(input_file).name
                i = 1
                ndst = dst
                while ndst.exists():
                    ndst = dst.with_stem(f"{dst.stem}_{i}")
                    i += 1
                self.audio = Path(shutil.copy(input_file, ndst))
                self.chartFile["audio"] = self.audio.name
                self.btn_audio.text = self.audio.name
                pygame.mixer.music.load(self.audio, "mp3")
        elif self.btn_speed.is_clicked(event):
            self.note_speed = int(self._text_input(self.btn_speed, lambda s: self._is_pos_int(s) and 0 < int(s) < 11, True, True))
            self._update_note_speed(self.note_speed)
            for note in self.notes:
                if isinstance(note, Note):
                    note._set_speed(self.note_speed)
        
        #snap
        if self.btn_none.is_clicked(event):
            self.selected_snap = "None"
            self._update_snap_buttons()
        elif self.btn_16.is_clicked(event):
            self.selected_snap = "1/16"
            self._update_snap_buttons()
        elif self.btn_8.is_clicked(event):
            self.selected_snap = "1/8"
            self._update_snap_buttons()
        elif self.btn_4.is_clicked(event):
            self.selected_snap = "1/4"
            self._update_snap_buttons()
        elif self.btn_2.is_clicked(event):
            self.selected_snap = "1/2"
            self._update_snap_buttons()

        #file
        elif self.btn_save.is_clicked(event):
            self._update_chart()
            save_chart_file(self.chartFile)
        elif self.btn_exit.is_clicked(event):
            
            self.running = False

        #Note
        if self.note_selected is not None and not self.playing:
            if self.btn_note_beat.is_clicked(event):
                beat = float(self._text_input(self.btn_note_beat, lambda s: self._is_pos_float(s) and float(s) >= 1, True, True))
                match = False
                for note in self.notes:
                    if (note.beat, note.lane) == (beat, self.note_selected.lane):
                        match = True
                self.note_selected._set_beat(beat if not match else self.note_selected.beat)
            elif self.btn_note_length.is_clicked(event):
                self.note_selected.length = float(self._text_input(self.btn_note_length, lambda s: self._is_pos_float(s), True, True))
            elif self.btn_note_lane.is_clicked(event):
                lane = int(self._text_input(self.btn_note_lane, lambda s: self._is_pos_int(s) and 0 < int(s) < 5, True, True)) - 1
                for note in self.notes:
                    if (note.beat, note.lane) == (self.note_selected.beat, lane):
                        self.btn_note_lane.text = str(self.note_selected.lane)
                    else:
                        self.note_selected.lane = lane

        if event.type == pygame.MOUSEWHEEL and not self.playing:
            scroll = self.scroll_speed
            if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                scroll = 1
            self._update_playback_beat(self._playback_beat + event.y * scroll, "1/4")
            self._render_playback_text()

        #difficulty
        if not self.playing:
            if self.btn_easy.is_clicked(event):
                self._update_chart()
                self._change_difficulty("easy")
                self._update_difficulty_buttons()
            elif self.btn_normal.is_clicked(event):
                self._update_chart()
                self._change_difficulty("normal")
                self._update_difficulty_buttons()
            elif self.btn_hard.is_clicked(event):
                self._update_chart()
                self._change_difficulty("hard")
                self._update_difficulty_buttons()

        if event.type == pygame.MOUSEBUTTONDOWN and not self.playing:
            m_pos = pygame.mouse.get_pos()
            if event.button == 1:
                empty = True
                for button in self.buttons + self.note_buttons:
                    if pygame.Rect.collidepoint(button.rect, m_pos):
                        empty = False
                if self.timeline_pane.collidepoint(m_pos):
                    target = None
                    for note in self.notes:
                        if isinstance(note, Note):
                            if pygame.Rect.collidepoint(note.rect, m_pos):
                                target = note
                                self.note_selected = note
                                self._update_note_buttons()
                                break

                    if target is None:
                        for lane in self.lanes:
                            if pygame.Rect.collidepoint(lane, m_pos):
                                target = lane
                                self._add_note(self._get_cursor_beat(), self.lanes.index(lane))
                                break
                elif empty:
                    self.note_selected = None
            elif event.button == 3:
                for note in self.notes:
                        if isinstance(note, Note):
                            if pygame.Rect.collidepoint(note.rect, m_pos):
                                self.note_selected = None
                                self._update_note_buttons()
                                self._delete_note(note)
                                break

    def edit(self, name: str, filename : str) -> bool:
        out : ChartFile | None = get_chart_data(filename)
        if out is None:
            out = ChartFile(
            filename=filename,
            display_name=name,
            audio=None,
            bpm=120,
            beats=4,
            charts={}
        )
        self.chartFile = out
        clock = pygame.time.Clock()

        if self.chartFile["charts"]:
            self._change_difficulty(next(iter(self.chartFile["charts"])))
        else:
            self._change_difficulty("easy")

        if self.chartFile["audio"] is None:
            self.audio = None
        else:
            self.audio = find_song(self.chartFile["audio"])

        if self.audio is not None:
            pygame.mixer.music.load(self.audio, "mp3")
        self._update_note_speed(self.note_speed)
        self._init_ui()

        
        self.running = True
        self.play_timer : float = 0
        self.playback_start : float = 0
        while self.running:
            
            self.play_step()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.running = False

                self._handle_event(event)

            self._draw()
            clock.tick(60)

        return True

if __name__ == "__main__":
    pygame.init()
    width = 1200
    height = 900
    screen = pygame.display.set_mode((width, height))
    pygame.display.set_caption("Rhythm Game")
    
    e = Editor(screen)
    e.edit("TESTING", "SRGS3")