# `nomad.agents` Package: Technical Documentation

This document provides a detailed technical explanation of the classes and methods within the `nomad.agents` package, intended for LLM agent understanding.

## 1. Overview

The `nomad.agents` package is responsible for the core decision-making logic of the Nomad AI agent. It defines how the agent interacts with both the game environment (via the `nomad.games` package) and the AI model (via the `nomad.models` package). It includes mechanisms for tool usage by the AI, session management, logging, and conversation history control.

## 2. Key Components

### 2.1. `JsonFormatter(logging.Formatter)`

*   **Purpose**: A custom logging formatter that outputs log records in JSON Lines (JSONL) format.
*   **File**: `nomad/agents/base.py`
*   **Key Methods**:
    *   `format(record)`: Formats a `LogRecord` into a JSON string. If `record.msg` is a dictionary, its items are merged into the top-level JSON object. Otherwise, `record.msg` is placed under the `"nomad_system"` key. Includes timestamp, level, name, and optionally exception/stack info.
    *   `_make_serializable(obj)`: A helper to recursively convert objects within the log message into JSON-serializable formats, converting un-serializable objects to their string representation.

### 2.2. Decorators

*   **File**: `nomad/agents/base.py`

    #### 2.2.1. `@tool(func)`
    *   **Purpose**: Decorator to mark methods within an agent class as tools that can be called by the AI model.
    *   **Functionality**:
        *   Sets a `_is_tool = True` attribute on the decorated function.
        *   Inspects the function's signature (`inspect.signature`) to determine its parameters (excluding `self`).
        *   Retrieves argument descriptions:
            *   Uses descriptions provided by the `@argument_descriptions` decorator if present.
            *   Otherwise, infers descriptions from type hints.
        *   Constructs a `ToolDeclaration` object (from `nomad.models.base`) containing the function, its name, docstring (as description), argument data (name to description mapping), and a list of required arguments. This `ToolDeclaration` is stored as `_tool_declaration` attribute on the function.
    *   **Usage**: Applied to agent methods intended for LLM execution (e.g., `game_action` in `ColossalCaveAgent`).

    #### 2.2.2. `@argument_descriptions(**descriptions)`
    *   **Purpose**: A decorator factory that allows providing explicit descriptions for arguments of a tool-decorated method.
    *   **Functionality**:
        *   Takes keyword arguments where keys are argument names and values are their descriptions.
        *   Stores these descriptions in a `_arg_descriptions` attribute on the decorated function.
        *   The `@tool` decorator then uses `_arg_descriptions` to populate the `ToolDeclaration`.
    *   **Usage**: Used in conjunction with `@tool` to offer clearer guidance to the LLM on how to use the tool's arguments.

### 2.3. `BaseAgent(ABC)`

*   **Purpose**: An abstract base class defining the core structure and functionality for all Nomad agents.
*   **File**: `nomad/agents/base.py`
*   **Key Attributes**:
    *   `config: Dict[str, Any]`: Agent and sub-component configuration.
    *   `session_directory: Path`: Directory for saving session-related data.
    *   `log: logging.Logger`: Logger instance for the agent.
    *   `tools: List[Callable]`: List of methods decorated with `@tool`.
    *   `game: BaseGame`: Instance of the game being played (set by `initialize`).
    *   `model: BaseModel`: Instance of the AI model being used (set by `initialize`).
    *   `max_steps: Optional[int]`: Maximum number of steps the agent can run.
    *   `_conversation_summary: str`: Stores a summary of the conversation history.
    *   `_resumed: bool`: Flag indicating if the session was resumed.
    *   `CONV_HISTORY_SUMMARY_MARKER: str`: Marker string used in conversation history for summaries.
    *   `DEFAULT_CONTEXT_THRESHOLD: float`: Default threshold (0.8) for triggering conversation summarization.

