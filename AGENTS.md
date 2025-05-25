# Nomad Agent Architecture: Technical Overview

## 1. Introduction

Nomad is a system I built to learn a bit about agents. Nomad is an AI agent system interacting with text-based adventure games. It features a modular architecture that decouples game interaction logic, AI model interfacing, and agent decision-making processes. This design facilitates extensibility, allowing for the integration of new games, AI models, and agent strategies with minimal friction. The system is built with session persistence, robust logging, and a tool-based interaction paradigm. It currently implements an agent playing the game Colossal Cave, and supports OpenAI and Gemini models.

## 2. Core Components

The Nomad system is organized into three primary layers, a utility module, and a testing suite:

*   **`nomad.games`**: Handles the direct interaction with text-based games.
*   **`nomad.models`**: Provides an abstraction layer for various Large Language Models (LLMs).
*   **`nomad.agents`**: Contains the logic that orchestrates game play using an AI model.
*   **`nomad.utils`**: Offers shared utilities, primarily custom exceptions.
*   **`tests`**: Houses the unit and integration tests for all components.

### 2.1. Games Layer (`nomad.games`)

*   **Purpose**: To provide a standardized interface for different text-based adventure games.
*   **Key Abstraction**: `BaseGame` (Abstract Base Class)
    *   Defines the contract for all game implementations, including methods for initialization (`__init__`), sending commands (`send_command`), saving (`save_game`) and loading (`load_game`) game state, checking completion status (`is_finished`), and retrieving score (`get_score`) and detailed status (`get_status`).
*   **Concrete Implementation**: `ColossalCaveGame`
    *   Implements `BaseGame` for the "ColossalCave Adventure" game, using the `adventure` Python library.
    *   Manages game sessions, command parsing, and state tracking specific to Colossal Cave.

### 2.2. Models Layer (`nomad.models`)

*   **Purpose**: To abstract interactions with various LLMs, handling API calls, tool usage, context management, and token counting.
*   **Key Abstractions**:
    *   `BaseModel` (Abstract Base Class):
        *   Defines the interface for all LLM wrappers.
        *   Manages conversation history (`message_history`), token counting (`token_count`, `_get_token_calculator`), context length (`_max_context_length`), and tool formatting (`format_tools`).
        *   Abstract methods include model initialization (`_initialize_model_from_api`), response generation (`generate_response`), adding messages (`add_to_conversation`), and state persistence (`save_state`, `load_state`).
    *   `ToolDeclaration` (Dataclass):
        *   A structured way to define tools (functions) that the agent can make available to the LLM. Includes function reference, name, description, and argument specifications.
    *   `ModelResponse` (Dataclass):
        *   Encapsulates the response from an LLM, including the textual content, token usage, any tool calls requested by the LLM, and other metadata.
        *   Includes a `to_dict()` method for logging purposes.
*   **Concrete Implementation**: `OpenAIModel`
    *   Implements `BaseModel` to interface with OpenAI's API.
    *   Critically, this class is designed to also support Anthropic (Claude) and Google (Gemini) models by leveraging OpenAI-compatible SDK features or by adapting to their specific client libraries for initialization and token counting.
    *   Handles provider-specific API key management, client initialization, token calculation (`tiktoken` for OpenAI, specific client methods for Anthropic/Gemini), and formatting of `ToolDeclaration`s into the JSON schema required by the OpenAI API.
    *   Manages conversation history in the format expected by the chat completion APIs.
    *   Persists its state (config, history, token count) to JSON.
    *   **Model Registration**: `OpenAIModel` is automatically registered in the `model_registry` via `nomad.models.__init__.py`.

### 2.3. Agents Layer (`nomad.agents`)

