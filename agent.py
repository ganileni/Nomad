#!/usr/bin/env python3
"""
Nomad Agent - Main entry point for playing text-based adventure games.

Usage:
    python agent.py <session_directory> [config_file]

Examples:
    python agent.py sessions/my_game config_gemini_flash.yaml
    python agent.py sessions/my_game  # Resume existing session

If the config file is not provided, the game will be resumed based on the session directory.
"""

import sys
import argparse
import yaml
import json
from pathlib import Path
from typing import Dict, Any

# Import the nomad package to ensure registrations happen
import nomad.models  # This will register OpenAIModel
import nomad.agents.colossal_cave  # This will register ColossalCaveAgent

from nomad.agents.base import BaseAgent
from nomad.utils.exceptions import NomadError, ConfigurationError
from nomad.utils.log_parsing import save_human_readable_log


def load_config(config_path: Path) -> Dict[str, Any]:
    """
    Load configuration from YAML or JSON file.
    
    Args:
        config_path: Path to the configuration file
        
    Returns:
        Configuration dictionary
        
    Raises:
        ConfigurationError: If the file cannot be loaded or parsed
    """
    if not config_path.exists():
        raise ConfigurationError(f"Configuration file not found: {config_path}")
    
    try:
        with open(config_path, 'r') as f:
            if config_path.suffix.lower() in ['.yaml', '.yml']:
                config = yaml.safe_load(f)
            elif config_path.suffix.lower() == '.json':
                config = json.load(f)
            else:
                raise ConfigurationError(f"Unsupported config file format: {config_path.suffix}")
        
        if not isinstance(config, dict):
            raise ConfigurationError("Configuration must be a dictionary")
            
        return config
        
    except yaml.YAMLError as e:
        raise ConfigurationError(f"Error parsing YAML config: {e}")
    except json.JSONDecodeError as e:
        raise ConfigurationError(f"Error parsing JSON config: {e}")
    except Exception as e:
        raise ConfigurationError(f"Error loading config file: {e}")


def validate_config(config: Dict[str, Any]) -> None:
    """
    Validate the configuration dictionary.
    
    Args:
        config: Configuration dictionary to validate
        
    Raises:
        ConfigurationError: If the configuration is invalid
    """
    required_fields = ["agent_class", "model_class", "model_config", "game_config"]
    
    for field in required_fields:
        if field not in config:
            raise ConfigurationError(f"Required field '{field}' missing from configuration")
    
    # Validate model_config
    model_config = config["model_config"]
    if not isinstance(model_config, dict):
        raise ConfigurationError("model_config must be a dictionary")
    
    required_model_fields = ["provider", "model_name"]
    for field in required_model_fields:
        if field not in model_config:
            raise ConfigurationError(f"Required field 'model_config.{field}' missing from configuration")
    
    # Validate game_config
    if not isinstance(config["game_config"], dict):
        raise ConfigurationError("game_config must be a dictionary")


def generate_human_readable_log(session_directory: Path, verbose: bool = False) -> None:
    """
    Generate human-readable log for the session.
    
    Args:
        session_directory: Directory containing session data
        verbose: Whether to print verbose output on errors
    """
    # Check if session directory exists and has required files
    if not session_directory.exists():
        print(f"Session directory {session_directory} does not exist, skipping log generation")
        return
    
    config_path = session_directory / "config.json"
    log_path = session_directory / "log.jsonl"
    
    if not config_path.exists() or not log_path.exists():
        print(f"Session files not found in {session_directory}, skipping log generation")
        if verbose:
            print(f"  config.json exists: {config_path.exists()}")
            print(f"  log.jsonl exists: {log_path.exists()}")
        return
    
    try:
        print("Generating human-readable log...")
        save_human_readable_log(session_directory)
        print(f"Human-readable log saved to: {session_directory / 'human-readable.md'}")
    except Exception as e:
        print(f"Warning: Failed to generate human-readable log: {e}")
        if verbose:
            import traceback
            traceback.print_exc()


