import pytest
from unittest.mock import MagicMock, patch, call
from pathlib import Path
import logging
import json
import tempfile

from nomad.agents.base import BaseAgent, tool, argument_descriptions, JsonFormatter, register_agent_class
from nomad.models.base import BaseModel, ToolDeclaration # Assuming ToolDeclaration is here
from nomad.games.base import BaseGame
from nomad.utils.exceptions import AgentError
from nomad.registry import model_registry

# Mock Game and Model classes
class MockGame(BaseGame):
    def __init__(self, config=None):
        super().__init__()
        self.state = None
        # Set seed from config, default to 42 if not present
        if config and "seed" in config:
            self.seed = config["seed"]
        else:
            self.seed = 42

    def initialize(self):
        pass

    def get_state(self):
        return "mock_game_state"

    def send_command(self, command: str):
        return f"mock_game_output_for_{command}"

    def save_game(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True) # Ensure parent directory exists
        path.write_text("saved")

    def load_game(self, path: Path):
        # Instance method that loads state from path
        # For mock purposes, just verify the file exists
        if path.exists():
            return path.read_text()
        return "mock_loaded_state"

    def get_score(self) -> tuple[int, int]:  # Updated signature to match BaseGame
        return (0, 100)

    def get_status(self) -> dict:  # Updated signature to match BaseGame
        return {"status": "mock_status", "score": self.get_score()}

    def is_finished(self) -> bool:
        return False

class MockModel(BaseModel):
    def __init__(self, config, tools, system_prompt):
        # Initialize _max_context_length before calling super().__init__
        self._max_context_length = 1000  # Default mock value
        super().__init__(config, tools, system_prompt)
        self.message_history = []

    def _initialize_model_from_api(self):
        pass

    def _get_token_calculator(self):
        return lambda text: len(text.split()) # Simple word count

    def add_to_conversation(self, role: str, content: str, tool_call_id: str = None, tool_name: str = None):
        self.message_history.append({"role": role, "content": content})

    def format_tools(self, tools):
        return tools # Assume tools are already correctly formatted for mock

    def get_max_context_length_from_api(self) -> int:
        return self._max_context_length

    def new_conversation(self):
        self.message_history = []
        self.token_count = 0

    def generate_response(self, prompt: str):
        # Simple mock response, can be customized in tests
        # Ensure it has tool_usage attribute instead of tool_calls
        mock_resp = MagicMock()
        mock_resp.text = "mock_response_text"
        mock_resp.tool_usage = None # Align with user's change in base.py run method
        mock_resp.to_dict = lambda: {"text": mock_resp.text, "tool_usage": mock_resp.tool_usage} # For logging
        return mock_resp

    def is_context_full(self, threshold: float) -> bool:
        # Simple mock, can be customized
        return (self.token_count / self._max_context_length) > threshold
    
    def save_state(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)  # Ensure parent exists
        # Create the pkl file with mock data
        path.write_text(json.dumps({"history_len": len(self.message_history)}))

    @classmethod
    def load_state(cls, path: Path):
        instance = cls({}, [], None)
        if path.exists():
            data = json.loads(path.read_text())
            instance.message_history = [{"role": "system", "content": "loaded"}] * data.get("history_len",0)
        return instance


# Register mock model for testing
model_registry["MockModel"] = MockModel

# Concrete Agent for testing BaseAgent functionality
@register_agent_class
class ConcreteTestAgent(BaseAgent):
    def __init__(self, config, session_directory):
        super().__init__(config, session_directory)

    def initialize(self):
        # Setup mock model and game
        self.model = MockModel(
            config=self.config.get("model_config", {}),
            tools=[getattr(t, '_tool_declaration', None) for t in self.tools if hasattr(t, '_tool_declaration')],
            system_prompt=self.config.get("system_prompt")
        )
        self.game = MockGame(config=self.config.get("game_config", {}))
        self.context_threshold = self.config.get(
            "context_threshold", self.DEFAULT_CONTEXT_THRESHOLD
        )

    def system_prompt(self) -> str:
        """Mock system prompt for testing."""
        return "Mock system prompt"

    def _get_prompt(self) -> str:
        return "Test prompt from game state: " + self.game.get_state()

    @tool
    @argument_descriptions(test_arg="An argument for testing")
    def dummy_tool(self, test_arg: str) -> str:
        """A dummy tool for testing."""
        return f"tool_executed_with_{test_arg}"
    
    # run method is abstract in BaseAgent, but we might not need a full impl for all tests
    # For tests involving run, we might need to mock parts of it or use a spy.
    # For now, providing a minimal implementation to make the class concrete.
    def run(self) -> str:
        return super().run()

