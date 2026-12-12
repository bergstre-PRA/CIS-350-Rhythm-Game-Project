"""Main entry point for the rhythm game."""

# pylint: disable=no-member

import sys

import pygame

from menu import Menu


class Game:
    """Core game loop and event handler."""

    def __init__(self, width=1200, height=900):
        """Initialize the display and menu."""
        pygame.init()
        self.__width = width
        self.__height = height
        self.__screen = pygame.display.set_mode((self.__width, self.__height))
        pygame.display.set_caption("Rhythm Game")

        self.__clock = pygame.time.Clock()
        self.__running = True

        self.__menu = Menu(self.__screen)

    def handle_events(self):
        """Process all queued pygame events."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.__running = False

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.__menu.current_state in (
                        self.__menu._SETTINGS,
                        self.__menu._PLAY_GAME,
                    ):
                        self.__menu.current_state = self.__menu._MAIN_MENU
                    else:
                        self.__running = False

            if self.__menu.handle_event(event):
                self.__running = False

    def draw(self):
        """Render the current screen."""
        self.__menu.draw()
        pygame.display.flip()

    def run(self):
        """Run the main game loop until the user quits."""
        while self.__running:
            self.handle_events()
            self.draw()
            self.__clock.tick(60)

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    game = Game()
    game.run()
