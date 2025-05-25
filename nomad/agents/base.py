"""
Base agent interface for the Nomad agent.
"""

from abc import ABC, abstractmethod
import logging
from pathlib import Path
from functools import wraps
from typing import Dict, Any, Optional, List, Callable
import inspect
import json

from ..models.base import BaseModel, ToolDeclaration
from ..games.base import BaseGame
from ..utils.exceptions import AgentError
from ..registry import model_registry, agent_registry

# Remove the local registries since they're now in registry.py
# model_registry = {}
# _registry = {}

class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "name": record.name,
        }
        if isinstance(record.msg, dict):
            # Deep copy the message and make it JSON serializable
            serializable_msg = self._make_serializable(record.msg)
            log_record.update(serializable_msg) # Merge dict message
        else:
            log_record["nomad_system"] = record.getMessage()
        
        if record.exc_info:
            log_record['exc_info'] = self.formatException(record.exc_info)
        if record.stack_info:
            log_record['stack_info'] = self.formatStack(record.stack_info)
            
        return json.dumps(log_record)
    
    def _make_serializable(self, obj):
        """Recursively convert objects to JSON-serializable format."""
        if isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, (list, tuple)):
            return [self._make_serializable(item) for item in obj]
        elif hasattr(obj, '__dict__'):
            # Handle objects with attributes by converting to string representation
            return str(obj)
        else:
            try:
                json.dumps(obj)  # Test if it's serializable
                return obj
            except (TypeError, ValueError):
                return str(obj)  # Convert to string if not serializable

def tool(func):
    """Decorator to mark methods as tools available to the AI agent."""
    func._is_tool = True
    sig = inspect.signature(func)
    parameters = sig.parameters
    args_data = {}
    required_args = []
    # Assuming the first parameter is 'self', skip it.
    param_names = list(parameters.keys())
    if param_names and param_names[0] == "self":
        param_names = param_names[1:]

    for name in param_names:
        param = parameters[name]
        # Use argument descriptions if available, otherwise default to type hint or empty string
        arg_description = getattr(func, '_arg_descriptions', {}).get(name, "")
        if not arg_description and param.annotation != inspect.Parameter.empty:
            if hasattr(param.annotation, '__name__'):
                arg_description = param.annotation.__name__
            else: # For typing module types like List[str]
                arg_description = str(param.annotation)

        args_data[name] = arg_description

        if param.default == inspect.Parameter.empty:
            required_args.append(name)

    func._tool_declaration = ToolDeclaration(
        function=func,
        name=func.__name__,
        description=inspect.getdoc(func) or "",
        arguments=args_data,
        required=required_args,
    )
    return func

def argument_descriptions(**descriptions):
    def decorator(func):
        func._arg_descriptions = descriptions
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        return wrapper
    return decorator