*   **Key Methods**:

    *   **Initialization & Setup**:
        *   `__init__(config: Dict[str, Any], session_directory: Path)`:
            *   Initializes `config` and `session_directory`.
            *   Calls `_is_resumed()` to check session status and ensure directory exists.
            *   Calls `initialize_logging()` to set up the logger.
            *   Logs session start/resume status.
            *   Calls `_list_tools()` to gather all tool-decorated methods.
            *   Calls the abstract `initialize()` method (which subclasses must implement).
            *   Asserts `self.game` is not None after `initialize()`.
            *   Loads session state if `_resumed` is true.
        *   `initialize() -> None` (**Abstract**):
            *   Subclasses **must** implement this.
            *   Responsible for:
                1.  Initializing `self.game` with a concrete `BaseGame` implementation.
                2.  Initializing `self.model` with a concrete `BaseModel` implementation (typically retrieved from `model_registry` based on config). The model is provided with the agent's tools and system prompt.
            *   Sets `self.context_threshold`.
        *   `initialize_logging() -> logging.Logger`:
            *   Sets up a logger unique to the agent instance.
            *   Adds a console handler (plain text) and a file handler (`JsonFormatter` for JSONL output to `session_directory / "agent_log.jsonl"`).
        *   `_list_tools() -> List[Callable]`:
            *   Iterates through attributes of `self` and collects all methods that have a `_tool_declaration` attribute (set by the `@tool` decorator).
            *   Raises `AgentError` if no tools are found.

    *   **Core Agent Loop & Prompts**:
        *   `run() -> str` (**Abstract**):
            *   Subclasses **must** implement this method. It contains the main operational logic of the agent (e.g., interacting with the game and model in a loop). The return value's purpose (string) should be defined by the implementing subclass (e.g., a final status message).
        *   `system_prompt() -> str` (**Abstract**):
            *   Subclasses **must** implement this to provide the initial system message/instructions to the AI model.
        *   `_get_prompt() -> str` (**Abstract**):
            *   Subclasses **must** implement this to generate the prompt to be sent to the AI model at each step, usually based on the current game state and objectives.

    *   **Tool Interaction**:
        *   `call_tool(tool_name: str, tool_args: Dict[str, Any]) -> str`:
            *   Retrieves the tool method by `tool_name` from `self`.
            *   Executes the tool method with `**tool_args`.
            *   Returns the result of the tool execution (as a string).

    *   **Session Management**:
        *   `_is_resumed() -> bool`:
            *   Checks if `session_directory` exists, is a directory, and is not empty.
            *   If not resuming, creates the `session_directory`.
        *   `save_session_state() -> None`:
            *   Saves agent-specific state (`_conversation_summary`, `max_steps`) and calls `self.model.save_state()` and `self.game.save_game()` to persist their states in the `session_directory`.
            *   State is saved to `agent_session_state.json`.
        *   `_load_session_state_instance(session_directory: Path) -> None`:
            *   Loads agent-specific state from `agent_session_state.json`.
            *   Calls `self.model = BaseModel.load_state(...)` and `self.game = BaseGame.load_game(...)` (Note: this implies base classes should have static `load_state`/`load_game` methods, or the actual load calls are more specific).
        *   `config_path(session_directory: Path) -> Path`: Returns path to the agent's session state file.
        *   `load_session_state(cls, session_directory: Path) -> "BaseAgent"` (**Class Method**):
            *   A factory method to load an agent instance from a saved session. It reads the config, instantiates the agent class (looked up via `_registry`), and then the instance loads its state.

    *   **Conversation & Context Management**:
        *   `new_conversation() -> None`:
            *   Calls `self.model.new_conversation()` to reset the model's history.
            *   Adds the system prompt and any initial summary to the model's conversation.
        *   `summarize_history() -> str`:
            *   Constructs a prompt asking the model to summarize the current conversation history (excluding previous summaries).
            *   Sends this prompt to the model (using a temporary, clean model instance or a special summarization call).
            *   Updates `self._conversation_summary` with the new summary from the model.
            *   Returns the new summary.
        *   `should_start_new_conversation() -> bool`:
            *   Checks if the model's current context length (`model.get_current_context_length()`) exceeds `model.max_context_length * self.context_threshold`.

    *   **Registries**:
        *   `model_registry: Dict`: A simple dictionary presumably for registering model classes by name.
        *   `_registry: Dict`: A simple dictionary for registering agent classes by name (used by `load_session_state`).
        *   `register_agent_class(cls: type[BaseAgent])`: A decorator function (defined globally in `base.py`) that registers an agent class in the `_registry` using its `__name__`.

