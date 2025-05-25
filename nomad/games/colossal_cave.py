from adventure import load_advent_dat
from adventure.game import Game
import pickle
import re
import json
from pathlib import Path

from .base import BaseGame
from ..utils.exceptions import GameError


class ColossalCaveGame(BaseGame):
    def __init__(self, seed=42, game=None):
        super().__init__()
        self.seed = seed
        if game is None:
            self._start_new_game()
        else:
            self.game = game

    def _start_new_game(self):
        """Start a fresh game."""
        self.game = Game(self.seed)
        load_advent_dat(self.game)
        self.game.start()
        return self._get_output()

    def save_game(self, filename: Path):
        """Save current game state."""
        if isinstance(filename, str):
            filename = Path(filename)
        with open(filename, "wb") as f:
            self.game.t_suspend(None, f)
        # some additional states that are not serialised correctly
        more_data_location = filename.parent / (filename.name + '.json')
        more_data = dict()
        if hasattr(self.game, 'loc'):
            more_data['loc.n'] = self.game.loc.n
        if hasattr(self.game, 'oldloc'):
            more_data['oldloc.n'] = self.game.oldloc.n
        if hasattr(self.game, 'oldloc2'):
            more_data['oldloc2.n'] = self.game.oldloc2.n
        with open(more_data_location, "w") as f:
            json.dump(more_data, f)

    @classmethod
    def load_game(cls, seed, filename):
        """Load game from file."""
        if isinstance(filename, str):
            filename = Path(filename)
        # Don't call load_advent_dat here - resume() restores the complete game state
        with open(filename, "rb") as f:
            game = Game.resume(f)
        
        # Reset yesno_callback state since function references don't serialize properly
        game.yesno_callback = None
        game.yesno_casual = False
        # restore the loc and oldloc
        more_data_location = filename.parent / (filename.name + '.json')
        with open(more_data_location, "r") as f:
            data = json.load(f)
            if 'loc.n' in data:
                game.loc = game.rooms[data['loc.n']]
            if 'oldloc.n' in data:
                game.oldloc = game.rooms[data['oldloc.n']]
            if 'oldloc2.n' in data:
                game.oldloc2 = game.rooms[data['oldloc2.n']]
        
        return cls(seed=seed, game=game)

    def send_command(self, command_text):
        """Send command and get response."""
        # Clear previous output
        self._clear_output()

        # Parse and send command
        words = re.findall(r"\w+", command_text.lower())
        if words:
            self.game.do_command(words)

        return self._get_output()

    def _get_output(self):
        """Get current game output."""
        return self.game.output.strip()

    def _clear_output(self):
        """Clear current game output."""
        self.game.output = ""

    def is_finished(self):
        """Check if game is finished."""
        return self.game.is_finished if self.game else False

    def get_score(self):
        """Get current game score."""
        score, maxscore = self.game.compute_score()
        return score, maxscore

    def get_status(self):
        """Get comprehensive game status."""
        score, maxscore = self.get_score()

        return {
            "is_finished": self.game.is_finished,
            "is_dead": self.game.is_dead,
            "turns": self.game.turns,
            "deaths": self.game.deaths,
            "treasures_found": len(self.game.treasures) - self.game.treasures_not_found,
            "inventory_count": len(self.game.inventory),
            "score": score,
            "maxscore": maxscore,
        }