*   **Purpose**: To embody the decision-making logic of the AI. The agent uses a model to understand the game state and decide on actions, then interacts with the game using the chosen action.
*   **Key Abstraction**: `BaseAgent` (Abstract Base Class)
    *   Provides the core framework for an agent.
    *   Manages the main interaction loop, session persistence (saving/loading agent state), logging (console and JSONL), tool discovery (methods decorated with `@tool`), and conversation history summarization to manage LLM context limits.
    *   Key methods:
        *   `__init__`: Initializes configuration, session directory, logging, tools, and calls `initialize`.
        *   `initialize` (abstract): Subclasses must implement to set up the specific game (`self.game`) and initialize the AI model (`self.model`) using `model_registry`.
        *   `system_prompt` (abstract): Subclasses define the initial system message for the LLM.
        *   `_get_prompt` (abstract): Subclasses define how to generate the user prompt for the LLM based on game state.
        *   `run` (abstract): Subclasses must implement the main operational loop of the agent.
        *   `@tool` decorator: Marks agent methods as available tools for the LLM. The decorator uses `inspect` to build a `ToolDeclaration`.
        *   `call_tool`: Executes a tool requested by the LLM.
        *   Session management: `save_session_state`, `load_session_state`.
        *   Conversation summarization: `summarize_history`, `should_start_new_conversation`.
*   **Concrete Implementation**: `ColossalCaveAgent`
    *   Implements `BaseAgent` for playing Colossal Cave Adventure.
    *   Provides a specific `system_prompt` and `_get_prompt` logic.
    *   Initializes `ColossalCaveGame`.
    *   Exposes a `game_action(command: str)` method as a `@tool` for the LLM to send commands to the game.
    *   **Agent Registration**: `ColossalCaveAgent` is automatically registered via the `@register_agent_class` decorator.

### 2.4. Utilities (`nomad.utils`)

*   **`exceptions.py`**: Defines a hierarchy of custom exceptions (`NomadError`, `GameError`, `ModelError`, `AgentError`, `ConfigurationError`, `SessionError`) for structured error handling throughout the application.
*   **`log_parsing.py`**: Provides utilities for parsing and formatting game logs into human-readable markdown format. Automatically generates `human-readable.log` files after each agent session.

## 3. Entry Point (`agent.py`)

The main entry point for the Nomad system is `agent.py`, which provides a command-line interface for running agents:

*   **Usage**: `python agent.py <session_directory> [config_file]`
*   **Features**:
    *   Supports both YAML and JSON configuration files
    *   Automatic session resumption when no config file is provided
    *   Comprehensive error handling and validation
    *   Verbose output option for debugging
    *   Graceful handling of interruptions
    *   Automatic generation of human-readable logs after completion
*   **Configuration Loading**: Validates configuration against required fields and loads appropriate agent and model classes
*   **Session Management**: Automatically detects existing sessions and resumes them, or creates new sessions with provided configuration

## 4. Configuration System

### 4.1. Configuration Schema (`config_schema.json`)

The configuration system has been updated to reflect the current architecture:

*   **Required Fields**: `agent_class`, `model_class`, `model_config`, `game_config`
*   **Model Configuration**: Supports `provider`, `model_name`, `max_tokens`, `temperature`, and optional `api_key`
*   **Game Configuration**: Includes `seed` for reproducible game initialization
*   **Agent Configuration**: Supports `max_steps` and `context_threshold` for controlling agent behavior

### 4.2. Example Configuration (`config_gemini_flash.yaml`)

A complete configuration example for running with Gemini Flash 1.5:

```yaml
agent_class: "ColossalCaveAgent"
max_steps: 10
context_threshold: 0.8

model_class: "OpenAIModel"
model_config:
  provider: "gemini"
  model_name: "gemini-1.5-flash"
  max_tokens: 1000
  temperature: 0.7
  # API key can be set via GEMINI_API_KEY environment variable

game_config:
  seed: 42
```

## 5. Interaction Flow (Complete Agent Step)

1.  **Agent Initialization**: The agent is created via `agent.py` with configuration and session directory
2.  **Session Detection**: System checks for existing session and either resumes or starts fresh
3.  **Component Setup**: Agent initializes game, model (with tools), and logging systems
4.  **Main Loop**: The agent's `run()` method executes the following cycle:
    *   **Step Counting**: Tracks current step against `max_steps` limit
    *   **Game State Check**: Verifies if game is finished and handles completion
    *   **Context Management**: Monitors conversation length and triggers summarization if needed
    *   **Prompt Generation**: Creates context-aware prompt including game status
    *   **Model Interaction**: Sends prompt to LLM and receives response
    *   **Tool Execution**: Processes any tool calls (e.g., `game_action`) requested by the LLM
    *   **State Persistence**: Periodically saves session state
    *   **Error Handling**: Manages exceptions and maintains system stability
5.  **Session Completion**: Final state save, result reporting, and automatic generation of human-readable log

