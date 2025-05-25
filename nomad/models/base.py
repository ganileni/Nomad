"""
Base model interface for AI models.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
import time
import threading

from ..utils.exceptions import ModelError


@dataclass
class ModelResponse:
    """Response from an AI model."""

    text: str
    usage: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None
    tool_usage: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert the response to a dictionary for logging."""
        return {
            "text": self.text,
            "usage": self.usage,
            "metadata": self.metadata,
            "tool_usage": self.tool_usage
        }


@dataclass
class ToolDeclaration:
    """Declares a tool that can be used by the model.
    Example:
    ToolDeclaration(
        function=get_weather,
        name="get_weather",
        description="Get the weather for a specified city and date.",
        arguments={
            "city": "City name",
            "date": "Date in YYYY-MM-DD format",
            },
        required=["city", "date"],
    )
    """

    function: Callable
    name: str
    description: str
    # the list of arguments to the function with an explanation of what they are
    arguments: Optional[Dict[str, Any]] = None
    # required arguments for the function to work
    required: Optional[List[str]] = None


def rate_limit(max_calls_per_minute: Optional[int] = None):
    """
    Decorator to rate limit API calls.
    
    Args:
        max_calls_per_minute: Maximum number of API calls allowed per minute
    """
    def decorator(func):
        if max_calls_per_minute is None:
            return func
        
        # Calculate minimum time between calls
        min_interval = 60.0 / max_calls_per_minute
        
        # Thread-local storage for last call time
        last_call_time = threading.local()
        lock = threading.Lock()
        
        def wrapper(self, *args, **kwargs):
            if not hasattr(last_call_time, 'value'):
                last_call_time.value = 0
            
            with lock:
                current_time = time.time()
                time_since_last_call = current_time - last_call_time.value
                
                if time_since_last_call < min_interval:
                    sleep_time = min_interval - time_since_last_call
                    time.sleep(sleep_time)
                
                last_call_time.value = time.time()
            
            return func(self, *args, **kwargs)
        
        return wrapper
    return decorator


class BaseModel(ABC):
    """
    Abstract base class for all AI models.

    All AI models must implement this interface to work with the Nomad agent.
    """

    def __init__(
        self,
        model_config: Dict[str, Any],
        tools: Optional[List[ToolDeclaration]] = None,
        system_prompt: Optional[str] = None,
    ):
        """
        Initialize the model with configuration.
        Should set self._max_context_length from the API.

        Args:
            model_config: Configuration dictionary for the model
        """
        self.model_config = model_config
        self.token_count = 0
        self.token_calculator = self._get_token_calculator()
        self.tools = self.format_tools(tools)
        self.system_prompt = system_prompt
        self.max_api_call_rate = model_config.get("max_api_call_rate")
        self._initialize_model_from_api()
        self._max_context_length = self.get_max_context_length_from_api()
        self.message_history = None
        
        # Apply rate limiting to the implementation method if configured
        if self.max_api_call_rate:
            self._generate_response_impl = rate_limit(self.max_api_call_rate)(self._generate_response_impl)

    @abstractmethod
    def _initialize_model_from_api(self) -> None:
        """
        Initialize the model from the API.
        If any tools are needed, they should be added to the model at this point.
        Uses self.model_config to get the needed parameters.
        """
        # create model based on model id found in model_config
        # add tools from self.tools
        pass

    def _get_token_calculator(self) -> Callable:
        """
        Get the token calculator from the correct library using model name from model_config and provider from model_config.
        """
        pass

    @abstractmethod
    def add_to_conversation(self, role: str, content: str, tool_call_id: Optional[str] = None, tool_name: Optional[str] = None) -> None:
        """
        Add a message to the conversation history.
        Used for adding user, assistant, or tool responses.
        """
        pass

    @abstractmethod
    def format_tools(
        self, tools: Optional[List[ToolDeclaration]]
    ) -> List[ToolDeclaration]:
        """
        Format the tools to be used by the model according to the model's API.
        """
        pass

    @abstractmethod
    def get_max_context_length_from_api(self) -> int:
        """
        Get the maximum context length from the API.

        Returns:
            Maximum context length in tokens

        Raises:
            ModelError: If unable to get context length from API
        """
        pass

    def new_conversation(self) -> None:
        """
        Initialize a fresh conversation, makes an empty list in self.message_history

        Clears the conversation history and starts fresh.
        """
        self.token_count = 0
        self.message_history = list()

    def add_to_token_count(self, count: int) -> None:
        """
        Add to the token count.

        Args:
            count: Number of tokens to add
        """
        self.token_count += count

    def _get_response_from_api(self, prompt: str) -> ModelResponse:
        """
        Get a response from the model, by continuing the conversation started
        with new_conversation. The response should be text (thinking about what
        tool to call) and one tool usage (the call with the arguments).
        """
        pass

    @abstractmethod
    def generate_response(self, prompt: str) -> ModelResponse:
        """
        Generate a response from the model.
        Updates the token count via `add_to_token_count`.
        The token count should include the input tokens and the output tokens,
        we want to know the length of the full context window.

        Args:
            prompt: The prompt to send to the model

        Returns:
            Model response

        Raises:
            ModelError: If response generation fails
        """
        return self._generate_response_impl(prompt)
    
    def _generate_response_impl(self, prompt: str) -> ModelResponse:
        """
        Implementation of generate_response without rate limiting.
        Subclasses should override this method.
        """
        response = self._get_response_from_api(prompt)
        self.add_to_token_count(response.usage)
        return response

    def get_current_context_length(self) -> int:
        """
        Get the current context length.

        Returns:
            Number of tokens in current context
        """
        return self.token_count

    @property
    def max_context_length(self) -> int:
        """
        Get the maximum context length for this model.

        Returns:
            Maximum context length in tokens
        """
        if self._max_context_length is None:
            raise ModelError("Model not initialized - call initialize() first")
        return self._max_context_length

    def is_context_full(self, threshold: float = 0.8) -> bool:
        """
        Check if the context is approaching the limit.

        Args:
            threshold: Fraction of max context to consider "full"

        Returns:
            True if context is approaching the limit
        """
        current_length = self.get_current_context_length()
        return current_length >= (self._max_context_length * threshold)

    @abstractmethod
    def save_state(self, path: Path) -> None:
        """
        Save the model state to a file.
        """
        pass

    @classmethod
    @abstractmethod
    def load_state(cls, path: Path) -> "BaseModel":
        pass