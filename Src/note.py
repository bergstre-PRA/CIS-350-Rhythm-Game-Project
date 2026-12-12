"""Note sprite used for rhythm gameplay."""
# pylint: disable=no-member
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

    def __set_speed(self, speed: int):
        if 0 < speed < 11:
            self._approach_time = APPROACH_TIME[str(speed)]
        else:
            self._approach_time = APPROACH_TIME["5"]
        distance = self._judgement_line_y - self.SPAWN_Y
        self._speed: float = distance / self._approach_time

    def __set_bpm(self, bpm: float):
        self._bpm = bpm
        self._hit_time = beat_to_seconds(self._beat, bpm)

    def __set_beat(self, beat: float):
        self._beat = beat
        self._hit_time = beat_to_seconds(beat, self._bpm)

    def __init__(
        self, lane: int, beat: float, length: float, bpm: float,
        screen: pygame.Surface, speed: int = 5, judgement_line_y=810
    ):
        """Initialize a note at its spawn location."""
        super().__init__()

        self._lane_locations = [
            330,
            510,
            690,
            880,
        ]
        self._judgement_line_y = judgement_line_y
        self._screen = screen

        self._bpm = bpm
        self._image = NOTE_RESIZED
        self._length = length
        self._lane = lane
        self._hit_time = beat_to_seconds(beat, bpm)
        self._active = False
        self._beat = beat
        self.__set_speed(speed)

        self._start_pos: tuple[int, int] = (
            self._lane_locations[lane],
            self.SPAWN_Y,
        )
        self._world_position: float = self._start_pos[1]

        self._rect = self._image.get_rect()
        self._rect.center = self._start_pos

    @property
    def bpm(self):
        """Return the song BPM."""
        return self._bpm

    @bpm.setter
    def bpm(self, value: float):
        self.__set_bpm(value)

    @property
    def beat(self):
        """Return the note beat."""
        return self._beat

    @beat.setter
    def beat(self, value: float):
        self.__set_beat(value)

    @property
    def speed(self):
        """Return the note speed."""
        return self._speed

    @speed.setter
    def speed(self, value: int):
        self.__set_speed(value)

    @property
    def length(self):
        """Return the note length."""
        return self._length

    @length.setter
    def length(self, value: float):
        self._length = value

    @property
    def lane(self):
        """Return the note lane."""
        return self._lane

    @lane.setter
    def lane(self, value: int):
        self._lane = value

    @property
    def active(self):
        """Return whether the note is active."""
        return self._active

    @active.setter
    def active(self, value: bool):
        self._active = value

    @property
    def hit_time(self):
        """Return the note hit time."""
        return self._hit_time

    @property
    def world_position(self):
        """Return the note's current world position."""
        return self._world_position

    @property
    def start_pos(self):
        """Return the note's starting position."""
        return self._start_pos

    @property
    def image(self):
        """Return the note image."""
        return self._image

    @property
    def rect(self):
        """Return the note sprite rectangle."""
        return self._rect

    def __get_new_position(self, current_time: float) -> int:
        """Return the note's y-position for a given time."""
        current_beat = seconds_to_beat(current_time, self._bpm)
        pixels_per_beat = self._speed * 60 / self._bpm
        self._world_position = (
            self._judgement_line_y
            + (current_beat - self._beat) * pixels_per_beat
            )
        return int(self._world_position)

    def update_pos(self, current_time: float):
        """Move the note to its current visual position."""
        pos = self.__get_new_position(current_time)
        self._rect.center = (self._lane_locations[self._lane], pos)

    def draw(self):
        """Draw the note if it is active."""
        if not self._active:
            return

        self._screen.blit(self._image, self._rect)