@pytest.fixture
def test_agent_config():
    return {
        "agent_class": "ConcreteTestAgent",
        "model_class": "MockModel",
        "model_config": {"model_name": "mock_model_v1"},
        "game_class": "MockGame",
        "game_config": {},
        "max_steps": 10
    }

@pytest.fixture
def temp_session_dir(tmp_path):
    session_dir = tmp_path / "test_session"
    session_dir.mkdir()
    return session_dir


def test_agent_initialization(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    assert agent.config == test_agent_config
    assert agent.session_directory == temp_session_dir
    assert isinstance(agent.model, MockModel)
    assert isinstance(agent.game, MockGame)
    assert agent.log is not None
    assert agent.max_steps == 10
    assert len(agent.tools) == 1
    assert agent.tools[0].__name__ == "dummy_tool"

def test_list_tools(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    tools = agent._list_tools()
    assert len(tools) == 1
    assert tools[0].__name__ == "dummy_tool"
    # Check ToolDeclaration properties
    tool_decl = getattr(tools[0], '_tool_declaration', None)
    assert tool_decl is not None
    assert tool_decl.name == "dummy_tool"
    assert tool_decl.description == "A dummy tool for testing."
    assert "test_arg" in tool_decl.arguments
    assert tool_decl.required == ["test_arg"]


def test_new_conversation_no_summary(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    agent.model.add_to_conversation("user", "hello")
    agent.new_conversation()
    assert len(agent.model.message_history) == 0
    assert agent._conversation_summary == ""

def test_new_conversation_with_summary(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    agent._conversation_summary = "Previous important stuff."
    agent.new_conversation()
    assert len(agent.model.message_history) == 1
    assert agent.model.message_history[0]["role"] == "system"
    assert agent.CONV_HISTORY_SUMMARY_MARKER in agent.model.message_history[0]["content"]
    assert "Previous important stuff." in agent.model.message_history[0]["content"]
    assert agent._conversation_summary == "" # Summary should be cleared

def test_call_tool(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    result = agent.call_tool("dummy_tool", {"test_arg": "my_value"})
    assert result == "tool_executed_with_my_value"

def test_summarize_history(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    # Mock model's generate_response for summarization
    agent.model.generate_response = MagicMock(return_value=MagicMock(text="Generated summary."))
    summary = agent.summarize_history()
    assert summary == "Generated summary."
    assert agent._conversation_summary == "Generated summary."
    agent.model.generate_response.assert_called_once()
    call_args = agent.model.generate_response.call_args[0][0]
    assert "create a detailed summary" in call_args.lower()

def test_should_start_new_conversation(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    agent.model.token_count = 0
    agent.model._max_context_length = 100
    agent.context_threshold = 0.8
    assert not agent.should_start_new_conversation()
    agent.model.token_count = 85
    assert agent.should_start_new_conversation()
    agent.model.token_count = 79
    assert not agent.should_start_new_conversation()


@patch('nomad.agents.base.BaseAgent.summarize_history')
def test_save_session_state(mock_summarize_history, test_agent_config, temp_session_dir):
    mock_summarize_history.return_value = "auto_summary"
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    agent.model.message_history = [{"role": "user", "content": "test message"}]
    # agent._conversation_summary = "initial_summary" # Test with pre-existing summary

    agent.save_session_state()
    
    # Check config saved
    assert (temp_session_dir / "config.json").exists()
    with open(temp_session_dir / "config.json", "r") as f:
        saved_config = json.load(f)
        assert saved_config == test_agent_config

    # Check game state saved
    assert (temp_session_dir / f"{agent.game.__class__.__name__}.pkl").exists()
    # Check model state saved
    assert (temp_session_dir / f"{agent.model.__class__.__name__}.pkl").exists()
    # Check agent state saved
    agent_state_file = temp_session_dir / "agent_state.json"
    assert agent_state_file.exists()
    with open(agent_state_file, "r") as f:
        saved_agent_state = json.load(f)
        assert saved_agent_state["_conversation_summary"] == agent._conversation_summary
        assert saved_agent_state["max_steps"] == agent.max_steps

    # REMOVED: The old save_session_state logic for history and summary files
    # These are now part of model state or agent state potentially, or not saved directly by agent

def test_save_session_state_generates_summary_if_none(test_agent_config, temp_session_dir):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    agent.model.message_history = [{"role": "user", "content": "some history to summarize"}]
    agent._conversation_summary = "" # Ensure no pre-existing summary
    
    # Mock the model's response for summarization directly for this test
    # The new save_session_state doesn't auto-summarize anymore, this test might need re-evaluation or removal.
    # For now, let's assume summarize_history is called elsewhere if needed before saving, 
    # or that _conversation_summary is the source of truth for saving.
    # The current save_session_state saves `agent._conversation_summary` as is.
    # So this test becomes about checking if what's in _conversation_summary is saved.

    agent.model.generate_response = MagicMock(return_value=MagicMock(text="generated_on_save_summary"))
    # If we want to test implicit summarization on save, it needs to be in save_session_state.
    # Since it's not, let's set the summary and check if it's saved.
    agent._conversation_summary = "explicitly_set_summary_for_save_test"

    agent.save_session_state()

    agent_state_file = temp_session_dir / "agent_state.json"
    assert agent_state_file.exists()
    with open(agent_state_file, "r") as f:
        state = json.load(f)
        assert state["_conversation_summary"] == "explicitly_set_summary_for_save_test"
    # agent.model.generate_response.assert_called_once() # No longer called by save_session_state


def test_load_session_state_classmethod_calls_instance_load(test_agent_config, temp_session_dir):
    # Save config for loading
    config_path = temp_session_dir / "config.json"
    with open(config_path, "w") as f:
        json.dump(test_agent_config, f)

    # Create some dummy files to simulate a saved session
    (temp_session_dir / "MockGame.pkl").write_text("saved")
    (temp_session_dir / "MockModel.pkl").write_text('{"history_len": 1}')
    (temp_session_dir / "agent_state.json").write_text('{"_conversation_summary": "test", "max_steps": 5}')

    # Call the class method, which should instantiate and call instance load_session_state via __init__
    loaded_agent = ConcreteTestAgent.load_session_state(temp_session_dir)

    assert loaded_agent is not None
    assert loaded_agent.config == test_agent_config
    # Check that the loaded state was applied
    assert loaded_agent._conversation_summary == "test"
    assert loaded_agent.max_steps == 5

# New test for the instance load_session_state method
@patch.object(MockGame, 'load_game')
@patch.object(MockModel, 'load_state')
def test_instance_load_session_state(mock_model_load_state, mock_game_load_state, test_agent_config, temp_session_dir):
    # Setup a saved state
    config_path = temp_session_dir / "config.json"
    with open(config_path, "w") as f:
        json.dump(test_agent_config, f)
    
    game_state_path = temp_session_dir / f"{MockGame.__name__}.pkl"
    game_state_path.write_text("mock game data")
    
    model_state_path = temp_session_dir / f"{MockModel.__name__}.pkl"
    model_state_path.write_text("mock model data")

    agent_state_data = {"_conversation_summary": "loaded summary", "max_steps": 55}
    agent_state_path = temp_session_dir / "agent_state.json"
    with open(agent_state_path, "w") as f:
        json.dump(agent_state_data, f)

    # Create an agent instance. It will try to load state in __init__ via _is_resumed -> _load_session_state_instance
    with patch.object(ConcreteTestAgent, '_is_resumed', return_value=True):
        agent = ConcreteTestAgent(test_agent_config, temp_session_dir)

    mock_game_load_state.assert_called_once_with(42, game_state_path)
    mock_model_load_state.assert_called_once_with(model_state_path)
    assert agent._conversation_summary == "loaded summary"
    assert agent.max_steps == 55


# --- JSON Logger Tests ---
@pytest.fixture
def json_log_file(temp_session_dir):
    return temp_session_dir / "log.jsonl"

def test_json_logging_setup(test_agent_config, temp_session_dir, json_log_file):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    assert json_log_file.exists() # Logger initializes file on agent creation
    for handler in agent.log.handlers:
        if isinstance(handler, logging.FileHandler):
            assert isinstance(handler.formatter, JsonFormatter)
            assert handler.baseFilename == str(json_log_file)
        elif isinstance(handler, logging.StreamHandler):
            assert not isinstance(handler.formatter, JsonFormatter) # Console is plain

def test_json_logging_string_message(test_agent_config, temp_session_dir, json_log_file):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    expected_message = "This is a test system message."
    agent.log.info(expected_message)
    
    log_entries = []
    with open(json_log_file, "r") as f:
        for line in f:
            if line.strip():
                log_entries.append(json.loads(line))

    # Find the log entry with the specific message
    found_log = next((entry for entry in log_entries if entry.get("nomad_system") == expected_message), None)
    assert found_log is not None
    assert found_log["level"] == "INFO"
    assert "timestamp" in found_log

def test_json_logging_dict_message(test_agent_config, temp_session_dir, json_log_file):
    agent = ConcreteTestAgent(test_agent_config, temp_session_dir)
    log_payload = {"event_type": "special_event", "details": "some details"}
    agent.log.info(log_payload)
    
    log_entries = []
    with open(json_log_file, "r") as f:
        for line in f:
            if line.strip():
                log_entries.append(json.loads(line))

    # Find the log entry with the specific dictionary message
    found_log = next((entry for entry in log_entries if entry.get("event_type") == "special_event"), None)
    assert found_log is not None
    assert found_log["level"] == "INFO"
    assert found_log["event_type"] == "special_event"
    assert found_log["details"] == "some details"
    assert "nomad_system" not in found_log # Should not have nomad_system for dict messages
    assert "timestamp" in found_log

def test_json_logging_run_method_calls(test_agent_config, temp_session_dir, json_log_file):
    config = test_agent_config.copy()
    config["max_steps"] = 1 # Run for one step
    agent = ConcreteTestAgent(config, temp_session_dir)

    # Mock model generate_response to return a response with tool calls
    class ToolCall:
        def __init__(self):
            self.name = "dummy_tool"
            self.arguments = {"test_arg": "run_arg"}
            self.id = "tool_call_123"
    tool_call = ToolCall()

    mock_model_resp = MagicMock()
    mock_model_resp.text = "Model response from run"
    mock_model_resp.tool_usage = [
        {"name": tool_call.name, "arguments": tool_call.arguments, "id": tool_call.id}
    ]
    mock_model_resp.to_dict = lambda: { "text": mock_model_resp.text, "tool_usage": mock_model_resp.tool_usage}

    agent.model.generate_response = MagicMock(return_value=mock_model_resp)

    agent.run() # This will trigger logging from within run()

    log_entries = []
    with open(json_log_file, "r") as f:
        for line in f:
            if line.strip(): # ignore empty lines if any
                log_entries.append(json.loads(line))
    
    # Filter out initial agent setup logs to focus on the run method's logs
    run_log_entries = [entry for entry in log_entries if "session_management" not in entry or "Agent is starting a new session" not in entry.get("session_management", "") and "Agent core components initialized" not in entry.get("session_management", "")]

    # Expected log messages from a single step of run():
    # 1. Agent Prompt (dict)
    # 2. Model Response (dict)
    # 3. Tool Call Attempt (dict)
    # 4. Tool Call Result (dict)
    # 5. Game Status (dict)
    # 6. Score (dict)

    # Assert minimum number of expected logs related to one run step
    assert len(run_log_entries) >= 6 

    # Check for specific log entries
    prompt_log = next((e for e in run_log_entries if "agent_prompt" in e), None)
    assert prompt_log is not None

    response_log = next((e for e in run_log_entries if "model_response" in e), None)
    assert response_log is not None
    # Since the JsonFormatter converts non-serializable objects to strings, we need to check the serialized version
    expected_response = {
        "text": mock_model_resp.text, 
        "tool_usage": mock_model_resp.tool_usage
    }
    assert response_log["model_response"] == expected_response

    tool_attempt_log = next((e for e in run_log_entries if "tool_call_attempt" in e), None)
    assert tool_attempt_log is not None
    assert tool_attempt_log["tool_call_attempt"]["name"] == "dummy_tool"
    assert tool_attempt_log["tool_call_attempt"]["arguments"] == {"test_arg": "run_arg"}
    assert tool_attempt_log["tool_call_attempt"]["tool_id"] == "tool_call_123"

    tool_result_log = next((e for e in run_log_entries if "tool_call_result" in e), None)
    assert tool_result_log is not None
    assert tool_result_log["tool_call_result"]["name"] == "dummy_tool"
    assert tool_result_log["tool_call_result"]["result"] == "tool_executed_with_run_arg"
    assert tool_result_log["tool_call_result"]["tool_id"] == "tool_call_123"

    game_status_log = next((e for e in run_log_entries if "game_status" in e), None)
    assert game_status_log is not None

    score_log = next((e for e in run_log_entries if "score" in e), None)
    assert score_log is not None
    assert "current" in score_log["score"]
    assert "max" in score_log["score"] 


class MockAgent(BaseAgent):
    """Mock agent for testing BaseAgent functionality."""
    
    def system_prompt(self) -> str:
        return "Test system prompt"
    
    def _get_prompt(self) -> str:
        return "Test prompt"
    
    def initialize(self) -> None:
        # Mock game and model
        self.game = MagicMock()
        self.game.__class__.__name__ = "MockGame"
        self.game.save_game = MagicMock()
        self.game.seed = 42
        
        self.model = MagicMock()
        self.model.__class__.__name__ = "MockModel"
        self.model.save_state = MagicMock()
    
    @tool
    def mock_tool(self) -> str:
        """A mock tool for testing."""
        return "mock tool result"


class TestBaseAgent:
    
    def test_sanitize_config_removes_api_key(self):
        """Test that _sanitize_config_for_saving removes API keys."""
        config = {
            "agent_class": "MockAgent",
            "model_class": "MockModel",
            "model_config": {
                "provider": "openai",
                "model_name": "gpt-4",
                "api_key": "sk-secret-key-12345",
                "temperature": 0.7
            },
            "game_config": {
                "seed": 42
            }
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            agent = MockAgent(config, session_dir)
            
            # Test the sanitization
            sanitized_config = agent._sanitize_config_for_saving(config)
            
            # Verify API key is removed
            assert "api_key" not in sanitized_config["model_config"]
            # Verify other config is preserved
            assert sanitized_config["model_config"]["provider"] == "openai"
            assert sanitized_config["model_config"]["model_name"] == "gpt-4"
            assert sanitized_config["model_config"]["temperature"] == 0.7
            assert sanitized_config["game_config"]["seed"] == 42
    
    def test_sanitize_config_handles_missing_model_config(self):
        """Test that _sanitize_config_for_saving handles config without model_config."""
        config = {
            "agent_class": "MockAgent",
            "model_class": "MockModel",
            "game_config": {
                "seed": 42
            }
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            agent = MockAgent(config, session_dir)
            
            # Test the sanitization
            sanitized_config = agent._sanitize_config_for_saving(config)
            
            # Verify config is unchanged
            assert sanitized_config == config
    
    def test_sanitize_config_handles_missing_api_key(self):
        """Test that _sanitize_config_for_saving handles model_config without api_key."""
        config = {
            "agent_class": "MockAgent",
            "model_class": "MockModel",
            "model_config": {
                "provider": "openai",
                "model_name": "gpt-4",
                "temperature": 0.7
            },
            "game_config": {
                "seed": 42
            }
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            agent = MockAgent(config, session_dir)
            
            # Test the sanitization
            sanitized_config = agent._sanitize_config_for_saving(config)
            
            # Verify config is unchanged
            assert sanitized_config == config
    
    def test_save_session_state_removes_api_key(self):
        """Test that save_session_state saves config without API key."""
        config = {
            "agent_class": "MockAgent",
            "model_class": "MockModel",
            "model_config": {
                "provider": "openai",
                "model_name": "gpt-4",
                "api_key": "sk-secret-key-12345",
                "temperature": 0.7
            },
            "game_config": {
                "seed": 42
            }
        }
        
        with tempfile.TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            agent = MockAgent(config, session_dir)
            
            # Mock the game and model save methods
            agent.game.save_game = MagicMock()
            agent.model.save_state = MagicMock()
            
            # Save session state
            agent.save_session_state()
            
            # Verify config file was saved
            config_path = agent.config_path(session_dir)
            assert config_path.exists()
            
            # Load the saved config and verify API key is not present
            with open(config_path, 'r') as f:
                saved_config = json.load(f)
            
            assert "api_key" not in saved_config["model_config"]
            assert saved_config["model_config"]["provider"] == "openai"
            assert saved_config["model_config"]["model_name"] == "gpt-4"
            assert saved_config["model_config"]["temperature"] == 0.7 