### 2.4. `ColossalCaveAgent(BaseAgent)`

*   **Purpose**: A concrete agent implementation specialized for playing the "Colossal Cave Adventure" game.
*   **File**: `nomad/agents/colossal_cave.py`
*   **Inheritance**: Subclasses `BaseAgent` and is decorated with `@register_agent_class`.
*   **Key Constants**:
    *   `CONV_HISTORY_SUMMARY_MARKER`: Re-defines for clarity, same purpose.
    *   `NEXT_ACTION_PROMPT: str`: Default prompt asking the LLM for its next action and reasoning.
    *   `SYSTEM_PROMPT: str`: System prompt specific to playing Colossal Cave Adventure.

*   **Implemented Abstract Methods**:
    *   `system_prompt() -> str`: Returns `self.SYSTEM_PROMPT`.
    *   `initialize() -> None`:
        *   Calls `super().initialize()` (which sets up the model).
        *   Initializes `self.game = ColossalCaveGame(**self.config["game_config"])`.
        *   Calls `_initial_game_steps()` to get introductory game text and first room description.
        *   Adds this initial game context (`self._always_in_context`) to the model's conversation history.
        *   If not resuming, adds the first room description (`self._first_room_description`) to the history.
    *   `_get_prompt() -> str`: Returns `self.NEXT_ACTION_PROMPT`.
    *   `run() -> str`:
        *   Currently implemented as `return super().run()`.
        *   **Crucial Note**: Since `BaseAgent.run()` is abstract, this implementation will raise a `NotImplementedError`. A concrete run loop (managing interaction with the model and game, handling tool calls, checking for game end, etc.) needs to be implemented here for the agent to function.

*   **Key Helper Methods**:
    *   `_initial_game_steps() -> None`: (Return type is `None`, not `List[Tuple[str, str]]` as previously misinterpretated by me; it sets instance attributes).
        *   Starts a new game (`self.game._start_new_game()`).
        *   Sends "yes" and "help" commands to the game.
        *   Parses the output to store the game intro and help text in `self._always_in_context`, and the first room description in `self._first_room_description`.

*   **Tools**:
    *   `game_action(self, command: str) -> str`:
        *   Decorated with `@tool` and `@argument_descriptions(command="The text command to send to the game.")`.
        *   Takes a `command` string.
        *   Sends the command to `self.game.send_command(command)`.
        *   Returns the game's response string.

## 3. How to Use / Extend

*   **Creating a New Agent**:
    1.  Subclass `BaseAgent`.
    2.  Implement all abstract methods: `initialize()`, `system_prompt()`, `_get_prompt()`, and especially `run()`.
    3.  Define any game-specific or strategy-specific tools using the `@tool` decorator.
    4.  Decorate the new agent class with `@register_agent_class`.
*   **Agent Lifecycle**:
    1.  Instantiation: An agent class is instantiated with configuration and a session directory.
    2.  Initialization (`__init__` -> `initialize`): Game and AI model are set up. Session is loaded if resuming.
    3.  Execution (`run`): The agent enters its main operational loop.
    4.  Interaction: Within `run`, the agent gets prompts, queries the model, processes responses, potentially calls tools (like `game_action`), and updates game/internal state.
    5.  Context Management: The agent (or underlying `BaseAgent` mechanisms) monitors context length and triggers summarization if needed.
    6.  Session Persistence: `save_session_state` is called to save progress.
*   **Tool Mechanism**:
    *   The `@tool` decorator makes agent methods available to the LLM.
    *   `BaseModel` (e.g., `OpenAIModel`) formats these tools for the LLM API.
    *   When the LLM decides to use a tool, the agent's `call_tool` method executes it.
    *   The result is then typically fed back into the LLM's context for further reasoning. 