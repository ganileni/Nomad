import openai # type: ignore
import os
import json
from typing import Dict, Any, List, Optional, Callable, cast
import tiktoken
import anthropic # type: ignore
import google.generativeai as genai # type: ignore
from pathlib import Path

from .base import BaseModel, ModelResponse, ToolDeclaration
from ..utils.exceptions import ModelError

openai_api_base_urls = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/",
    "anthropic": "https://api.anthropic.com/v1",
}

class OpenAIModel(BaseModel):
    """
    Model wrapper for OpenAI, Anthropic, and Gemini (via OpenAI compatible SDKs).
    """
    # Source: https://platform.openai.com/docs/models/overview
    # and respective provider documentations for context lengths
    # These might need updating as models evolve.
    # TODO: Automatically generated. check these numbers manually.
    MODEL_MAX_CONTEXT_LENGTHS = {
        # OpenAI
        "gpt-4": 8192,
        "gpt-4o-mini": 128_000, # checked manually
        "gpt-4-0613": 8192,
        "gpt-4-32k": 32768,
        "gpt-4-32k-0613": 32768,
        "gpt-4-turbo-preview": 128000,
        "gpt-4-1106-preview": 128000, # Alias for gpt-4-turbo-preview
        "gpt-4-0125-preview": 128000, # Alias for gpt-4-turbo-preview
        "gpt-4-vision-preview": 128000, # Includes image capabilities, text context is 128k
        "gpt-3.5-turbo-0125": 16385,
        "gpt-3.5-turbo": 16385, # Often defaults to 16k, but some versions are 4k. Check specific deployment.
        "gpt-3.5-turbo-1106": 16385,
        "gpt-3.5-turbo-instruct": 4096, # Instruct model
        "gpt-3.5-turbo-0613": 4096, # Legacy, to be deprecated
        "gpt-3.5-turbo-16k-0613": 16385, # Legacy, to be deprecated

        # Anthropic (Claude models via OpenAI SDK compatibility)
        # Source: https://docs.anthropic.com/claude/reference/selecting-a-model
        "claude-3-opus-20240229": 200000,
        "claude-3-sonnet-20240229": 200000,
        "claude-3-haiku-20240307": 200000,
        "claude-2.1": 200000,
        "claude-2.0": 100000,
        "claude-instant-1.2": 100000,
        # Older models, if still accessible via compatibility layer
        "claude-2": 100000, 
        "claude-instant-1": 100000,

        # Gemini (Models available via OpenAI SDK compatibility if supported)
        # Source: https://ai.google.dev/models/gemini (Look for "Model Info" & context windows)
        # Note: Gemini API docs usually specify input token limits, not just total context.
        # The OpenAI compatibility layer might have its own interpretation or limits.
        "gemini-pro": 30720, # Text (input) + 2048 (output)
        "gemini-1.0-pro": 30720, # Alias
        "gemini-1.5-pro-latest": 1048576, # Up to 1M tokens
        "gemini-1.5-flash": 1048576, # Gemini 1.5 Flash also has 1M token context
        "gemini-pro-vision": 12288, # Text (input) + 4096 (output) for vision tasks. Text-only might differ.
        "gemini-2.5-flash": 1_048_576, # Checked manually
        # Add other Gemini models as they become available/confirmed with OpenAI SDK layer
    }

    def __init__(self, model_config: Dict[str, Any], tools: Optional[List[ToolDeclaration]] = None, system_prompt: Optional[str] = None):
        self.client = None
        self._anthropic_client = None # For token counting
        self._gemini_model = None # For token counting
        super().__init__(model_config, tools, system_prompt)

    def _initialize_model_from_api(self) -> None:
        """
        Initialize the model from the API based on provider.
        This method is called *after* __init__ in the BaseModel lifecycle.
        """
        provider = self.model_config.get("provider", "openai").lower()
        api_key = self.model_config.get("api_key")

        if not api_key:
            # Try to get from environment variables based on provider
            if provider == "openai":
                api_key = os.environ.get("OPENAI_API_KEY")
            elif provider == "anthropic":
                api_key = os.environ.get("ANTHROPIC_API_KEY")
            elif provider == "gemini":
                api_key = os.environ.get("GEMINI_API_KEY") # Or GOOGLE_API_KEY
                if not api_key:
                    api_key = os.environ.get("GOOGLE_API_KEY")
            
            if not api_key:
                raise ModelError(f"API key not found in config or environment variables for provider {provider}.")
            self.model_config["api_key"] = api_key

        base_url = None
        if provider != "openai":
            base_url = openai_api_base_urls.get(provider)
            if not base_url:
                raise ModelError(f"Unsupported provider: {provider} or missing base URL.")

        try:
            self.client = openai.OpenAI(api_key=api_key, base_url=base_url)
            # Initialize token counting clients here as well, after main client is set up.
            if provider == "gemini":
                genai.configure(api_key=api_key)
                self._gemini_model = genai.GenerativeModel(self.model_config.get("model_name"))
            elif provider == "anthropic":
                self._anthropic_client = anthropic.Anthropic(api_key=api_key)

        except Exception as e:
            raise ModelError(f"Failed to initialize OpenAI client for provider {provider}: {e}")

    def _get_token_calculator(self) -> Callable:
        """
        Get the token calculator function.
        Clients for token counting are initialized in _initialize_model_from_api.
        The returned function assumes those clients exist when called.
        """
        provider = self.model_config.get("provider", "openai").lower()
        model_name = self.model_config.get("model_name")
        # api_key = self.model_config.get("api_key") # No longer needed here

        if provider == "openai":
            try:
                encoding = tiktoken.encoding_for_model(model_name)
                return lambda text: len(encoding.encode(text))
            except KeyError:
                print(f"Warning: Model {model_name} not found in tiktoken, using gpt-3.5-turbo encoding as fallback for token counting.")
                encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
                return lambda text: len(encoding.encode(text))

        elif provider == "anthropic":
            def count_tokens_anthropic(text: str) -> int:
                if not self._anthropic_client:
                     # This case should ideally not happen if _initialize_model_from_api runs first
                     # but handling defensively.
                     # If it does, it means _get_token_calculator was called before initialization.
                     raise ModelError("Anthropic client not initialized for token calculation.")
                client = cast(anthropic.Anthropic, self._anthropic_client)
                return client.count_tokens(text, model=model_name)
            return count_tokens_anthropic

        elif provider == "gemini":
            def count_tokens_gemini(text: str) -> int:
                if not self._gemini_model:
                     # Defensive check
                     raise ModelError("Gemini model not initialized for token calculation.")
                model = cast(genai.GenerativeModel, self._gemini_model)
                response = model.count_tokens(text)
                return response.total_tokens
            return count_tokens_gemini

        else:
            print(f"Warning: No specific token calculator for provider {provider}. Using rough estimate.")
            return lambda text: int(len(text.split()) * 1.3)

    def format_tools(self, tools: Optional[List[ToolDeclaration]]) -> Optional[List[Dict[str, Any]]]:
        """
        Format tools for OpenAI API.
        """
        if not tools:
            return None
        
        formatted_tools = []
        for tool_decl in tools:
            function_params = {
                "type": "object",
                "properties": {},
                "required": tool_decl.required or [],
            }
            if tool_decl.arguments:
                for arg_name, arg_desc in tool_decl.arguments.items():
                    # Assuming all arguments are strings for simplicity here.
                    # Real implementation might need type inference or explicit type in ToolDeclaration
                    function_params["properties"][arg_name] = {
                        "type": "string", 
                        "description": arg_desc
                    }
            
            formatted_tools.append({
                "type": "function",
                "function": {
                    "name": tool_decl.name,
                    "description": tool_decl.description,
                    "parameters": function_params,
                },
            })
        return formatted_tools

    def get_max_context_length_from_api(self) -> int:
        """
        Get the maximum context length for the model.
        Uses a hardcoded map for now. Providers might offer API endpoints for this in the future.
        """
        model_name = self.model_config.get("model_name")
        provider = self.model_config.get("provider", "openai").lower()

        # Try provider-specific key first if model names might clash (e.g. "custom-model" for openai vs anthropic)
        provider_model_key = f"{provider}:{model_name}"
        if provider_model_key in self.MODEL_MAX_CONTEXT_LENGTHS:
            return self.MODEL_MAX_CONTEXT_LENGTHS[provider_model_key]
        
        if model_name in self.MODEL_MAX_CONTEXT_LENGTHS:
            return self.MODEL_MAX_CONTEXT_LENGTHS[model_name]
        else:
            # TODO: should raise error instead of using a default
            # Fallback for unknown models - try to infer or use a default
            # This is a common default, but not always accurate.
            default_length = 4096 
            print(f"Warning: Max context length for model {model_name} (provider: {provider}) not found. Using default: {default_length}.")
            return default_length

    def _get_response_from_api(self, prompt: str) -> ModelResponse:
        """
        Get a response from the model using the OpenAI SDK compatible API.
        """
        if not self.client:
            raise ModelError("Client not initialized.")
        if self.message_history is None: # Should be initialized by new_conversation
             self.new_conversation()
        
        # Add user prompt to history
        current_messages = list(self.message_history) # type: ignore
        current_messages.append({"role": "user", "content": prompt})

        model_name = self.model_config.get("model_name")
        max_tokens = self.model_config.get("max_tokens") # Default max response tokens
        temperature = self.model_config.get("temperature")
        provider = self.model_config.get("provider", "openai").lower()

        try:
            # Prepare arguments for the API call
            api_args = {
                "model": model_name,
                "messages": current_messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            if self.tools:
                api_args["tools"] = self.tools
                api_args["tool_choice"] = "auto" # Let the model decide if it wants to use a tool
            
            # Handle provider-specific adjustments based on documentation
            # Anthropic with OpenAI SDK: system prompt is handled by hoisting, no special 'thinking' param here
            # TODO: Gemini with OpenAI SDK: system prompt handling might differ, check compatibility docs.
            # The OpenAI SDK should abstract most of this if compatibility is well-implemented.

            api_response = self.client.chat.completions.create(**api_args) # type: ignore

            response_text = api_response.choices[0].message.content
            tool_calls_data = None
            raw_tool_calls = api_response.choices[0].message.tool_calls

            if raw_tool_calls:
                tool_calls_data = []
                assistant_messages_for_history = [] # Store tool call requests and responses for history
                
                # Add the assistant message that contains the tool_calls request to history
                assistant_message_with_tool_request = {
                    "role": "assistant", 
                    "content": response_text, # Could be None if only tool_calls are present
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": tc.type,
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments}
                        }
                        for tc in raw_tool_calls
                    ]
                }
                assistant_messages_for_history.append(assistant_message_with_tool_request)

                for tool_call in raw_tool_calls:
                    if tool_call.type == "function":
                        tool_name = tool_call.function.name
                        try:
                            tool_args = json.loads(tool_call.function.arguments)
                        except json.JSONDecodeError as e:
                            raise ModelError(f"Failed to parse tool arguments for {tool_name}: {e}. Arguments: {tool_call.function.arguments}")
                        
                        tool_calls_data.append({
                            "id": tool_call.id,
                            "name": tool_name,
                            "arguments": tool_args
                        })
                        # Note: Actual tool execution happens in the Agent, not here.
                        # The model just indicates *which* tool to call and with what args.
                        # For history, we might add a message from role 'tool' with the result later.

            # Update message history
            # User message was already added to 'current_messages' before API call.
            # Now add assistant's response (text and/or tool calls).
            self.message_history.append({"role": "user", "content": prompt}) # type: ignore
            if response_text or raw_tool_calls: # Add assistant message if it has content or tool calls
                assistant_msg_for_history = {"role": "assistant", "content": response_text}
                if raw_tool_calls:
                    # Store structured tool_calls as per OpenAI spec for history
                    assistant_msg_for_history["tool_calls"] = [
                        {"id": tc.id, "type": tc.type, "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                        for tc in raw_tool_calls
                    ]
                self.message_history.append(assistant_msg_for_history) # type: ignore

            usage_data = {
                "prompt_tokens": api_response.usage.prompt_tokens if api_response.usage else 0,
                "completion_tokens": api_response.usage.completion_tokens if api_response.usage else 0,
                "total_tokens": api_response.usage.total_tokens if api_response.usage else 0,
            }

            return ModelResponse(
                text=response_text,
                usage=usage_data,
                tool_usage=tool_calls_data,
                metadata={"raw_response": api_response.model_dump()} # Save full response for debugging
            )

        except openai.APIError as e:
            raise ModelError(f"OpenAI API error for provider {provider}, model {model_name}: {e}")
        except Exception as e:
            raise ModelError(f"Error generating response for provider {provider}, model {model_name}: {e}")

    def _generate_response_impl(self, prompt: str) -> ModelResponse:
        """
        Generate a response from the model.
        Updates the token count.
        """
        if self.message_history is None:
            self.new_conversation()
        
        response = self._get_response_from_api(prompt)
        
        # Update token count based on actual usage returned by API
        # This is more accurate than manual calculation for the whole exchange.
        if response.usage:
            # If system prompt was part of the actual API call (depends on how message_history is built)
            # its tokens would be in prompt_tokens. If not, it needs to be added separately if it's always prepended.
            # For OpenAI, system prompt is the first message in 'messages'.
            # Here, we sum up based on what API returns. It's usually inclusive.
            self.token_count = response.usage.get("total_tokens", 0) 
            # A more granular way, if total_tokens is not always reliable or for detailed tracking:
            # self.add_to_token_count(response.usage.get("prompt_tokens", 0)) # count of context + new prompt
            # self.add_to_token_count(response.usage.get("completion_tokens", 0)) # count of response
        else:
            # TODO: does this ever happen? Could it happen? if not, it should be removed.
            # Fallback if usage is not available (should not happen with standard OpenAI API)
            # Re-calculate manually (less accurate for completion)
            calculated_prompt_tokens = self.token_calculator(prompt)
            for msg in self.message_history[:-1]: # all but the last user prompt (already counted)
                if isinstance(msg.get("content"), str):
                    calculated_prompt_tokens += self.token_calculator(msg["content"])
            self.add_to_token_count(calculated_prompt_tokens)
            if response.text:
                self.add_to_token_count(self.token_calculator(response.text))
            # Add tokens for tool calls if any (this is a rough estimate)
            if response.tool_usage:
                for tc in response.tool_usage:
                    self.add_to_token_count(self.token_calculator(json.dumps(tc)))
        
        return response

    def generate_response(self, prompt: str) -> ModelResponse:
        """
        Generate a response from the model with rate limiting support.
        """
        return super().generate_response(prompt)

    def new_conversation(self) -> None:
        """
        Initialize a fresh conversation.
        """
        super().new_conversation() # Resets token_count and message_history to empty list
        if self.system_prompt:
            # Anthropic & Gemini (via OpenAI SDK) expect system prompt as the first message if used.
            # OpenAI also handles it this way.
            self.message_history.append({"role": "system", "content": self.system_prompt})
            # self.add_to_token_count(self.token_calculator(self.system_prompt)) # Account for system prompt tokens
            # Deferring token count update to generate_response to use API returned values

    def add_to_conversation(self, role: str, content: str, tool_call_id: Optional[str] = None, tool_name: Optional[str] = None) -> None:
        """
        Add a message to the conversation history.
        Used for adding user, assistant, or tool responses.
        """
        if self.message_history is None:
            self.new_conversation()

        if role == "tool":
            if not content:
                raise ModelError("content is required for tool role messages.")
            message = {
                "role": "tool",
                "tool_name": tool_name,
                "tool_call_id": tool_call_id,
                "content": content # Result of the tool call
            }
            # The 'name' field for tool role messages is not standard in OpenAI's current ChatCompletion API for tool results.
            # It was part of the legacy function calling. If needed for a specific provider via OpenAI SDK, 
            # it might be passed in `content` or a custom field if their compatibility layer supports it.
            # For now, sticking to `tool_call_id` and `content`.
        else:
            message = {"role": role, "content": content}
        
        self.message_history.append(message) # type: ignore
        # Deferring token count update to generate_response as it will recalculate based on API response
        # If we want to track it live: self.add_to_token_count(self.token_calculator(content))

    # TODO: is it the right implementation? shouldn't this just return self.token_count?
    def get_current_context_length(self) -> int:
        """
        Get the current context length by summing tokens of all messages in history.
        This provides a more accurate count than just `self.token_count` before an API call
        if messages were added via `add_to_conversation` without immediate API interaction.
        `self.token_count` is primarily updated *after* an API call with `usage` data.
        """
        if self.message_history is None:
            return 0
        
        current_length = 0
        for message in self.message_history:
            # Content can be a list for multimodal messages, but here we assume string content primarily
            # or tool_calls which also contribute to tokens.
            if isinstance(message.get("content"), str):
                current_length += self.token_calculator(message.get("content",""))
            
            # Account for tokens from tool calls (both requests and responses)
            # This is a simplification; actual tokenization of tool call structures is complex.
            if "tool_calls" in message: # Assistant message requesting tool calls
                for tc in message["tool_calls"]:
                    current_length += self.token_calculator(json.dumps(tc))
            if message.get("role") == "tool": # Tool execution result
                # Content is already handled above. tool_call_id also takes some tokens.
                current_length += self.token_calculator(message["content"])

        return current_length 

    # TODO: implement save_state and load_state
    def save_state(self, path: Path) -> None:
        """
        Save the model state to a file.
        """
        state = {
            "model_config": self.model_config,
            "system_prompt": self.system_prompt,
            "message_history": self.message_history,
            "tools": self.tools  # Save the tools as well
        }
        with path.open("w") as f:
            json.dump(state, f, indent=4)

    @classmethod
    def load_state(cls, path: Path) -> "BaseModel":
        """
        Load the model state from a file.
        """
        with path.open("r") as f:
            state = json.load(f)
        
        model_config = state.get("model_config")
        system_prompt = state.get("system_prompt")
        message_history = state.get("message_history")
        tools = state.get("tools")  # Load the tools from saved state

        if not model_config:
            raise ModelError(f"model_config not found in state file: {path}")

        # Re-initialize the model without tools first (they're already formatted in saved state)
        model = cls(model_config=model_config, tools=None, system_prompt=system_prompt)
        model.message_history = message_history # Set the loaded history
        
        # Set the tools directly from saved state (they're already formatted)
        if tools is not None:
            model.tools = tools

        # Note: token_count and max_context_length will be recomputed/fetched
        # client instances will be re-initialized in cls.__init__ and _initialize_model_from_api

        return model