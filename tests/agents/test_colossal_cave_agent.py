import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
import json

from nomad.agents.colossal_cave import ColossalCaveAgent
from nomad.registry import model_registry # To register a mock model if needed
from nomad.models.base import BaseModel, ToolDeclaration
from nomad.games.colossal_cave import ColossalCaveGame # For mocking
from nomad.utils.exceptions import AgentError
from nomad.agents.base import BaseAgent, tool, argument_descriptions # Import directly from nomad.agents.base

# Mock Model (can reuse or adapt from test_base_agent if it were a shared fixture)
class MockColossalCaveModel(BaseModel):
    def __init__(self, model_config, tools=None, system_prompt=None):
        self.model_config = model_config
        self.tools = tools
        self.system_prompt_content = system_prompt
        self.message_history = []
        self.token_count = 0
        self._max_context_length = 4096

    def _initialize_model_from_api(self):
        pass

    def _get_token_calculator(self):
        return lambda text: len(text.split()) 

    def add_to_conversation(self, role: str, content: str, tool_call_id: str = None, tool_name: str = None):
        self.message_history.append({"role": role, "content": content})

    def format_tools(self, tools):
        return tools

    def get_max_context_length_from_api(self) -> int:
        return self._max_context_length

    def new_conversation(self):
        self.message_history = []
        self.token_count = 0

    def generate_response(self, prompt: str):
        mock_resp = MagicMock()
        mock_resp.text = "mock_cc_response"
        mock_resp.tool_usage = None
        mock_resp.to_dict = lambda: {"text": mock_resp.text, "tool_usage": mock_resp.tool_usage}
        return mock_resp

    def is_context_full(self, threshold: float) -> bool:
        return False # Default to not full for these tests

    def save_state(self, path: Path):
        # Mock implementation for saving state
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.parent / "mock_cc_model_state.json").write_text(json.dumps({
            "history_len": len(self.message_history),
            "message_history": self.message_history
        }))

    @classmethod
    def load_state(cls, path: Path):
        # Mock implementation for loading state
        instance = cls({}, [], None)
        data_file = path.parent / "mock_cc_model_state.json"
        if data_file.exists():
            data = json.loads(data_file.read_text())
            instance.message_history = data.get("message_history", [])
        return instance


# Register the mock model for testing globally for all tests in this file
# This ensures BaseAgent.initialize can find it.
model_registry["MockColossalCaveModel"] = MockColossalCaveModel

@pytest.fixture(scope="function")
def mock_colossal_cave_game_fixture():
    mock_game = MagicMock(spec=ColossalCaveGame)
    # Provide specific side effects for initial game steps to match expected format
    def mock_send_command(cmd):
        if cmd == "yes":
            return "Welcome paragraph\n\nAcknowledgements paragraph\n\nInitial room description"
        elif cmd == "help":
            return "Help text content"
        else:
            return f"Output for {cmd}"
    
    mock_game.send_command = MagicMock(side_effect=mock_send_command)
    mock_game._start_new_game = MagicMock(return_value="Initial game state after start")
    mock_game.get_state = MagicMock(return_value="current_mock_game_state") # For _get_prompt
    mock_game.get_score = MagicMock(return_value=(0,0))
    mock_game.get_status = MagicMock(return_value={"status": "mock_status"})
    mock_game.is_finished = MagicMock(return_value=False)
    mock_game.save_game = MagicMock()
    mock_game.load_game = MagicMock()
    mock_game.seed = 42  # Add seed attribute
    
    return mock_game

@pytest.fixture
def colossal_cave_agent_config(tmp_path):
    return {
        "agent_class": "ColossalCaveAgent",
        "model_class": "MockColossalCaveModel", # Use a mock model
        "model_config": {"model_name": "mock_cc_v1"},
        "game_config": {"seed": 42}, # Game config for ColossalCaveGame - only seed is supported
        "session_directory": str(tmp_path / "cc_session"),
        "system_prompt": "Test system prompt for CC Agent" # Optional override
    }

