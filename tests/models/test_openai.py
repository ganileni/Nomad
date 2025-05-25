"""
Tests for rate limiting functionality in OpenAIModel.
"""

import pytest
import time
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from nomad.models.openai import OpenAIModel
from nomad.models.base import ModelResponse


class TestRateLimiting:
    """Test rate limiting functionality."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.mock_config = {
            "provider": "openai",
            "model_name": "gpt-3.5-turbo",
            "max_tokens": 100,
            "temperature": 0.7,
            "api_key": "test-key"
        }
    
    @patch('nomad.models.openai.openai.OpenAI')
    def test_rate_limiting_enabled(self, mock_openai_client):
        """Test that rate limiting is applied when configured."""
        # Configure rate limiting
        self.mock_config["max_api_call_rate"] = 60  # 60 calls per minute = 1 call per second
        
        # Mock the OpenAI client
        mock_client = Mock()
        mock_openai_client.return_value = mock_client
        
        # Mock the API response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Test response"
        mock_response.choices[0].message.tool_calls = None
        mock_response.usage = Mock()
        mock_response.usage.prompt_tokens = 10
        mock_response.usage.completion_tokens = 5
        mock_response.usage.total_tokens = 15
        
        mock_client.chat.completions.create.return_value = mock_response
        
        # Create model instance
        model = OpenAIModel(self.mock_config)
        
        # Record start time
        start_time = time.time()
        
        # Make two API calls
        response1 = model.generate_response("First prompt")
        response2 = model.generate_response("Second prompt")
        
        # Record end time
        end_time = time.time()
        
        # Verify responses
        assert isinstance(response1, ModelResponse)
        assert isinstance(response2, ModelResponse)
        
        # Verify that at least 1 second passed between calls (60 calls per minute = 1 call per second)
        elapsed_time = end_time - start_time
        assert elapsed_time >= 1.0, f"Expected at least 1 second between calls, got {elapsed_time:.2f} seconds"
        
        # Verify API was called twice
        assert mock_client.chat.completions.create.call_count == 2
    
    @patch('nomad.models.openai.openai.OpenAI')
    def test_rate_limiting_disabled(self, mock_openai_client):
        """Test that rate limiting is not applied when not configured."""
        # Don't configure rate limiting
        # self.mock_config["max_api_call_rate"] = None  # Default
        
        # Mock the OpenAI client
        mock_client = Mock()
        mock_openai_client.return_value = mock_client
        
        # Mock the API response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Test response"
        mock_response.choices[0].message.tool_calls = None
        mock_response.usage = Mock()
        mock_response.usage.prompt_tokens = 10
        mock_response.usage.completion_tokens = 5
        mock_response.usage.total_tokens = 15
        
        mock_client.chat.completions.create.return_value = mock_response
        
        # Create model instance
        model = OpenAIModel(self.mock_config)
        
        # Record start time
        start_time = time.time()
        
        # Make two API calls
        response1 = model.generate_response("First prompt")
        response2 = model.generate_response("Second prompt")
        
        # Record end time
        end_time = time.time()
        
        # Verify responses
        assert isinstance(response1, ModelResponse)
        assert isinstance(response2, ModelResponse)
        
        # Verify that calls were made quickly (no rate limiting)
        elapsed_time = end_time - start_time
        assert elapsed_time < 0.1, f"Expected calls to be made quickly without rate limiting, got {elapsed_time:.2f} seconds"
        
        # Verify API was called twice
        assert mock_client.chat.completions.create.call_count == 2
    
    @patch('nomad.models.openai.openai.OpenAI')
    def test_rate_limiting_high_rate(self, mock_openai_client):
        """Test rate limiting with a high rate (120 calls per minute)."""
        # Configure high rate limiting
        self.mock_config["max_api_call_rate"] = 120  # 120 calls per minute = 1 call per 0.5 seconds
        
        # Mock the OpenAI client
        mock_client = Mock()
        mock_openai_client.return_value = mock_client
        
        # Mock the API response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Test response"
        mock_response.choices[0].message.tool_calls = None
        mock_response.usage = Mock()
        mock_response.usage.prompt_tokens = 10
        mock_response.usage.completion_tokens = 5
        mock_response.usage.total_tokens = 15
        
        mock_client.chat.completions.create.return_value = mock_response
        
        # Create model instance
        model = OpenAIModel(self.mock_config)
        
        # Record start time
        start_time = time.time()
        
        # Make two API calls
        response1 = model.generate_response("First prompt")
        response2 = model.generate_response("Second prompt")
        
        # Record end time
        end_time = time.time()
        
        # Verify responses
        assert isinstance(response1, ModelResponse)
        assert isinstance(response2, ModelResponse)
        
        # Verify that at least 0.5 seconds passed between calls
        elapsed_time = end_time - start_time
        assert elapsed_time >= 0.5, f"Expected at least 0.5 seconds between calls, got {elapsed_time:.2f} seconds"
        
        # Verify API was called twice
        assert mock_client.chat.completions.create.call_count == 2
