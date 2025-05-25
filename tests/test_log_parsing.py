"""
Tests for log parsing functionality.
"""

import json
import tempfile
from pathlib import Path
import pytest

from nomad.utils.log_parsing import parse_logs, parse_config, generate_human_readable_log


def test_parse_logs_with_conversation_summary():
    """Test that conversation summary is included in the markdown output."""
    # Create a temporary log file with conversation summary
    log_entries = [
        {
            "timestamp": "2025-01-01 12:00:00",
            "level": "INFO",
            "name": "test_agent",
            "session_management": "Summarized conversation history: The agent explored the cave and found several treasures. Current location is at the end of the road. Score is 31 out of 350."
        },
        {
            "timestamp": "2025-01-01 12:01:00",
            "level": "INFO",
            "name": "test_agent",
            "model_response": {
                "text": "I should continue exploring",
                "tool_usage": [{"name": "game_action", "arguments": {"command": "north"}, "id": "1"}]
            }
        },
        {
            "timestamp": "2025-01-01 12:01:01",
            "level": "INFO",
            "name": "test_agent",
            "tool_call_result": {"name": "game_action", "result": "You moved north.", "tool_id": "1"}
        }
    ]
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
        for entry in log_entries:
            f.write(json.dumps(entry) + '\n')
        log_path = Path(f.name)
    
    try:
        markdown_output = parse_logs(log_path)
        
        # Check that conversation summary is included
        assert "### Conversation Summary" in markdown_output
        assert "The agent explored the cave and found several treasures" in markdown_output
        assert "Current location is at the end of the road" in markdown_output
        assert "Score is 31 out of 350" in markdown_output
        
        # Check that other content is also present
        assert "### Agent Action (Step 1)" in markdown_output
        assert "**Command:** `north`" in markdown_output
        assert "#### Game Response" in markdown_output
        assert "You moved north." in markdown_output
        
    finally:
        log_path.unlink()


def test_parse_logs_without_conversation_summary():
    """Test that logs without conversation summary work correctly."""
    # Create a temporary log file without conversation summary
    log_entries = [
        {
            "timestamp": "2025-01-01 12:00:00",
            "level": "INFO",
            "name": "test_agent",
            "model_response": {
                "text": "I should explore",
                "tool_usage": [{"name": "game_action", "arguments": {"command": "look"}, "id": "1"}]
            }
        },
        {
            "timestamp": "2025-01-01 12:00:01",
            "level": "INFO",
            "name": "test_agent",
            "tool_call_result": {"name": "game_action", "result": "You see a cave entrance.", "tool_id": "1"}
        }
    ]
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
        for entry in log_entries:
            f.write(json.dumps(entry) + '\n')
        log_path = Path(f.name)
    
    try:
        markdown_output = parse_logs(log_path)
        
        # Check that conversation summary is NOT included
        assert "### Conversation Summary" not in markdown_output
        
        # Check that other content is present
        assert "### Agent Action (Step 1)" in markdown_output
        assert "**Command:** `look`" in markdown_output
        assert "#### Game Response" in markdown_output
        assert "You see a cave entrance." in markdown_output
        
    finally:
        log_path.unlink() 