## 6. Registration System

### 6.1. Model Registration

Models are automatically registered when the `nomad.models` package is imported:

```python
# In nomad/models/__init__.py
from ..agents.base import model_registry
from .openai import OpenAIModel

model_registry["OpenAIModel"] = OpenAIModel
```

### 6.2. Agent Registration

Agents are registered using the `@register_agent_class` decorator:

```python
@register_agent_class
class ColossalCaveAgent(BaseAgent):
    # Implementation
```

## 7. Testing (`tests/`)

*   The `tests` directory mirrors the structure of the `nomad` package.
*   It contains unit and integration tests for agents, games, and models.
*   `conftest.py` manages test execution, notably providing a `--api-test` flag to selectively run tests that make real API calls (marked with `@pytest.mark.api_test`).

## 8. Recent Updates

### 8.1. Completed Implementation

*   **`agent.py`**: Fully implemented command-line interface with configuration loading, session management, and error handling
*   **`ColossalCaveAgent.run()`**: Complete implementation of the main agent loop with comprehensive game interaction logic
*   **Model Registration**: Automatic registration of `OpenAIModel` in the model registry
*   **Configuration Schema**: Updated to reflect current architecture and remove unused fields

### 8.2. Enhanced Features

*   **Gemini Flash 1.5 Support**: Added `gemini-1.5-flash` to the context length mapping with 1M token support
*   **ModelResponse.to_dict()**: Added method for structured logging of model responses
*   **Comprehensive Error Handling**: Enhanced error handling throughout the system with specific exception types
*   **Session Persistence**: Robust session saving and loading with automatic state restoration

### 8.3. Configuration Examples

*   **`config_gemini_flash.yaml`**: Ready-to-use configuration for Gemini Flash 1.5 with 10 steps
*   **Environment Variable Support**: API keys can be set via environment variables (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`)

### 8.4. Log Parsing

*   **Automatic Log Generation**: After each agent session completes, a `human-readable.log` file is automatically generated in the session directory
*   **Markdown Format**: The log includes run parameters, game unfolding with agent actions, game responses, and state changes
*   **Conversation Summaries**: When the agent summarizes conversation history to manage context length, the summary is included in the markdown logs at the point where it occurs in the timeline
*   **Integration**: Log parsing functionality has been moved from standalone `parse_logs.py` to `nomad.utils.log_parsing` module for better integration

The system is now fully functional and ready for use with the provided configuration examples.

# API Rate Limiting

You can now limit the number of LLM API calls per minute using the `--max-api-call-rate` command line argument to `agent.py`.

## Usage

```
python agent.py <session_directory> <config_file> --max-api-call-rate 30
```

This will ensure that no more than 30 API calls are made per minute (i.e., at least 2 seconds between calls). The value is passed to the model config as `max_api_call_rate` and enforced at the model level.

- If not set, no rate limiting is applied.
- If set, the agent will automatically sleep between calls as needed.

## Configuration

You can also set this in your config YAML/JSON under `model_config`:

```yaml
model_config:
  provider: "openai"
  model_name: "gpt-4"
  max_api_call_rate: 10  # 10 calls per minute
```

## Implementation Notes
- The rate limiting is enforced in the model layer, so it works for all agent/game/model combinations.
- See `nomad/models/base.py` for the implementation details.

## Changelog

### [Unreleased]
- **Test Suite Fixes**: Fixed all failing tests by resolving mock isolation issues in the test suite. The main issue was improper patching in agent tests that caused mock objects to leak into game tests. Fixed by:
  - Correcting patch targets to use the proper import paths (`nomad.agents.colossal_cave.ColossalCaveGame` instead of `nomad.games.colossal_cave.ColossalCaveGame`)
  - Converting `@patch` decorators to context managers (`with patch()`) for better cleanup
  - Removing class-level mock modifications that persisted across tests
  - Updating test configuration to use correct `ColossalCaveGame` constructor parameters
  - All 37 tests now pass successfully
- Logging is now structured: session management (stop/resume/save/load) messages are logged under `session_management`, agent prompts under `agent_prompt`, and game output under `game_output`.
- Initial game output is not repeated in the log when resuming a session.
- Fixed duplication of `self._always_in_context` in model conversation history when resuming an agent session. The context is now only added during new session initialization, not during resume.
