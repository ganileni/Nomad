# `nomad.models` Package: Technical Documentation

This document provides a detailed technical explanation of the classes and methods within the `nomad.models` package, intended for LLM agent understanding.

## 1. Overview

The `nomad.models` package provides an abstraction layer for interacting with various Large Language Models (LLMs). It defines a common interface for models, handles API communications, manages tool declarations and usage, tracks token counts, and controls conversation history. This allows the core agent to be independent of the specific LLM provider being used.

## 2. Key Data Structures

*   **File**: `nomad/models/base.py`

    ### 2.1. `ModelResponse` (Dataclass)
    *   **Purpose**: Encapsulates all relevant information received from an AI model after a request.
    *   **Attributes**:
        *   `text: str`: The primary textual content of the model's response.
        *   `usage: Optional[Dict[str, Any]]`: A dictionary containing token usage statistics (e.g., `prompt_tokens`, `completion_tokens`, `total_tokens`). Structure may vary by LLM provider.
        *   `metadata: Optional[Dict[str, Any]]`: Any additional metadata returned by the model (e.g., finish reasons, model ID).
        *   `tool_usage: Optional[Dict[str, Any]]`: Information about any tool(s) the model has requested to use. For OpenAI, this often includes a list of `tool_calls`, each with an `id`, `type` (`function`), and `function` (name and arguments string).

    ### 2.2. `ToolDeclaration` (Dataclass)
    *   **Purpose**: A structured representation of a tool (callable function) that an agent makes available to the LLM. This declaration is used by model classes to format tool information for the respective LLM APIs.
    *   **Attributes**:
        *   `function: Callable`: A direct reference to the Python function that implements the tool.
        *   `name: str`: The name of the tool, which the LLM will use to refer to it. Typically the function's `__name__`.
        *   `description: str`: A natural language description of what the tool does, its purpose, and when to use it. Typically the function's docstring.
        *   `arguments: Optional[Dict[str, Any]]`: A dictionary describing the tool's parameters.
            *   Keys are argument names (strings).
            *   Values are descriptions of each argument (strings). The `@tool` decorator in `nomad.agents.base` infers this from type hints or `@argument_descriptions`.
        *   `required: Optional[List[str]]`: A list of argument names that are mandatory for the tool to function.

## 3. Core Classes

### 3.1. `BaseModel(ABC)`

*   **Purpose**: An abstract base class defining the standard interface for all AI model wrappers in the Nomad system.
*   **File**: `nomad/models/base.py`
*   **Key Attributes**:
    *   `model_config: Dict[str, Any]`: Configuration specific to the model instance (e.g., model name/ID, API key, provider-specific settings).
    *   `token_count: int`: Running total of tokens used in the current conversation (can be an estimate or exact, depending on implementation).
    *   `token_calculator: Callable`: A function that takes text and returns the number of tokens. Set by `_get_token_calculator()`.
    *   `tools: Optional[Any]`: Formatted tool declarations suitable for the specific model's API. Set by `format_tools()`.
    *   `system_prompt: Optional[str]`: The system message to guide the model's behavior.
    *   `_max_context_length: int`: The maximum number of tokens the model can handle in its context window. Set by `get_max_context_length_from_api()`.
    *   `message_history: Optional[List[Dict[str, Any]]]`: A list storing the conversation history in a format suitable for the model's API (e.g., list of `{"role": "user/assistant/tool", "content": "..."}` dictionaries for OpenAI).

