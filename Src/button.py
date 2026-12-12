"""Button widget used by the game's menus."""

# pylint: disable=no-member
import pygame


class Button():
    """A clickable UI button."""

    def __init__(self, rect: pygame.Rect, text, color, hover_color, font):
        """Creates a button with the given parameters.

        x = the horizontal position of the button
        y = the vertical position of the button
        width = the horizontal size of the button
        height = the vertical size of the button
        text = the text that will be displayed on the button
        color = the color of the button when not hovered
        hover_color = the color of the button when hovered
        font = the font of the text
        """
        self._rect = rect
        self.__text: str = text
        self._color: tuple[int, int, int] = color
        self._hover_color: tuple[int, int, int] = hover_color
        self._font: pygame.font.Font = font

    @property
    def rect(self):
        """Return the button rectangle."""
        return self._rect

    @property
    def text(self):
        """Return the button text."""
        return self.__text

    @text.setter
    def text(self, value: str):
        self.__text = value

    @property
    def color(self):
        """Return the button color."""
        return self._color

    @color.setter
    def color(self, value: tuple[int, int, int]):
        self._color = value

    @property
    def hover_color(self):
        """Return the button hover color."""
        return self._hover_color

    @hover_color.setter
    def hover_color(self, value: tuple[int, int, int]):
        self._hover_color = value

    @property
    def font(self):
        """Return the button font."""
        return self._font

    def draw(self, surface):
        """Draws the button on the given surface.

        This function deals with drawing the button on the screen as well as
        determining the color based on cursor location

        surface = the surface to draw the button on
        """
        mouse_pos = pygame.mouse.get_pos()

        current_color = (
            self._hover_color if
            self._rect.collidepoint(mouse_pos)
            else self._color
        )

        pygame.draw.rect(surface, current_color, self._rect, border_radius=8)
        pygame.draw.rect(surface, (0, 0, 0), self._rect, 2, border_radius=8)

        text_surface = self._font.render(self.__text, True, (255, 255, 255))
        text_rect = text_surface.get_rect(center=self._rect.center)
        surface.blit(text_surface, text_rect)

    def is_clicked(self, event):
        """Return True when the button is clicked."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._rect.collidepoint(event.pos):
                return True
        return False
