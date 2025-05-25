"""
AI model interfaces for the Nomad agent.
"""

from ..registry import model_registry
from .openai import OpenAIModel

# Register models
model_registry["OpenAIModel"] = OpenAIModel