*   **Key Methods**:

    *   **Initialization & Configuration**:
        *   `__init__(self, model_config: Dict[str, Any], tools: Optional[List[ToolDeclaration]] = None, system_prompt: Optional[str] = None)`:
            *   Stores `model_config` and `system_prompt`.
            *   Calls `_get_token_calculator()` (abstract) to get the token counting function.
            *   Calls `format_tools(tools)` (abstract) to prepare tools for the model API.
            *   Calls `_initialize_model_from_api()` (abstract) for provider-specific setup.
            *   Calls `get_max_context_length_from_api()` (abstract) to fetch context window size.
            *   Initializes `message_history` (usually to `None` or an empty list, `new_conversation` finalizes it).
        *   `_initialize_model_from_api(self) -> None` (**Abstract**): Subclasses must implement to set up the actual API client (e.g., `openai.OpenAI`) and perform any other necessary initialization using `self.model_config` and `self.tools`.
        *   `_get_token_calculator(self) -> Callable` (**Abstract**, but `pass` in base): Subclasses must return a function `(str) -> int` that calculates token count for a given text string, specific to the model/provider.
        *   `format_tools(self, tools: Optional[List[ToolDeclaration]]) -> Any` (**Abstract**): Subclasses must implement to convert a list of `ToolDeclaration` objects into the specific format required by their API (e.g., OpenAI's JSON schema for functions/tools).
        *   `get_max_context_length_from_api(self) -> int` (**Abstract**): Subclasses must implement to determine the maximum context token limit for the configured model, usually by querying an API or using a hardcoded map.

    *   **Conversation Management**:
        *   `new_conversation(self) -> None`: Resets `self.token_count` to 0 and `self.message_history` to an empty list. Subclasses may extend this to add initial messages like the system prompt.
        *   `add_to_conversation(self, role: str, content: str, tool_call_id: Optional[str] = None, tool_name: Optional[str] = None) -> None` (**Abstract**): Subclasses must implement to add a message (from user, assistant, or tool) to `self.message_history` in the correct API format and update `self.token_count`.
        *   `add_to_token_count(self, count: int) -> None`: Simple utility to increment `self.token_count`.

    *   **Response Generation**:
        *   `_get_response_from_api(self, prompt: str) -> ModelResponse` (**Abstract**, but `pass` in base): Intended to be the core method that makes the actual API call with the current `self.message_history` (often after adding the new `prompt`). Subclasses must implement this to interact with their specific LLM API and return a `ModelResponse`.
        *   `generate_response(self, prompt: str) -> ModelResponse` (**Abstract**, but base provides a template):
            *   The primary method called by agents to get a response.
            *   The base implementation calls `self._get_response_from_api(prompt)` and then updates `self.token_count` using `response.usage`. Subclasses often override this to manage the conversation history directly (e.g., adding `prompt` to history before calling API).

    *   **Context Length Management**:
        *   `get_current_context_length(self) -> int`: Returns `self.token_count`. Subclasses might provide a more accurate calculation by re-tokenizing the entire `self.message_history`.
        *   `max_context_length(self) -> int` (**Property**): Returns `self._max_context_length`. Raises `ModelError` if not initialized.
        *   `is_context_full(self, threshold: float = 0.8) -> bool`: Checks if `get_current_context_length()` is >= `_max_context_length * threshold`.

    *   **State Persistence**:
        *   `save_state(self, path: Path) -> None` (**Abstract**): Subclasses must implement to save the model's current state (e.g., `model_config`, `message_history`, `token_count`) to the given file path.
        *   `load_state(cls, path: Path) -> "BaseModel"` (**Abstract Class Method**): Subclasses must implement to load a model instance from a saved state file.

### 3.2. `OpenAIModel(BaseModel)`

*   **Purpose**: A concrete implementation of `BaseModel` for interacting with OpenAI models (GPT series) and, by extension, Anthropic (Claude) and Google (Gemini) models via OpenAI-compatible API interfaces or specific client libraries for certain functionalities like token counting.
*   **File**: `nomad/models/openai.py`
*   **Key Attributes**:
    *   `client: openai.OpenAI`: The OpenAI API client instance.
    *   `_anthropic_client: anthropic.Anthropic`: Client for Anthropic (used for token counting if provider is "anthropic").
    *   `_gemini_model: genai.GenerativeModel`: Client for Gemini (used for token counting if provider is "gemini").
    *   `MODEL_MAX_CONTEXT_LENGTHS: Dict[str, int]`: A static dictionary mapping various model names (OpenAI, Anthropic, Gemini) to their maximum context token lengths.

*   **Implemented/Overridden Methods**:

    *   `_initialize_model_from_api(self) -> None`:
        *   Determines provider ("openai", "anthropic", "gemini") from `model_config`.
        *   Retrieves API key from `model_config` or environment variables (e.g., `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`).
        *   Initializes `self.client = openai.OpenAI(api_key=api_key, base_url=...)`. The `base_url` is set from `openai_api_base_urls` if the provider is not "openai".
        *   If provider is "gemini", configures `genai` and creates `self._gemini_model`.
        *   If provider is "anthropic", creates `self._anthropic_client`.
    *   `_get_token_calculator(self) -> Callable`:
        *   Returns a token counting function based on the provider:
            *   "openai": Uses `tiktoken.encoding_for_model(model_name).encode()`
            *   "anthropic": Uses `self._anthropic_client.count_tokens()`
            *   "gemini": Uses `self._gemini_model.count_tokens()`
            *   Fallback: A rough estimate (`len(text.split()) * 1.3`).
    *   `format_tools(self, tools: Optional[List[ToolDeclaration]]) -> Optional[List[Dict[str, Any]]] `:
        *   Converts `List[ToolDeclaration]` into the JSON schema format required by the OpenAI API's `tools` parameter (type: "function", with name, description, and parameters schema). Assumes all tool arguments are strings for simplicity in the schema.
    *   `get_max_context_length_from_api(self) -> int`:
        *   Looks up the model name (and provider-prefixed model name) in `self.MODEL_MAX_CONTEXT_LENGTHS`.
        *   Returns the found length or a default (4096) with a warning if not found.
    *   `_get_response_from_api(self, prompt: str) -> ModelResponse`:
        *   **Note**: The `prompt` argument is not directly used here; this method expects the full conversation to be in `self.message_history`. The `generate_response` method is responsible for adding the latest user prompt to history before calling this.
        *   Ensures `self.client` is initialized and `self.message_history` exists.
        *   Makes a call to `self.client.chat.completions.create()` using:
            *   `model`: `self.model_config.get("model_name")`
            *   `messages`: `self.message_history`
            *   `max_tokens`, `temperature`: from `self.model_config`
            *   `tools`: `self.tools` (the formatted tools)
            *   `tool_choice`: "auto"
        *   Parses the API response to create and return a `ModelResponse` object, populating `text`, `tool_usage` (extracting tool calls, their IDs, names, and argument strings), and `usage` (token counts from the API response).
    *   `generate_response(self, prompt: str) -> ModelResponse`:
        *   Adds the user `prompt` to `self.message_history` with role "user".
        *   Calls `self._get_response_from_api(prompt)` (though `prompt` isn't used by that method directly, history is).
        *   If the response contains text, adds this assistant response to `self.message_history`.
        *   If the response contains tool calls, adds these to `self.message_history` as assistant messages with `tool_calls`.
        *   Returns the `ModelResponse`.
    *   `new_conversation(self) -> None`:
        *   Calls `super().new_conversation()`.
        *   If `self.system_prompt` exists, adds it as the first message in `self.message_history` and updates token count.
    *   `add_to_conversation(self, role: str, content: str, tool_call_id: Optional[str] = None, tool_name: Optional[str] = None) -> None`:
        *   Constructs a message dictionary in OpenAI format.
            *   For `role="tool"`: includes `tool_call_id` and `name=tool_name`.
        *   Appends message to `self.message_history`.
        *   Updates `self.token_count` by tokenizing the `content` (and `tool_name` if applicable).
    *   `get_current_context_length(self) -> int`:
        *   Calculates the total token count by summing the tokens for each message in `self.message_history` using `self.token_calculator`. This provides a more accurate count than relying solely on `self.token_count` if history is manipulated or if API responses provide exact numbers that aren't perfectly aligned with incremental counts.
    *   `save_state(self, path: Path) -> None`:
        *   Saves `model_config`, `message_history` (if any), and `token_count` to a JSON file at `path`.
    *   `load_state(cls, path: Path) -> OpenAIModel`:
        *   Class method. Loads data from the JSON file at `path`.
        *   Creates a new `OpenAIModel` instance using the loaded `model_config` and `system_prompt` (extracted from history or config).
        *   Restores `message_history` and `token_count` to the instance.
        *   Returns the re-initialized model.

## 4. How to Use / Extend

*   **Using a Model**:
    *   An agent's `initialize` method typically creates a model instance (e.g., `OpenAIModel`) with configuration (model name, API keys, etc.), a list of `ToolDeclaration`s, and a system prompt.
    *   The agent calls `model.generate_response(prompt_string)` to get an LLM response.
    *   The agent adds subsequent messages (user, tool responses) using `model.add_to_conversation(...)`.
    *   Context length is managed by checking `model.is_context_full()` and potentially triggering summarization in the agent, then `model.new_conversation()` followed by adding the summary.
*   **Adding a New Model Provider**:
    1.  Create a new class inheriting from `BaseModel`.
    2.  Implement all abstract methods, handling the specific API details of the new provider for:
        *   Client initialization (`_initialize_model_from_api`).
        *   Token calculation (`_get_token_calculator`).
        *   Tool formatting (`format_tools`) if the provider supports tools.
        *   Fetching max context length (`get_max_context_length_from_api`).
        *   Making API calls and parsing responses (`_get_response_from_api`, `generate_response`).
        *   Managing conversation history (`add_to_conversation`, `new_conversation`).
        *   Saving and loading state (`save_state`, `load_state`).
    3.  Add any necessary provider-specific configuration options and API key handling.
    4.  Register the model in the `model_registry` (in `nomad/agents/base.py` or a similar central place) so agents can select it via configuration. 