def create_agent(config: Dict[str, Any], session_directory: Path) -> BaseAgent:
    """
    Create an agent instance from configuration.
    
    Args:
        config: Configuration dictionary
        session_directory: Directory for session data
        
    Returns:
        Initialized agent instance
        
    Raises:
        ConfigurationError: If agent creation fails
    """
    try:
        # Check if this is a resume operation
        if session_directory.exists() and (session_directory / "config.json").exists():
            print(f"Resuming session from {session_directory}")
            agent = BaseAgent.load_session_state(session_directory)
        else:
            print(f"Starting new session in {session_directory}")
            # Import the specific agent class to ensure it's registered
            agent_class_name = config["agent_class"]
            if agent_class_name == "ColossalCaveAgent":
                from nomad.agents.colossal_cave import ColossalCaveAgent
            
            agent = BaseAgent.load_session_state(session_directory) if session_directory.exists() and len(list(session_directory.iterdir())) > 0 else None
            
            if agent is None:
                # Import and validate agent class
                from nomad.agents.base import agent_registry
                if agent_class_name not in agent_registry:
                    raise ConfigurationError(f"Agent class '{agent_class_name}' not found. Available: {list(agent_registry.keys())}")
                
                agent_class = agent_registry[agent_class_name]
                agent = agent_class(config, session_directory)
        
        return agent
        
    except Exception as e:
        raise ConfigurationError(f"Failed to create agent: {e}")


def main():
    """Main entry point for the Nomad agent."""
    parser = argparse.ArgumentParser(
        description="Nomad Agent - AI agent for text-based adventure games",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python agent.py sessions/my_game config_gemini_flash.yaml
  python agent.py sessions/my_game  # Resume existing session
        """
    )
    
    parser.add_argument(
        "session_directory",
        type=str,
        help="Directory to store session data"
    )
    
    parser.add_argument(
        "config_file",
        type=str,
        nargs='?',
        help="Configuration file (YAML or JSON). Optional if resuming a session."
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output"
    )
    
    parser.add_argument(
        "--max-api-call-rate",
        type=int,
        help="Maximum API calls per minute (for rate limiting)"
    )
    
    args = parser.parse_args()
    
    try:
        session_directory = Path(args.session_directory)
        
        # Determine if we're resuming or starting new
        is_resume = session_directory.exists() and (session_directory / "config.json").exists()
        
        if args.config_file:
            # Load config from file
            config_path = Path(args.config_file)
            config = load_config(config_path)
            validate_config(config)
            
            # Add rate limiting from command line if provided
            if args.max_api_call_rate:
                config["model_config"]["max_api_call_rate"] = args.max_api_call_rate
            
            if is_resume:
                print(f"Warning: Config file provided but session exists. Using existing session config.")
                print(f"To start fresh, delete the session directory: {session_directory}")
        
        elif is_resume:
            # Resume existing session - config will be loaded by BaseAgent.load_session_state
            config = None
        
        else:
            # No config file and no existing session
            print("Error: No configuration file provided and no existing session found.")
            print("Usage: python agent.py <session_directory> [config_file]")
            sys.exit(1)
        
        # Create and run the agent
        if is_resume:
            print(f"Resuming session from {session_directory}")
            agent = BaseAgent.load_session_state(session_directory)
        else:
            print(f"Starting new session in {session_directory}")
            # Import the specific agent class to ensure it's registered
            agent_class_name = config["agent_class"]
            if agent_class_name == "ColossalCaveAgent":
                from nomad.agents.colossal_cave import ColossalCaveAgent
            
            # Import and validate agent class
            from nomad.agents.base import agent_registry
            if agent_class_name not in agent_registry:
                raise ConfigurationError(f"Agent class '{agent_class_name}' not found. Available: {list(agent_registry.keys())}")
            
            agent_class = agent_registry[agent_class_name]
            agent = agent_class(config, session_directory)
        
        print(f"Agent initialized: {agent.__class__.__name__}")
        print(f"Max steps: {agent.max_steps}")
        print(f"Session directory: {session_directory}")
        
        if args.verbose:
            print(f"Model: {agent.model.__class__.__name__}")
            print(f"Game: {agent.game.__class__.__name__}")
        
        print("\nStarting agent run...")
        result = agent.run()
        
        print(f"\nAgent finished: {result}")
        
        # Generate human-readable log
        generate_human_readable_log(session_directory, args.verbose)
        
    except KeyboardInterrupt:
        print("\nAgent interrupted by user")
        # Try to generate human-readable log even when interrupted
        if 'session_directory' in locals():
            generate_human_readable_log(session_directory, args.verbose)
        sys.exit(1)
        
    except NomadError as e:
        print(f"Nomad Error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        # Try to generate human-readable log even when there's an error
        if 'session_directory' in locals():
            generate_human_readable_log(session_directory, args.verbose)
        sys.exit(1)
        
    except Exception as e:
        print(f"Unexpected error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        # Try to generate human-readable log even when there's an unexpected error
        if 'session_directory' in locals():
            generate_human_readable_log(session_directory, args.verbose)
        sys.exit(1)


if __name__ == "__main__":
    main()