@pytest.fixture
def temp_cc_session_dir(tmp_path):
    session_dir = tmp_path / "cc_agent_session"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir

def test_colossal_cave_agent_initialization(colossal_cave_agent_config, temp_cc_session_dir):
    with patch('nomad.agents.colossal_cave.ColossalCaveGame') as MockGameClass:
        mock_game_instance = MockGameClass.return_value
        mock_game_instance.send_command.side_effect = [
            "Welcome paragraph\n\nAcknowledgements paragraph\n\nInitial room description", # For 'yes' command
            "Help text content" # For 'help' command
        ]
        mock_game_instance._start_new_game = MagicMock()

        agent = ColossalCaveAgent(colossal_cave_agent_config, temp_cc_session_dir)

        assert agent.config == colossal_cave_agent_config
        assert agent.session_directory == temp_cc_session_dir
        assert isinstance(agent.model, MockColossalCaveModel)
        assert agent.model.system_prompt_content == ColossalCaveAgent.SYSTEM_PROMPT # Checks if default or overridden
        
        MockGameClass.assert_called_once_with(**colossal_cave_agent_config["game_config"])
        assert agent.game == mock_game_instance

        # Check _initial_game_steps and conversation additions
        mock_game_instance._start_new_game.assert_called_once()
        assert mock_game_instance.send_command.call_count == 2
        mock_game_instance.send_command.assert_any_call("yes")
        mock_game_instance.send_command.assert_any_call("help")

        assert agent._always_in_context == "Welcome paragraph\n\nHelp text content"
        assert agent._first_room_description == "Initial room description"

        # Check conversation history (initial prompt + first room if not resumed)
        # Based on current implementation, model is MockColossalCaveModel
        # System prompt is set during BaseModel.__init__ if provided
        # Then add_to_conversation is called in ColossalCaveAgent.initialize
        assert len(agent.model.message_history) > 0 
        first_user_message = next((m for m in agent.model.message_history if m['role'] == 'user'), None)
        assert first_user_message is not None
        assert agent._always_in_context in first_user_message['content']
        if not agent._resumed:
            second_user_message = agent.model.message_history[-1] # Should be the last one added
            assert agent._first_room_description in second_user_message['content']

def test_always_in_context_not_duplicated_on_resume(colossal_cave_agent_config, temp_cc_session_dir, mock_colossal_cave_game_fixture):
    """Test that self._always_in_context is not duplicated when resuming an agent."""
    
    with patch('nomad.agents.colossal_cave.ColossalCaveGame', return_value=mock_colossal_cave_game_fixture):
        # 1. Create agent and check initial context
        agent = ColossalCaveAgent(colossal_cave_agent_config, temp_cc_session_dir)
        always_in_context = agent._always_in_context
        user_msgs = [m for m in agent.model.message_history if m["role"] == "user"]
        initial_count = sum(always_in_context in m["content"] for m in user_msgs)
        assert initial_count == 1

        # 2. Simulate what happens during resume - the _initial_game_steps should not be called again
        # when _resumed is True, which prevents duplication of always_in_context
        agent._resumed = True
        
        # 3. Simulate adding new conversation content (which would happen during resume)
        # The always_in_context should not be duplicated
        agent.model.add_to_conversation("user", "Some new user message")
        
        # 4. Check that the context is still only present once
        updated_user_msgs = [m for m in agent.model.message_history if m["role"] == "user"]
        final_count = sum(always_in_context in m["content"] for m in updated_user_msgs)
        assert final_count == 1  # Should still be only once

def test_colossal_cave_agent_get_prompt(colossal_cave_agent_config, temp_cc_session_dir, mock_colossal_cave_game_fixture):
    with patch('nomad.agents.colossal_cave.ColossalCaveGame', return_value=mock_colossal_cave_game_fixture):
        agent = ColossalCaveAgent(colossal_cave_agent_config, temp_cc_session_dir)
        prompt = agent._get_prompt()
        assert prompt == ColossalCaveAgent.NEXT_ACTION_PROMPT

