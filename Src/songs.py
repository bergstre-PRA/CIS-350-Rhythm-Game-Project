"""Song playback and note logic."""
# pylint: disable=no-member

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

    __offset = 0
    __clock = pygame.time.Clock()

    def __get_current_time(self):
        """Return the elapsed time in seconds since the song started."""
        return time.perf_counter() - self.__start_time

    def __init_notes(
        self,
        song: str,
        difficulty: str,
        speed: int = 5,
    ) -> bool:
        """Populate note data for the selected chart and difficulty."""
        if self.__chart_file is None:
            return False
        self.__chart_notes = get_chart_notes(self.__chart_file, difficulty)
        self.__notes: pygame.sprite.Group = pygame.sprite.Group()
        self.__active_notes: pygame.sprite.Group = pygame.sprite.Group()
        if self.__chart_notes is None:
            return False
        for note_data in self.__chart_notes:
            lane = note_data["lane"]
            beat = note_data["beat"]
            length = note_data["length"]
            note = Note(
                lane, beat, length, self.__bpm, self.__screen,
                speed, self.__judgement_line.y
                )
            self.__notes.add(note)
        return True

    def __init__(
        self,
        screen: pygame.Surface,
        song: str = "SRGS1",
        difficulty: str = "easy",
        note_speed: int = 5,
        volume: float = 0.5,
        offset: float = 0,
    ):
        """Set up a song and judgement line."""
        self.__start_time = 0
        self.__screen = screen
        self.__screen_height = self.__screen.get_height()
        self.__screen_width = self.__screen.get_width()

        self.__song = None
        self.__chart_notes = None
        self.__chart_file = get_chart_data(song)
        if self.__chart_file is None:
            return
        if self.__chart_file["audio"] is not None:
            self.__song = find_song(self.__chart_file["audio"])
        self.__bpm = self.__chart_file["bpm"]
        self.__song_length = 0
        self.__judgement_line: JudgementLine = JudgementLine(
                    (255, 255, 255),
                    self.__screen_width,
                    10,
                    self.__screen_width // 2,
                    int(self.__screen_height * 0.8),
                )
        if not self.__init_notes(song, difficulty, note_speed):
            return
        self.__score = Score()
        self.__hud = ScoreHUD(self.__screen)
        self.__active_notes: pygame.sprite.Group = pygame.sprite.Group()
        self.__offset = offset
        self.__volume = volume

        self.__paused = False
        self.__stopped = False  # True if the player quits from the pause menu
        self.__channel: pygame.mixer.Channel | None = None

        font = pygame.font.Font(None, 36)
        self.__font_pause_title = pygame.font.Font(None, 64)
        self.__btn_resume = Button(
            pygame.Rect(450, 300, 300, 80), "Resume",
            (46, 139, 87), (60, 179, 113), font,
        )
        self.__btn_quit_song = Button(
            pygame.Rect(450, 410, 300, 80), "Quit to Menu",
            (178, 34, 34), (205, 92, 92), font,
        )

    @property
    def song(self):
        """Return the loaded song path."""
        return self.__song

    @property
    def chart_notes(self):
        """Return the loaded chart notes."""
        return self.__chart_notes

    @property
    def stopped(self):
        """Return whether playback was stopped from the pause menu."""
        return self.__stopped

    @property
    def score(self):
        """Return the score tracker."""
        return self.__score

    def __check_input(self):
        """Handle keyboard input for note hits."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.__running = False
                pygame.quit()

            if event.type == pygame.KEYDOWN:
                lane: int
                match event.key:
                    case pygame.K_ESCAPE:
                        self.__paused = True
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
                    for note in self.__active_notes:
                        if (
                            isinstance(note, Note)
                            and get_accuracy(
                                note,
                                self.__current_time,
                            ) != "miss"
                            and lane == note.lane
                        ):
                            if note.rect.y > highest_y:
                                lowest_note = note
                                highest_y = note.rect.y

                    if lowest_note is not None:
                        self.__score.score_hit(
                            lowest_note, self.__current_time
                            )
                        lowest_note.active = False
                        self.__notes.remove(lowest_note)
                        self.__active_notes.remove(lowest_note)
                        del lowest_note

    def __pause(self):
        """Freeze the song and show the pause menu until resumed or quit."""
        pause_started = time.perf_counter()
        if self.__channel is not None:
            self.__channel.pause()

        self.draw()  # render the current frame once
        background = self.__screen.copy()
        overlay = pygame.Surface(self.__screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))

        while self.__paused:
            for event in pygame.event.get():
                if (
                    event.type == pygame.KEYDOWN
                    and event.key == pygame.K_ESCAPE
                ):
                    self.__paused = False
                elif self.__btn_resume.is_clicked(event):
                    self.__paused = False
                elif self.__btn_quit_song.is_clicked(event):
                    self.__stopped = True
                    self.__paused = False

            self.__screen.blit(background, (0, 0))
            self.__screen.blit(overlay, (0, 0))
            title = self.__font_pause_title.render(
                "PAUSED",
                True,
                (255, 255, 255),
            )
            self.__screen.blit(
                title, title.get_rect(center=(self.__screen_width // 2, 200))
            )
            self.__btn_resume.draw(self.__screen)
            self.__btn_quit_song.draw(self.__screen)
            pygame.display.flip()
            self.__clock.tick(60)

        self.__start_time += time.perf_counter() - pause_started
        if self.__channel is not None and not self.__stopped:
            self.__channel.unpause()

    def check_miss(self):
        """Miss notes that passed the judgement line without a hit."""
        missed = []
        for note in self.__active_notes:
            if isinstance(note, Note):
                if (
                    note.rect.centery >= self.__judgement_line.rect.centery
                    and get_accuracy(note, self.__current_time) == "miss"
                ):
                    self.__score.add_hit("miss")
                    note.active = False
                    missed.append(note)
        for note in missed:
            self.__active_notes.remove(note)
            self.__notes.remove(note)

    def draw(self):
        """Draw gameplay screen."""
        self.__screen.fill((30, 30, 30))
        self.__screen.blit(
            self.__judgement_line.image,
            self.__judgement_line.rect,
        )
        self.__active_notes.draw(self.__screen)
        self.__hud.draw(self.__score)
        pygame.display.flip()

    def check_active_notes(self):
        """Activate notes whose spawn time has passed."""
        self.__active_notes.empty()
        for note in self.__notes:
            if isinstance(note, Note):
                if note.world_position >= note.start_pos[1]:
                    note.active = True
                    self.__active_notes.add(note)
                else:
                    note.active = False

    def update_notes(self):
        """Update each note position."""
        for note in self.__notes:
            if isinstance(note, Note):
                note.update_pos(self.__current_time)
        self.check_active_notes()

    def play(self):
        """Play the selected song until it ends."""
        if self.__song is None or self.__chart_notes is None:
            return
        song_sound: pygame.mixer.Sound = pygame.mixer.Sound(self.__song)
        self.__song_length = song_sound.get_length()
        self.__channel = song_sound.play()
        self.__channel.set_volume(self.__volume)
        self.__start_time = time.perf_counter()
        self.__current_time = 0

        self.__running = True

        while (
            self.__running
            and (self.__current_time + self.__offset) < self.__song_length
        ):
            self.__current_time = self.__get_current_time()
            self.update_notes()
            self.__check_input()
            if self.__paused:
                self.__pause()
                if self.__stopped:
                    break
                continue
            self.check_miss()
            self.draw()
            self.__clock.tick(60)
