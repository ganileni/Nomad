from abc import ABC, abstractmethod
from typing import Optional


class BaseGame(ABC):
    @abstractmethod
    def __init__(
        self,
    ):
        """Initialize the game."""
        pass

    @abstractmethod
    def save_game(self, filename: str):
        """Saves the current game state to the specified filename."""
        pass

    @classmethod
    @abstractmethod
    def load_game(cls, path: str, seed: Optional[int] = None):
        """
        Loads a game state from the specified path.
        Optionally, a seed can be provided if required by the game.
        Returns an instance of the game.
        """
        pass

    @abstractmethod
    def send_command(self, command_text: str):
        """
        Sends a command to the game.
        Returns the game's response to the command.
        """
        pass

    @abstractmethod
    def is_finished(self) -> bool:
        """Checks if the game has finished."""
        pass

    @abstractmethod
    def get_score(self) -> tuple[int, int]:
        """
        Gets the current score of the game.
        Returns a tuple (current_score, max_score).
        """
        pass

    @abstractmethod
    def get_status(self) -> dict:
        """
        Gets a comprehensive status of the game.
        Returns a dictionary containing game status information.
        """
        pass
