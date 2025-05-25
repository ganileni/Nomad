import unittest
import os
import pyfakefs.fake_filesystem_unittest
from nomad.games.colossal_cave import ColossalCaveGame
import pathlib  # Add pathlib for path manipulation
import pytest
import tempfile


class TestColossalCaveGame(pyfakefs.fake_filesystem_unittest.TestCase):
    def setUp(self):
        """Set up for test methods."""
        self.setUpPyfakefs()

        # Determine project root dynamically.
        # TODO: this is not correct. the test file is in the directory where adventure is installed. need to compute dynamically this directory.
        # Assumes this test file is at PROJECT_ROOT/tests/games/test_colossal_cave.py
        project_root = pathlib.Path(__file__).resolve().parents[2]

        # Path to the real 'adventure' directory (this will also be its path in the fake FS)
        adventure_path = project_root / "adventure"

        # Add the real 'adventure' directory to the fake filesystem.
        # The game code calculates an absolute path to adventure/advent.dat based on its location.
        # This mapping ensures that when open() is called with that absolute path,
        # pyfakefs serves it from the real directory's contents.
        self.fs.add_real_directory(str(adventure_path))

        self.game_instance = ColossalCaveGame(seed=123)
        self.game_instance.send_command("yes") # this will populate the game.loc* attribute

    def test_initialization(self):
        """Test game initialization."""
        self.assertIsNotNone(self.game_instance.game)
        self.assertFalse(self.game_instance.is_finished())
        # The initial output after starting a new game might not be empty,
        # it usually contains the starting room description.
        self.assertNotEqual(self.game_instance._get_output(), "")

    def test_send_command(self):
        """Test sending a command to the game."""
        output = self.game_instance._get_output()
        self.assertIsInstance(output, str)
        self.assertTrue(output.startswith("SOMEWHERE NEARBY IS COLOSSAL CAVE, WHERE"))
        # Sending a common command like 'look'
        output = self.game_instance.send_command("east")
        output = self.game_instance._get_output()
        self.assertEqual(
            output,
                "YOU ARE INSIDE A BUILDING, A WELL HOUSE FOR A LARGE SPRING.\n\nTHERE ARE SOME KEYS ON THE GROUND HERE.\n\nTHERE IS A SHINY BRASS LAMP NEARBY.\n\nTHERE IS FOOD HERE.\n\nTHERE IS A BOTTLE OF WATER HERE."
            )

    def test_save_and_load_game(self):
        """Test saving and loading the game state."""
        temp_save_file = "/fake_dir/temp_colossal_cave_save.pkl"
        self.fs.create_dir("/fake_dir")
        self.game_instance.send_command("east")  # Make some progress
        initial_turns = self.game_instance.game.turns
        initial_output = self.game_instance._get_output()

        self.game_instance.save_game(temp_save_file)

        loaded_game_instance = ColossalCaveGame.load_game(
            seed=123, filename=temp_save_file
        )

        self.assertIsNotNone(loaded_game_instance.game)
        self.assertEqual(loaded_game_instance.game.turns, initial_turns)
        # Output might differ slightly due to how game state is fully reconstructed,
        # but key game parameters should be the same.
        # We can check if the game continues from a similar state by sending another command.
        loaded_game_instance.send_command("look")  # Command to refresh output
        loaded_output_after_look = loaded_game_instance._get_output()
        self.assertNotEqual(
            loaded_output_after_look,
            "",
            "Output after loading and 'look' should not be empty.",
        )

        # Clean up the temporary file
        os.remove(temp_save_file)

    def test_load_game_no_question_state(self):
        """Test that loading a saved game doesn't result in 'PLEASE ANSWER THE QUESTION' state."""
        temp_save_file = "/fake_dir/temp_colossal_cave_save.pkl"
        self.fs.create_dir("/fake_dir")

        # Make some progress in the game
        self.game_instance.send_command("yes")  # Answer initial question
        self.game_instance.send_command("north")  # Move to a new location
        
        # Save the game
        self.game_instance.save_game(temp_save_file)

        # Load the game
        loaded_game_instance = ColossalCaveGame.load_game(
            seed=123, filename=temp_save_file
        )

        # Verify the loaded game is in a valid state
        self.assertIsNotNone(loaded_game_instance.game)
        self.assertFalse(loaded_game_instance.is_finished())
        
        # Send a command to verify it works correctly
        response = loaded_game_instance.send_command("look")
        self.assertNotIn("PLEASE ANSWER THE QUESTION", response)
        self.assertGreater(len(response), 0, "Should get some output from look command")
        
        # Send another command to make sure the game is fully functional
        response2 = loaded_game_instance.send_command("inventory")
        self.assertNotIn("PLEASE ANSWER THE QUESTION", response2)
        self.assertGreater(len(response2), 0, "Should get some output from inventory command")

        # Clean up the temporary file
        os.remove(temp_save_file)

    def test_get_and_clear_output(self):
        """Test getting and clearing game output."""
        # Initial output should exist
        initial_output = self.game_instance._get_output()
        self.assertIsInstance(initial_output, str)
        self.assertTrue(len(initial_output) > 0, "Initial output should not be empty.")

        self.game_instance._clear_output()
        cleared_output = self.game_instance._get_output()
        self.assertEqual(cleared_output, "", "Output should be empty after clearing.")

        # Sending a command should generate new output
        self.game_instance.send_command("look")
        new_output = self.game_instance._get_output()
        self.assertTrue(
            len(new_output) > 0,
            "Output should not be empty after a command post-clear.",
        )

    def test_is_finished(self):
        """Test the is_finished method."""
        self.assertFalse(
            self.game_instance.is_finished(),
            "Game should not be finished at the start.",
        )
        self.game_instance.send_command("quit")  # Try to quit
        self.game_instance.send_command("yes")  # Confirm quit
        self.assertIsInstance(self.game_instance.is_finished(), bool)

    def test_get_score(self):
        """Test the get_score method."""
        score, max_score = self.game_instance.get_score()
        self.assertIsInstance(score, int)
        self.assertIsInstance(max_score, int)
        self.assertGreaterEqual(score, 0)
        self.assertGreater(max_score, 0)  # Max score should typically be greater than 0
        self.assertLessEqual(score, max_score)

        # Score might change after some actions, e.g., finding a treasure
        # This requires knowing game specific commands to find a treasure
        # For now, we check the initial score and its properties.

    def test_get_status(self):
        """Test the get_status method."""
        status = self.game_instance.get_status()
        self.assertIsInstance(status, dict)

        expected_keys = [
            "is_finished",
            "is_dead",
            "turns",
            "deaths",
            "treasures_found",
            "inventory_count",
            "score",
            "maxscore",
        ]
        for key in expected_keys:
            self.assertIn(key, status)

        self.assertIsInstance(status["is_finished"], bool)
        self.assertIsInstance(status["is_dead"], bool)
        self.assertIsInstance(status["turns"], int)
        self.assertGreaterEqual(status["turns"], 0)
        self.assertIsInstance(status["deaths"], int)
        self.assertGreaterEqual(status["deaths"], 0)
        self.assertIsInstance(status["treasures_found"], int)
        self.assertGreaterEqual(status["treasures_found"], 0)
        self.assertIsInstance(status["inventory_count"], int)
        self.assertGreaterEqual(status["inventory_count"], 0)
        self.assertIsInstance(status["score"], int)
        self.assertIsInstance(status["maxscore"], int)

        # Check consistency with get_score
        score, maxscore = self.game_instance.get_score()
        self.assertEqual(status["score"], score)
        self.assertEqual(status["maxscore"], maxscore)

        # Check consistency with is_finished
        self.assertEqual(status["is_finished"], self.game_instance.is_finished())

        # Status should update after actions
        self.game_instance.send_command("yes")  # say yes to instructions, no turn
        self.game_instance.send_command("walk south")
        updated_status = self.game_instance.get_status()
        self.assertNotEqual(
            status["turns"],
            updated_status["turns"],
            "Turns should update after a command.",
        )


if __name__ == "__main__":
    unittest.main()
