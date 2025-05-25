"""
Log parsing utilities for Nomad agent sessions.

This module provides functions to parse and format game logs into human-readable markdown.
"""

import json
import textwrap
from pathlib import Path
from typing import Dict, Any


def parse_config(config_path: Path) -> str:
    """
    Parse configuration file and format as markdown table.
    
    Args:
        config_path: Path to the configuration JSON file
        
    Returns:
        Markdown formatted configuration table
    """
    with open(config_path, 'r') as f:
        config = json.load(f)
    
    output = "## Run Parameters\n\n"
    output += "| Parameter | Value |\n"
    output += "|---|---|\n"
    
    for key, value in config.items():
        if isinstance(value, dict):
            for sub_key, sub_value in value.items():
                output += f"| {key}.{sub_key} | {sub_value} |\n"
        else:
            output += f"| {key} | {value} |\n"
    output += "\n"
    return output


def parse_logs(log_path: Path) -> str:
    """
    Parse game logs and format as human-readable markdown.
    
    Args:
        log_path: Path to the log.jsonl file
        
    Returns:
        Markdown formatted game unfolding
    """
    output = "## Game Unfolding\n\n"
    
    last_game_status = None
    last_score = None
    agent_action_step = 0  # Initialize step counter for agent actions
    
    with open(log_path, 'r') as f:
        for line in f:
            log_entry = json.loads(line)
            
            if "game_output" in log_entry:
                game_output = log_entry["game_output"]
                output += f"### Game Output\n\n```\n{game_output.strip()}\n```\n\n"
            elif "session_management" in log_entry:
                message = log_entry["session_management"]
                if message == "Max steps reached. Saving session state and exiting.":
                    output += f"### Session Summary\n\n{message}\n\n"
                elif message.startswith("Summarized conversation history:"):
                    # Display the conversation summary where it occurs
                    conversation_summary = message.replace("Summarized conversation history:", "").strip()
                    output += f"### Conversation Summary\n\n```\n{conversation_summary}\n```\n\n"
                # Suppress other session management messages
            elif "agent_prompt" in log_entry:
                prompt = log_entry["agent_prompt"]
                # Suppress agent prompts as they're not useful in human-readable logs
            elif "nomad_system" in log_entry:
                message = log_entry["nomad_system"]
                # Handle any remaining nomad_system messages that might still exist
                if message.startswith("Added initial game steps to conversation:"):
                    output += f"### Game Start\n\n```\n{message.replace('Added initial game steps to conversation:', '').strip()}\n```\n\n"
                elif message.startswith("New game: Added first room description to conversation:"):
                    output += f"### Initial Room Description\n\n```\n{message.replace('New game: Added first room description to conversation:', '').strip()}\n```\n\n"
                elif message == "Max steps reached. Saving session state and exiting.":
                    output += f"### Session Summary\n\n{message}\n\n"
                elif message.startswith("Prompt: What is your next action?") or \
                     message.startswith("Agent is starting a new session in") or \
                     message.startswith("Agent core components initialized for session") or \
                     message.startswith("Saved agent config to") or \
                     message.startswith("Saved game state to") or \
                     message.startswith("Saved model state to") or \
                     message.startswith("Saved agent state to"):
                    pass  # Suppress these messages
                else:
                    # General game output
                    output += f"### Game Output\n\n```\n{message.strip()}\n```\n\n"
            
            elif "model_response" in log_entry:
                agent_action_step += 1  # Increment for each agent action
                response = log_entry["model_response"]["text"]
                
                # Handle null text values
                if response is None:
                    response = ""
                
                # Extract command from tool_usage if available
                command = None
                if "tool_usage" in log_entry["model_response"]:
                    tool_usage = log_entry["model_response"]["tool_usage"]
                    if tool_usage and len(tool_usage) > 0:
                        # Extract command from the first tool usage
                        tool_args = tool_usage[0].get("arguments", {})
                        if isinstance(tool_args, dict) and "command" in tool_args:
                            command = tool_args["command"]
                
                # Fallback to parsing text if no tool_usage found
                if command is None and "My command is:" in response:
                    reasoning = response.split("My command is:")[0].strip()
                    command = response.split("My command is:")[1].strip().replace("`", "").strip()
                else:
                    reasoning = response.strip()
                
                wrapped_reasoning = textwrap.fill(reasoning, width=80)

                output += f"### Agent Action (Step {agent_action_step})\n\n"
                if reasoning:
                    output += f"**Reasoning:**\n```\n{wrapped_reasoning}\n```\n\n"
                if command:
                    output += f"**Command:** `{command}`\n\n"
            
            elif "tool_call_result" in log_entry:
                tool_result = log_entry["tool_call_result"]
                tool_name = tool_result["name"]
                tool_result_text = tool_result["result"]
                
                # Highlight game_action results
                if tool_name == "game_action":
                    output += f"#### Game Response\n\n```\n{tool_result_text}\n```\n\n"
                else:
                    output += f"#### Tool Response ({tool_name})\n\n```\n{tool_result_text}\n```\n\n"
            
            if "game_status" in log_entry:
                current_game_status = log_entry["game_status"]
                if last_game_status is None:
                    output += "### Initial Game Status\n\n"
                    output += "| Metric | Value |\n"
                    output += "|---|---|\n"
                    for key, value in current_game_status.items():
                        output += f"| {key.replace('_', ' ').title()} | {value} |\n"
                    output += "\n"
                elif current_game_status != last_game_status:
                    output += "### Game State Changes\n\n"
                    for key, value in current_game_status.items():
                        if key in last_game_status and last_game_status[key] != value:
                            output += f"- **{key.replace('_', ' ').title()}**: {last_game_status[key]} -> {value}\n"
                    output += "\n"
                last_game_status = current_game_status

            if "score" in log_entry:
                current_score = log_entry["score"]
                if last_score is None:
                    output += "### Initial Score\n\n"
                    output += "| Metric | Value |\n"
                    output += "|---|---|\n"
                    output += f"| Current Score | {current_score.get('current', 'N/A')} |\n"
                    output += f"| Max Score | {current_score.get('max', 'N/A')} |\n"
                    output += "\n"
                elif current_score != last_score:
                    output += "### Score Change\n\n"
                    if last_score.get('current') != current_score.get('current'):
                        output += f"- **Current Score**: {last_score.get('current', 'N/A')} -> {current_score.get('current', 'N/A')}\n"
                    if last_score.get('max') != current_score.get('max'):
                        output += f"- **Max Score**: {last_score.get('max', 'N/A')} -> {current_score.get('max', 'N/A')}\n"
                    output += "\n"
                last_score = current_score

    return output


def generate_human_readable_log(session_directory: Path) -> str:
    """
    Generate a human-readable log from session files.
    
    Args:
        session_directory: Directory containing config.json and log.jsonl
        
    Returns:
        Complete markdown formatted log
        
    Raises:
        FileNotFoundError: If required files are missing
    """
    config_path = session_directory / "config.json"
    log_path = session_directory / "log.jsonl"
    
    if not config_path.exists():
        raise FileNotFoundError(f"config.json not found in {session_directory}")
    
    if not log_path.exists():
        raise FileNotFoundError(f"log.jsonl not found in {session_directory}")
    
    markdown_output = ""
    markdown_output += parse_config(config_path)
    markdown_output += parse_logs(log_path)
    
    return markdown_output


def save_human_readable_log(session_directory: Path, output_path: Path = None) -> None:
    """
    Generate and save a human-readable log file.
    
    Args:
        session_directory: Directory containing session files
        output_path: Path to save the human-readable log (defaults to human-readable.log in session directory)
        
    Raises:
        FileNotFoundError: If required session files are missing
    """
    if output_path is None:
        output_path = session_directory / "human-readable.md"
    
    markdown_content = generate_human_readable_log(session_directory)
    
    with open(output_path, 'w') as f:
        f.write(markdown_content) 