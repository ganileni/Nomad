"""
Colossal Cave Adventure agent implementation.
"""

import re
import json
from pathlib import Path
from typing import List, Tuple, Dict, Any

from .base import BaseAgent, tool, argument_descriptions, register_agent_class
from ..games.colossal_cave import ColossalCaveGame
from ..utils.exceptions import AgentError


@register_agent_class
class ColossalCaveAgent(BaseAgent):
    """
    Agent specifically designed to play Colossal Cave Adventure.
    """

    CONV_HISTORY_SUMMARY_MARKER = "CONVERSATION HISTORY SUMMARY"
    NEXT_ACTION_PROMPT = "What is your next action? Explain your reasoning and then call the `game_action` tool with your command."
    SYSTEM_PROMPT = """You are a Colossal Cave Adventure game playing agent. Your goal is to explore the cave and find treasure.

To play the game, you must use the `game_action` tool. This is the ONLY way you can interact with the game.

Always explain your reasoning before taking an action. Pay attention to the game's responses and adapt your strategy accordingly.

When you use the `game_action` tool, the game will respond with the result of your action. This response will be added to the conversation history.
"""

    def system_prompt(self) -> str:
        """
        Get the system prompt.
        """
        return self.SYSTEM_PROMPT

    def __init__(self, config: Dict[str, Any], session_directory: Path):
        """
        Initialize the Colossal Cave agent.

        Args:
            config: Configuration dictionary
            session_directory: Directory to save session data
        """
        super().__init__(config, session_directory)

    def initialize(self) -> None:
        """
        Initialize the agent, model, and game.

        Raises:
            AgentError: If initialization fails
        """
        super().initialize()
        try:
            self.game = ColossalCaveGame(**self.config["game_config"])
        except Exception as e:
            raise AgentError(f"Failed to initialize Colossal Cave agent: {e}")

        # get the game help given at the beginning of the game and when one
        # sends the command 'help'. This is provided to the model's context by
        # default at the beginning.
        self._initial_game_steps()
        
        # Only add _always_in_context to conversation if this is a new session
        # When resuming, the model already has this context from the saved state
        if not self._resumed:
            self.model.add_to_conversation("user", self._always_in_context)
            self.log.info({"game_output": self._always_in_context})
            self.model.add_to_conversation("user", self._first_room_description)
            self.log.info({"game_output": self._first_room_description})

    def _initial_game_steps(self) -> None:
        """
        Get the initial game interactions for a new game.
        """
        self.game._start_new_game()
        output = self.game.send_command("yes")
        # the output contains game intro, acknowledgements, and room description
        # but the separations might not be consistent, so we need to handle this robustly
        cleaned_output = output.replace("- - -", "")
        parts = cleaned_output.split("\n\n")
        
        if len(parts) >= 3:
            # Expected case: intro, acknowledgements, room_description
            intro, acknowledgements, room_description = parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            # Fallback case: intro+acknowledgements, room_description
            intro_and_ack = parts[0]
            room_description = parts[1]
            # Try to separate intro and acknowledgements by looking for the acknowledgements pattern
            if "WILLIE CROWTHER" in intro_and_ack and "DON WOODS" in intro_and_ack:
                # Split on the acknowledgements section
                intro_parts = intro_and_ack.split("THIS PROGRAM WAS ORIGINALLY DEVELOPED BY")
                if len(intro_parts) >= 2:
                    intro = intro_parts[0].strip()
                    acknowledgements = "THIS PROGRAM WAS ORIGINALLY DEVELOPED BY" + intro_parts[1].split("\n\n")[0].strip()
                else:
                    intro = intro_and_ack
                    acknowledgements = ""
            else:
                intro = intro_and_ack
                acknowledgements = ""
        else:
            # Fallback: treat everything as intro
            intro = cleaned_output
            acknowledgements = ""
            room_description = ""
        
        help = self.game.send_command("help")
        self._always_in_context = f"{intro}\n\n{help}"
        self._first_room_description = room_description

    def _get_prompt(self) -> str:
        """
        Get the prompt for the model.
        """
        return self.NEXT_ACTION_PROMPT

    @tool
    @argument_descriptions(command="The text command to send to the game.")
    def game_action(self, command: str) -> str:
        """
        Send a command to the game.
        """
        return self.game.send_command(command)

    def run(self) -> str:
        return super().run()
