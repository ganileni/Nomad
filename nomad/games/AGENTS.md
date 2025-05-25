# `nomad.games` Package: Technical Documentation

This document provides a detailed technical explanation of the classes and methods within the `nomad.games` package, intended for LLM agent understanding.

## 1. Overview

The `nomad.games` package is responsible for abstracting the interactions with various text-based adventure games. It provides a standardized interface that agents can use to control and query the game state, regardless of the specific game being played. This allows the core agent logic to remain game-agnostic.

## 2. Key Components

### 2.1. `BaseGame(ABC)`

*   **Purpose**: An abstract base class that defines the standard interface for all game implementations within the Nomad system.
*   **File**: `nomad/games/base.py`
*   **Key Abstract Methods**:
    *   `__init__(self)`:
        *   **Purpose**: To initialize a new game instance.
        *   **Implementation**: Subclasses must implement specific game setup logic here.
    *   `save_game(self, filename: str)`:
        *   **Purpose**: To save the current state of the game to a specified file.
        *   **Parameters**:
            *   `filename: str`: The path to the file where the game state should be saved.
        *   **Implementation**: Subclasses must implement the game-specific serialization logic.
    *   `load_game(cls, path: str, seed: Optional[int] = None)`:
        *   **Purpose**: A class method to load a game state from a specified file.
        *   **Parameters**:
            *   `path: str`: The path to the file from which to load the game state.
            *   `seed: Optional[int]`: An optional seed value, which might be required by some games for reproducibility when loading or starting.
        *   **Returns**: An instance of the game class (`BaseGame` or its subclass).
        *   **Implementation**: Subclasses must implement the game-specific deserialization and instantiation logic.
    *   `send_command(self, command_text: str)`:
        *   **Purpose**: To send a textual command to the game engine.
        *   **Parameters**:
            *   `command_text: str`: The command string to be processed by the game.
        *   **Returns**: A string representing the game's textual response to the command.
        *   **Implementation**: Subclasses must implement how commands are parsed and processed by the underlying game logic.
    *   `is_finished(self) -> bool`:
        *   **Purpose**: To check if the game has reached a terminal state (e.g., game over, victory).
        *   **Returns**: `True` if the game is finished, `False` otherwise.
        *   **Implementation**: Subclasses must implement the logic to determine game completion.
    *   `get_score(self) -> tuple[int, int]`:
        *   **Purpose**: To retrieve the current score of the game.
        *   **Returns**: A tuple `(current_score, max_score)`, where `current_score` is the player's current score and `max_score` is the maximum possible score in the game (if applicable).
        *   **Implementation**: Subclasses must implement score retrieval logic.
    *   `get_status(self) -> dict`:
        *   **Purpose**: To get a comprehensive dictionary containing various details about the current game status.
        *   **Returns**: A dictionary with game-specific status information (e.g., turns played, player health, inventory, location). The exact keys will depend on the game.
        *   **Implementation**: Subclasses must implement the logic to gather and structure this status information.

### 2.2. `ColossalCaveGame(BaseGame)`

*   **Purpose**: A concrete implementation of `BaseGame` for the "Colossal Cave Adventure" game. It wraps the `adventure` Python library to provide the game's functionality.
*   **File**: `nomad/games/colossal_cave.py`
*   **Dependencies**: `adventure` library.
*   **Key Attributes**:
    *   `seed: int`: The seed used for random number generation in the game, ensuring reproducibility.
    *   `game: adventure.game.Game`: An instance of the `Game` class from the `adventure` library.

*   **Implemented Methods**:
    *   `__init__(self, seed=42, game=None)`:
        *   Initializes the game. If a `game` object (an instance of `adventure.game.Game`) is provided, it uses that. Otherwise, it calls `_start_new_game()` with the given `seed`.
    *   `_start_new_game(self) -> str`:
        *   Creates a new `adventure.game.Game` instance using `self.seed`.
        *   Loads the adventure data using `adventure.load_advent_dat(self.game)`.
        *   Starts the game using `self.game.start()`.
        *   Returns the initial output from the game via `_get_output()`.
    *   `save_game(self, filename: str)`:
        *   Saves the game state by calling `self.game.t_suspend(None, f)` where `f` is a file object opened in binary write mode. The `adventure` library handles the actual serialization.
    *   `load_game(cls, seed: int, filename: str) -> ColossalCaveGame`:
        *   A class method. Creates a new `adventure.game.Game` instance.
        *   Opens the `filename` in binary read mode and calls `game.resume(f)` to load the state.
        *   Returns a new `ColossalCaveGame` instance initialized with the loaded game object.
    *   `send_command(self, command_text: str) -> str`:
        *   Clears any previous output using `_clear_output()`.
        *   Converts `command_text` to lowercase and extracts words (alphanumeric sequences).
        *   If words are found, sends them to the game engine via `self.game.do_command(words)`.
        *   Returns the current game output via `_get_output()`.
    *   `_get_output(self) -> str`:
        *   Retrieves the accumulated output from `self.game.output` and strips leading/trailing whitespace.
    *   `_clear_output(self) -> None`:
        *   Resets `self.game.output` to an empty string.
    *   `is_finished(self) -> bool`:
        *   Returns `self.game.is_finished` (a boolean flag from the `adventure` game object). Returns `False` if `self.game` is not yet initialized.
    *   `get_score(self) -> tuple[int, int]`:
        *   Calls `self.game.compute_score()` which returns the current score and maximum score.
    *   `get_status(self) -> dict`:
        *   Retrieves various status details from the `self.game` object, including:
            *   `is_finished`: Boolean.
            *   `is_dead`: Boolean, indicating if the player character has died.
            *   `turns`: Integer, number of turns taken.
            *   `deaths`: Integer, number of times the player has died.
            *   `treasures_found`: Integer.
            *   `inventory_count`: Integer, number of items in player's inventory.
            *   `score`: Current score (integer).
            *   `maxscore`: Maximum possible score (integer).

## 3. How to Use / Extend

*   **Using a Game**:
    *   An agent (e.g., `ColossalCaveAgent`) instantiates a game class (e.g., `ColossalCaveGame`) usually during its `initialize` method.
    *   The agent then uses the game instance's methods (`send_command`, `get_status`, etc.) to interact with and perceive the game world.
*   **Adding a New Game**:
    1.  Create a new class that inherits from `BaseGame`.
    2.  Implement all the abstract methods defined in `BaseGame` (`__init__`, `save_game`, `load_game`, `send_command`, `is_finished`, `get_score`, `get_status`). This will involve wrapping an existing game library or implementing the game logic.
    3.  Ensure the methods adhere to the expected input/output types specified in `BaseGame`.
    4.  The new game class can then be used by a corresponding new agent class or a configurable existing agent. 