class BaseAgent(ABC):

    CONV_HISTORY_SUMMARY_MARKER = "CONVERSATION HISTORY SUMMARY"
    DEFAULT_CONTEXT_THRESHOLD = 0.8

    """
    Abstract base class for all agents.
    
    Agents coordinate between AI models and games to play the games.
    """

    def __init__(self, config: Dict[str, Any], session_directory: Path):
        """
        Initialize the agent.

        Args:
            model: AI model to use for decision making
            game: Game to play
            session_directory: Directory to save session data
            context_threshold: Threshold for starting new conversation (0.0-1.0)
        """
        self.config = config
        self.session_directory = session_directory

        # Determine if resuming and ensure session directory exists *before* initializing logging.
        # _is_resumed() will create the directory if it's a new session.
        self._resumed = self._is_resumed()

        # Initialize logging now that session directory is confirmed.
        self.log = self.initialize_logging()

        # Log session status now that the logger is available.
        if self._resumed:
            self.log.info({"session_management": f"Agent is resuming from saved session in {self.session_directory}"})
        else:
            self.log.info({"session_management": f"Agent is starting a new session in {self.session_directory}. Session directory ensured."})

        self.tools = self._list_tools()
        self.game = None # Game object will be set by the initialize() method
        self.initialize()
        assert self.game is not None, "Game must be set in initialize by subclasses"
        
        self.log.info({"session_management": f"Agent core components initialized for session in {self.session_directory}"})
        
        self.max_steps = self.config.get("max_steps")
        self._conversation_summary = ""
        # If we are resuming, load the session state to restore variables
        if self._resumed:
            self._load_session_state_instance(self.session_directory)

    def call_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> str:
        """
        Call a tool.
        """
        tool_func = getattr(self, tool_name)
        return tool_func(**tool_args)

    def _is_resumed(self) -> bool:
        """
        Check if the agent is resuming from a saved session.
        Creates the session directory if it's a new session (i.e., directory
        doesn't exist or is empty).
        """
        if (
            self.session_directory.exists()
            and self.session_directory.is_dir()
            and len(list(self.session_directory.iterdir())) > 0 # Check if dir is not empty
        ):
            # Logging for resumption will be handled in __init__ after the logger is initialized.
            return True
        
        # Not resuming: ensure the directory exists for a new session.
        # This handles cases where the directory doesn't exist or exists but is empty.
        self.session_directory.mkdir(parents=True, exist_ok=True)
        # Logging for new session/directory creation will be handled in __init__.
        return False

    def _list_tools(self) -> List[Callable]:
        """
        List all tools available to the agent.
        """
        tools = []
        for func_name in dir(self):
            attr = getattr(self, func_name)
            if hasattr(attr, '_tool_declaration'):
                tools.append(attr)
        if not tools:
            raise AgentError(f"No tools found for agent {self.__class__.__name__}.")
        return tools

    @abstractmethod
    def system_prompt(self) -> str:
        """
        Get the system prompt.
        """
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def _get_prompt(self) -> str:
        """
        Get the prompt for the current game state.
        
        Returns:
            The prompt to send to the model
        """
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def initialize(self) -> None:
        """
        Initialize the agent.

        Sets up the model and any necessary state. Implementations should set up
        the games in `self.game`.

        Raises:
            AgentError: If initialization fails
        """
        # TODO: make a registry of model classes
        if self.config["model_class"] not in model_registry:
            raise AgentError(f"Model class {self.config['model_class']} not found in registry.")
        self.model = model_registry[self.config["model_class"]](
            model_config=self.config["model_config"],
            tools=[getattr(tool_func, '_tool_declaration', None) for tool_func in self.tools if hasattr(tool_func, '_tool_declaration')],
            system_prompt=self.system_prompt(),
        )
        self.context_threshold = self.config.get(
            "context_threshold", self.DEFAULT_CONTEXT_THRESHOLD
        )

    def initialize_logging(self) -> logging.Logger:
        """
        Initialize the logger for the agent.
        """
        # Use a unique logger name that includes the session directory to avoid conflicts
        logger_name = f"{self.__class__.__module__}.{id(self)}"
        logger = logging.getLogger(logger_name)
        logger.setLevel(logging.INFO)

        # Clear any existing handlers to ensure fresh setup for each agent instance
        logger.handlers.clear()
        
        # Console handler (plain text)
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
        logger.addHandler(console_handler)

        # File handler (JSONL format) - ensure directory exists and file is created
        log_file_path = self.session_directory / "log.jsonl"
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
        # Touch the file to ensure it exists
        log_file_path.touch(exist_ok=True)
        file_handler = logging.FileHandler(log_file_path)
        file_handler.setFormatter(JsonFormatter())
        logger.addHandler(file_handler)
        
        return logger

    def _sanitize_config_for_saving(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove sensitive information like API keys from config before saving.
        
        Args:
            config: The original config dictionary
            
        Returns:
            A copy of the config with sensitive information removed
        """
        import copy
        sanitized_config = copy.deepcopy(config)
        
        # Remove API key and max_api_call_rate from model_config if present
        if "model_config" in sanitized_config:
            model_config = sanitized_config["model_config"]
            if "api_key" in model_config:
                del model_config["api_key"]
                self.log.info({"session_management": "Removed API key from config before saving"})
            if "max_api_call_rate" in model_config:
                del model_config["max_api_call_rate"]
                self.log.info({"session_management": "Removed max_api_call_rate from config before saving"})
        
        return sanitized_config

    def save_session_state(self) -> None:
        """
        Save the current session state to disk.
        """
        try:
            # Sanitize config to remove sensitive information like API keys
            sanitized_config = self._sanitize_config_for_saving(self.config)
            
            # Save the sanitized config file
            with open(self.config_path(self.session_directory), "w") as f:
                json.dump(sanitized_config, f, indent=4)
            self.log.info({"session_management": f"Saved agent config to {self.config_path(self.session_directory)}"})

            # Save game state - delegate to game
            game_state_path = self.session_directory / f"{self.game.__class__.__name__}.pkl"
            self.game.save_game(game_state_path)
            self.log.info({"session_management": f"Saved game state to {game_state_path}"})

            # Save model state
            model_state_path = self.session_directory / f"{self.model.__class__.__name__}.pkl"
            self.model.save_state(model_state_path)
            self.log.info({"session_management": f"Saved model state to {model_state_path}"})

            agent_state = {
                "_conversation_summary": self._conversation_summary,
                "max_steps": self.max_steps,
            }
            agent_state_path = self.session_directory / "agent_state.json"
            with open(agent_state_path, "w") as f:
                json.dump(agent_state, f, indent=4)
            self.log.info({"session_management": f"Saved agent state to {agent_state_path}"})

        except Exception as e:
            raise AgentError(f"Failed to save session state: {e}")

    def _load_session_state_instance(self, session_directory: Path) -> None:
        """
        Load the saved session state from disk.
        """
        try:
            # Load game state
            game_state_path = session_directory / f"{self.game.__class__.__name__}.pkl"
            # load_game is a class method that returns a new instance
            self.game = self.game.__class__.load_game(self.game.seed, game_state_path)
            self.log.info({"session_management": f"Loaded game state from {game_state_path}"})

            # Load model state
            model_state_path = session_directory / f"{self.model.__class__.__name__}.pkl"
            # load_state is a class method that returns a new instance
            self.model = self.model.__class__.load_state(model_state_path)
            self.log.info({"session_management": f"Loaded model state from {model_state_path}"})

            agent_state_path = session_directory / "agent_state.json"
            if agent_state_path.exists():
                with open(agent_state_path, "r") as f:
                    agent_state = json.load(f)
                    self._conversation_summary = agent_state.get("_conversation_summary", "")
                    self.max_steps = agent_state.get("max_steps", self.max_steps) # Load max_steps if saved
                self.log.info({"session_management": f"Loaded agent state from {agent_state_path}"})

        except Exception as e:
            raise AgentError(f"Failed to load session state: {e}")

    def config_path(self, session_directory: Path) -> Path:
        return session_directory / "config.json"

    @classmethod
    def load_session_state(cls, session_directory: Path) -> "BaseAgent":
        """
        Class method to load a saved agent session.
        """
        config_path = session_directory / "config.json"
        if not config_path.exists():
            raise AgentError(f"No config.json found in {session_directory}. Cannot load session.")

        with open(config_path, "r") as f:
            config = json.load(f)

        # Instantiate the correct agent subclass based on the config
        agent_class_name = config.get("agent_class")
        if agent_class_name not in agent_registry: # Use the internal _registry
            raise AgentError(f"Agent class {agent_class_name} not found in registry. Make sure it's imported.")
        
        agent_class = agent_registry[agent_class_name]
        # The agent's __init__ will automatically handle loading the rest of the state
        # when _is_resumed is True
        agent = agent_class(config, session_directory)
        return agent

    def new_conversation(self) -> None:
        """
        Start a new conversation with the model.
        """
        self.log.info({"session_management": "Starting new conversation"})
        self.model.new_conversation()
        if self._conversation_summary:
            # Add previous summary to the new conversation
            system_message = f"""{self.CONV_HISTORY_SUMMARY_MARKER}: {self._conversation_summary}
"""
            self.model.add_to_conversation("system", system_message)
            self.log.info({"session_management": f"Added conversation summary to new conversation: {self._conversation_summary}"})
        self._conversation_summary = "" # Clear summary after adding to new conversation
        self.log.info({"session_management": "Conversation history reset. New conversation started."})

    def summarize_history(self) -> str:
        """
        Prompt the model to summarize the conversation so far.

        This summary can be fed to a new conversation to maintain continuity.

        Returns:
            Summary of the conversation history

        Raises:
            AgentError: If summarization fails
        """
        try:
            summary_prompt = """I need you to create a detailed summary of our conversation history up to this point. This summary will replace the full conversation history to manage the context window.

Please include:
1. Key game events and milestones you've reached
2. Important decisions you've made
3. Current objectives or goals you're working toward
4. Your current location status
5. Any strategies or plans you've mentioned

The summary should be comprehensive enough that you can continue gameplay without losing important context about what has happened so far."""

            response = self.model.generate_response(summary_prompt)
            self._conversation_summary = response.text
            self.log.info({"session_management": f"Summarized conversation history: {self._conversation_summary}"})
            return self._conversation_summary

        except Exception as e:
            raise AgentError(f"Failed to summarize history: {e}")

    def should_start_new_conversation(self) -> bool:
        """
        Check if we should start a new conversation due to context length.

        Returns:
            True if a new conversation should be started
        """
        return self.model.is_context_full(self.context_threshold)

    def run(
        self,
    ) -> str:
        """
        Run the agent in a loop.

        This method contains a run that:
        1. Checks if context length is getting too long, starts new conversation if needed
        2. Extracts model prompt based on game state
        3. Prompts model to think about what to do, then calls appropriate tool
        4. Returns the action to execute

        If KeyboardInterrupt is raised, or max_steps is reached, the agent
        should save its state and exit.

        Args:


        Returns:
            Action to execute in the game

        Raises:
            AgentError: If action determination fails
        """
        step = 0
        try:
            while True:
                if step >= self.max_steps:
                    self.save_session_state()
                    self.log.info(
                        {"session_management": "Max steps reached. Saving session state and exiting."}
                    )
                    break
                if self.should_start_new_conversation():
                    self.summarize_history()
                    self.new_conversation()

                prompt = self._get_prompt()
                self.log.info({"agent_prompt": prompt})
                response = self.model.generate_response(prompt)
                # TODO: Log the structured response if possible. the response is of class ModelResponse
                self.log.info({"model_response": response.to_dict()})

                if not response.tool_usage:
                    reminder_message = "You did not call any tool. You can only interact with the game by calling one of the available tools. Please try again, making sure to call a tool."
                    self.log.info({"agent_prompt": f"Model did not call a tool. Reminding with: {reminder_message}"})
                    self.model.add_to_conversation("user", reminder_message)
                    continue

                if response.tool_usage:
                    for tool_call in response.tool_usage: # Iterate over tool_usage
                        tool_name = tool_call['name']
                        tool_args = tool_call['arguments'] # This is already a dict
                        tool_id = tool_call['id']
                        # Log tool call attempt
                        self.log.info({"tool_call_attempt": {"name": tool_name, "arguments": tool_args, "tool_id": tool_id}})
                        tool_result = self.call_tool(tool_name, tool_args)
                        self.model.add_to_conversation(
                            role="tool", content=tool_result, tool_call_id=tool_id, tool_name=tool_name
                        )
                        # Log tool call result
                        self.log.info({"tool_call_result": {"name": tool_name, "result": tool_result, "tool_id":tool_id}})
                
                # Log game status and score separately for better visibility
                game_status = self.game.get_status()
                self.log.info({"game_status": game_status})
                
                game_score = self.game.get_score()
                self.log.info({"score": {"current": game_score[0], "max": game_score[1]}})
                
                # Check if game is finished
                if self.game.is_finished():
                    self.save_session_state()
                    self.log.info({"session_management": "Game finished. Saving session state and exiting."})
                    break
                step += 1
        except KeyboardInterrupt:
            self.save_session_state()
            self.log.info({"session_management": "Keyboard interrupt. Saving session state and exiting."})
            raise
        except Exception as e:
            self.save_session_state()
            self.log.error(f"Error in run: {e}")
            raise

def register_agent_class(cls: type[BaseAgent]):
    agent_registry[cls.__name__] = cls
    return cls