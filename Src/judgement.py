"""Visual judgement line for note hit detection."""
# pylint: disable=no-member
import pygame


class JudgementLine(pygame.sprite.Sprite):
    """A horizontal line that represents the note-hit point."""

    def __init__(
        self,
        color: tuple[int, int, int],
        width: int,
        height: int,
        x: int,
        y: int,
    ):
        """Initialize the judgement line sprite."""
        super().__init__()
        self.__image = pygame.Surface([width, height])
        self.__image.fill(color)
        self.__rect = self.__image.get_rect()
        self.__rect.center = (x, y)

    @property
    def image(self):
        """Return the judgement line image."""
        return self.__image

    @property
    def rect(self):
        """Return the judgement line rectangle."""
        return self.__rect

    @property
    def y(self):
        """Returns the y value of the judgement line"""
        return self.__rect.centery
