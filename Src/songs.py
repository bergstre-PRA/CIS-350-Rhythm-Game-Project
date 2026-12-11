"""Song playback and note logic."""

import time

import pygame

from button import Button
from charts import find_song, get_chart_notes, get_chart_data
from judgement import JudgementLine
from note import Note
from scoring import Score, get_accuracy
from hud import ScoreHUD

class Song:
    """Manage gameplay for a single song track."""

    offset = 0
    clock = pygame.time.Clock()

    def _get_current_time(self):
        """Return the elapsed time in seconds since the song started."""
        return time.perf_counter() - self.start_time

    def _init_notes(self, song: str, difficulty: str, speed : int = 5) -> bool:
        """Populate note data for the selected chart and difficulty."""
        if self.chart_file is None: return False
        self.chart_notes = get_chart_notes(self.chart_file, difficulty)
        self.notes: pygame.sprite.Group = pygame.sprite.Group()
        self.active_notes: pygame.sprite.Group = pygame.sprite.Group()
        if self.chart_notes is None:
            return False
        for note_data in self.chart_notes:
            lane = note_data["lane"]
            beat = note_data["beat"]
            length = note_data["length"]
            note = Note(lane, beat, length, self.bpm, self.screen, speed, self.judgement_line.rect.centery)
            self.notes.add(note)
        return True

    def __init__(
        self,
        screen: pygame.Surface,
        song: str = "SRGS1",
        difficulty: str = "easy",
        note_speed : int = 5,
        volume : float = 0.5,
        offset : float = 0
    ):
        """Set up a song and judgement line."""
        self.start_time = 0
        self.screen = screen
        self.screen_height = self.screen.get_height()
        self.screen_width = self.screen.get_width()

        self.song = None
        self.chart_notes = None
        self.chart_file = get_chart_data(song)
        if self.chart_file is None:
            return
        if self.chart_file["audio"] is not None:
            self.song = find_song(self.chart_file["audio"])
        self.difficulty = difficulty
        self.bpm = self.chart_file["bpm"]
        self.song_length = 0
        self.judgement_line: JudgementLine = JudgementLine(
                    (255, 255, 255),
                    self.screen_width,
                    10,
                    self.screen_width // 2,
                    int(self.screen_height * 0.8),
                )
        if not self._init_notes(song, difficulty, note_speed):
            return
        self.score = Score()
        self.hud = ScoreHUD(self.screen)
        self.active_notes: pygame.sprite.Group = pygame.sprite.Group()
        self.offset = offset
        self.volume = volume
        
        self.paused = False
        self.stopped = False  # True if the player quits from the pause menu
        self.channel: pygame.mixer.Channel | None = None

        font = pygame.font.Font(None, 36)
        self.font_pause_title = pygame.font.Font(None, 64)
        self.btn_resume = Button(
            450, 300, 300, 80, "Resume",
            (46, 139, 87), (60, 179, 113), font,
        )
        self.btn_quit_song = Button(
            450, 410, 300, 80, "Quit to Menu",
            (178, 34, 34), (205, 92, 92), font,
        )

    def _check_input(self):
        """Handle keyboard input for note hits."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                pygame.quit()
            
            if event.type == pygame.KEYDOWN:
                lane: int
                match event.key:
                    case pygame.K_ESCAPE:
                        self.paused = True
                        lane = -1
                    case pygame.K_d:
                        lane = 0
                    case pygame.K_f:
                        lane = 1
                    case pygame.K_j:
                        lane = 2
                    case pygame.K_k:
                        lane = 3
                    case _:
                        lane = -1
                if lane != -1:
                    lowest_note = None
                    highest_y = -1
                    for note in self.active_notes:
                        if (
                            isinstance(note, Note)
                            and get_accuracy(note, self.current_time) != "miss"
                            and lane == note.lane
                        ):
                            if note.rect.y > highest_y:
                                lowest_note = note
                                highest_y = note.rect.y

                    if lowest_note is not None:
                        self.score.score_hit(
                            lowest_note, self.current_time
                            )
                        lowest_note.active = False
                        self.notes.remove(lowest_note)
                        self.active_notes.remove(lowest_note)
                        del lowest_note

    def _pause(self):
        """Freeze the song and show the pause menu until resumed or quit."""
        pause_started = time.perf_counter()
        if self.channel is not None:
            self.channel.pause()

        self.draw()  # render the current frame once
        background = self.screen.copy()
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))

        while self.paused:
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.paused = False
                elif self.btn_resume.is_clicked(event):
                    self.paused = False
                elif self.btn_quit_song.is_clicked(event):
                    self.stopped = True
                    self.paused = False

            self.screen.blit(background, (0, 0))
            self.screen.blit(overlay, (0, 0))
            title = self.font_pause_title.render("PAUSED", True, (255, 255, 255))
            self.screen.blit(
                title, title.get_rect(center=(self.screen_width // 2, 200))
            )
            self.btn_resume.draw(self.screen)
            self.btn_quit_song.draw(self.screen)
            pygame.display.flip()
            self.clock.tick(60)

        self.start_time += time.perf_counter() - pause_started
        if self.channel is not None and not self.stopped:
            self.channel.unpause()

    def check_miss(self):
        """Miss notes that passed the judgement line without a hit."""
        missed = []
        for note in self.active_notes:
            if isinstance(note, Note):
                if note.rect.centery >= self.judgement_line.rect.centery and get_accuracy(note, self.current_time) == "miss":
                    self.score.add_hit("miss")
                    note.active = False
                    missed.append(note)
        for note in missed:
            self.active_notes.remove(note)
            self.notes.remove(note)

    def draw(self):
        """Draw gameplay screen."""
        self.screen.fill((30, 30, 30))
        self.screen.blit(self.judgement_line.image, self.judgement_line.rect)
        self.active_notes.draw(self.screen)
        self.hud.draw(self.score)
        pygame.display.flip()

    def check_active_notes(self):
        """Activate notes whose spawn time has passed."""
        self.active_notes.empty()
        for note in self.notes:
            if isinstance(note, Note):
                if note.world_position >= note.start_pos[1]:
                    note.active = True
                    self.active_notes.add(note)
                else:
                    note.active = False

    def update_notes(self):
        """Update each note position."""
        for note in self.notes:
            if isinstance(note, Note):
                note.update_pos(self.current_time)
        self.check_active_notes()

    def play(self):
        """Play the selected song until it ends."""
        if self.song is None or self.chart_notes is None:
            return
        song_sound: pygame.mixer.Sound = pygame.mixer.Sound(self.song)
        self.song_length = song_sound.get_length()
        self.channel = song_sound.play()
        self.channel.set_volume(self.volume)
        self.start_time = time.perf_counter()
        self.current_time = 0

        self.running = True

        while self.running and (self.current_time + self.offset) < self.song_length:
            self.current_time = self._get_current_time()
            self.update_notes()
            self._check_input()
            if self.paused:
                self._pause()
                if self.stopped:
                    break
                continue
            self.check_miss()
            self.draw()
            self.clock.tick(60)