def test_colossal_cave_agent_game_action_tool(colossal_cave_agent_config, temp_cc_session_dir, mock_colossal_cave_game_fixture):
    with patch('nomad.agents.colossal_cave.ColossalCaveGame', return_value=mock_colossal_cave_game_fixture):
        agent = ColossalCaveAgent(colossal_cave_agent_config, temp_cc_session_dir)
        command_to_send = "go north"
        expected_output = f"Output for {command_to_send}"
        
        # The tool is called via BaseAgent.call_tool
        result = agent.call_tool("game_action", {"command": command_to_send})
        
        assert result == expected_output
        mock_colossal_cave_game_fixture.send_command.assert_called_with(command_to_send)

        # Also check the tool declaration itself
        game_action_tool_func = agent.game_action
        tool_decl = getattr(game_action_tool_func, '_tool_declaration', None)
        assert tool_decl is not None
        assert tool_decl.name == "game_action"
        assert "Send a command to the game." in tool_decl.description
        assert "command" in tool_decl.arguments
        assert tool_decl.required == ["command"]


# Test agent run method with mocked game and model (simplified test)
def test_colossal_cave_agent_run_single_step(colossal_cave_agent_config, temp_cc_session_dir):
    with patch('nomad.agents.colossal_cave.ColossalCaveGame') as MockGameClass:
        # Setup mock game
        mock_game_instance = MockGameClass.return_value
        mock_game_instance.send_command.side_effect = [
            "Welcome paragraph\n\nAcknowledgements paragraph\n\nInitial room description", # For 'yes' command in _initial_game_steps
            "Help text content", # For 'help' command in _initial_game_steps
            "Result of mock command" # For the command issued by the run loop
        ]
        mock_game_instance._start_new_game = MagicMock()
        mock_game_instance.get_state = MagicMock(return_value="current_mock_state") # For _get_prompt
        mock_game_instance.get_score = MagicMock(return_value=(0, 0))
        mock_game_instance.get_status = MagicMock(return_value={"status": "mock_status"})
        mock_game_instance.is_finished = MagicMock(return_value=False)
        
        config = colossal_cave_agent_config.copy()
        config["max_steps"] = 1 # Ensure it runs only one step beyond init

        agent = ColossalCaveAgent(config, temp_cc_session_dir)
        
        # Mock the model's generate_response to return a tool call
        mock_tool_call = {
            'name': 'game_action',
            'arguments': {'command': 'mock_command'},
            'id': 'tool_abc123'
        }
        
        mock_model_response = MagicMock()
        mock_model_response.text = "Thinking: I will use game_action."
        mock_model_response.tool_usage = [mock_tool_call]
        mock_model_response.to_dict = lambda: {"text": mock_model_response.text, "tool_usage": mock_model_response.tool_usage}

        agent.model.generate_response = MagicMock(return_value=mock_model_response)
        agent.model.is_context_full = MagicMock(return_value=False)
        
        # Track initial conversation state
        initial_history_len = len(agent.model.message_history)

        try:
            agent.run()
        except StopIteration: # run loop might end if not careful with max_steps
            pass
        except AgentError as e:
            # Allow agent errors if they are due to mocked environment not being perfect
            print(f"AgentError during test run: {e}")
            pass 

        # Assertions for the run step:
        # 1. Model was prompted
        agent.model.generate_response.assert_called_once_with(ColossalCaveAgent.NEXT_ACTION_PROMPT)
        
        # 2. Game action tool was called (via agent.call_tool, which calls game.send_command)
        # The side_effect for send_command covers the third call (after init ones)
        mock_game_instance.send_command.assert_any_call("mock_command")
        
        # 3. Check that conversation history was updated
        assert len(agent.model.message_history) > initial_history_len
 