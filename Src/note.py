"""Note sprite used for rhythm gameplay."""

import pygame

from charts import ASSETS_DIR, beat_to_seconds, seconds_to_beat

pygame.init()
SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 900
SCREEN = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))

NOTE_IMAGE = pygame.image.load(
    ASSETS_DIR / "Sprites" / "circl.png"
    ).convert_alpha()
NOTE_RESIZED = pygame.transform.scale(NOTE_IMAGE, (100, 100))

APPROACH_TIME = {
    "1": 3.0,
    "2": 2.5,
    "3": 2.2,
    "4": 1.8,
    "5": 1.5,
    "6": 1.25,
    "7": 1.0,
    "8": 0.8,
    "9": 0.65,
    "10": 0.5,
}


class Note(pygame.sprite.Sprite):
    """A falling note that moves toward the judgement line."""
    SPAWN_Y = -70

    def _set_speed(self, speed : int):
        if (speed < 11 and speed > 0):
            self._approach_time = APPROACH_TIME[str(speed)]
        else:
            self._approach_time = APPROACH_TIME["5"]
        self.speed : float = (self.judgement_line_y - self.SPAWN_Y) / self._approach_time

    def _set_bpm(self, bpm : float):
        self.bpm = bpm
        self.hit_time = beat_to_seconds(self.beat, bpm)

    def _set_beat(self, beat : float):
        self.beat = beat
        self.hit_time = beat_to_seconds(beat, self.bpm)


    def __init__(
        self, lane: int, beat: float, length: float, bpm : float, screen: pygame.Surface, speed: int = 5, judgement_line_y = 810
    ):
        """Initialize a note at its spawn location."""
        super().__init__()
        

        self.lane_locations = [
            330,
            510,
            690,
            880,
        ]
        self.judgement_line_y = judgement_line_y
        self.screen = screen

        self.bpm = bpm
        self.image = NOTE_RESIZED
        self.length = length
        self.lane = lane
        self.hit_time = beat_to_seconds(beat, bpm)
        self.active = False
        self.beat = beat
        self._set_speed(speed)

        self.start_pos : tuple[int, int]= (self.lane_locations[lane], self.SPAWN_Y)
        self.end_pos = (self.lane_locations[lane], self.judgement_line_y)
        self.world_position : float = self.start_pos[1]

        self.rect = self.image.get_rect()
        self.rect.center = self.start_pos

    def _get_new_position(self, current_time: float) -> int:
        """Return the note's y-position for a given time."""
        current_beat = seconds_to_beat(current_time, self.bpm)
        pixels_per_beat = self.speed * 60 / self.bpm
        self.world_position = self.judgement_line_y + (current_beat - self.beat) * pixels_per_beat
        return int(self.world_position)

    def update_pos(self, current_time: float):
        """Move the note to its current visual position."""
        pos = self._get_new_position(current_time)
        self.rect.center = (self.lane_locations[self.lane], pos)

    def draw(self):
        """Draw the note if it is active."""
        if not self.active:
            return

        self.screen.blit(self.image, self.rect)
